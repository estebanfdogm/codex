"""One idempotent daily paper run; report and diagnostics survive missing sources."""
from datetime import datetime
import fcntl
import hashlib
import json
import logging
import os
from pathlib import Path
from .ledger import Ledger,aware,now
from .live import build
from .notify import send_telegram
from .planner import plan,load_betplay_csv
from .reporting import render
from .results import settle_pending

log=logging.getLogger(__name__)


def atomic_json(path,value):
    tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(value,ensure_ascii=False,indent=2))
    tmp.replace(path)


def run_daily(root='.',at=None,deliver=False,quotes_file=None):
    root=Path(root).resolve(); at=aware(at or now()); day=at.date().isoformat()
    runtime=root/'data/runtime'; runtime.mkdir(parents=True,exist_ok=True)
    with (runtime/'daily.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        diagnostics=[]; settled=[]
        ledger=Ledger(root/'data/journal')
        with ledger.connect() as c:
            initialized=bool(c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='config'").fetchone())
        if not initialized:
            initial=os.environ.get('BANKROLL_INITIAL_COP')
            if initial:ledger.initialize(float(initial),at)
            else:diagnostics.append('BANKROLL_INITIAL_COP ausente: diario sin inicializar; no se calculan stakes.')
        with ledger.connect() as c:
            initialized=bool(c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='config'").fetchone())
        if initialized:
            settled,issues=settle_pending(ledger,at); diagnostics+=issues
            candidates,metadata,issues=build(at,root/'data',root/'reports/results.json'); diagnostics+=issues
            quotes=None
            if quotes_file:
                path=Path(quotes_file)
                if aware(datetime.fromtimestamp(path.stat().st_mtime).astimezone()).date()!=at.date():
                    raise ValueError('Betplay CSV must be updated today in Colombia')
                quotes=load_betplay_csv(path)
            allocation=plan(candidates,ledger,at,quotes)
            # Only quoted paper tickets are recorded. Conditional offers are not executions.
            for ticket in allocation['tickets']:
                identity='|'.join(ticket['events']+ticket['selections'])
                bet_id=f'{day}-'+hashlib.sha256(identity.encode()).hexdigest()[:16]
                ledger.record(bet_id,ticket['events'],ticket['selections'][0],ticket['odds'],ticket['stake_cop'],at)
            # Keep pre-record status for exposure arithmetic; describe current balance separately.
            ledger.export()
        else:
            metadata={}; allocation={'tickets':[],'conditional':[],'status':{}}
        report=render(at,allocation,metadata,diagnostics,settled)
        output=root/'reports/daily'; output.mkdir(parents=True,exist_ok=True)
        report_path=output/f'{day}.md'
        temp=report_path.with_suffix('.tmp'); temp.write_text(report); temp.replace(report_path)
        delivery='not_requested'
        receipt=runtime/f'telegram-{day}.json'
        if deliver:
            if receipt.exists():delivery='already_sent'
            elif not os.environ.get('TELEGRAM_BOT_TOKEN') or not os.environ.get('TELEGRAM_CHAT_ID'):
                delivery='missing_configuration'; log.warning('Telegram not configured; local Markdown retained')
            else:
                try:
                    message_id=send_telegram(report)
                    atomic_json(receipt,{'date':day,'message_id':message_id})
                    delivery='sent'
                except RuntimeError:
                    delivery='failed'; log.error('Telegram delivery failed; local Markdown retained')
        result={'date':day,'report':str(report_path),'delivery':delivery,
                'tickets':len(allocation['tickets']),'conditional':len(allocation['conditional']),
                'settled':len(settled),'diagnostics':diagnostics}
        atomic_json(runtime/f'run-{day}.json',result)
        log.info('Daily paper run: %s, %s quoted tickets, delivery=%s',day,result['tickets'],delivery)
        return result
