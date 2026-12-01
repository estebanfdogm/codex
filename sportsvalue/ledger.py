"""Transactional local journal. Records manual/paper bets; never places a wager."""
import csv
from contextlib import contextmanager
import fcntl
from datetime import datetime, timedelta
from decimal import Decimal
import json
import math
from pathlib import Path
import sqlite3
from zoneinfo import ZoneInfo

BOGOTA = ZoneInfo('America/Bogota')


def aware(value):
    if not isinstance(value,(str,datetime)):
        raise ValueError('A timezone-aware datetime is required')
    dt = datetime.fromisoformat(value) if isinstance(value,str) else value
    if dt.tzinfo is None:
        raise ValueError('Timestamp must include timezone')
    return dt.astimezone(BOGOTA)


def now():
    return datetime.now(BOGOTA)


def money(v):
    if not math.isfinite(float(v)) or float(v)<0:
        raise ValueError('Nonnegative finite COP amount required')
    return int(Decimal(str(v))*100)


class Ledger:
    def __init__(self, directory):
        self.directory=Path(directory)
        self.directory.mkdir(parents=True,exist_ok=True)
        self.db=self.directory/'ledger.sqlite3'

    @contextmanager
    def connect(self):
        c=sqlite3.connect(self.db,timeout=30,isolation_level=None)
        c.row_factory=sqlite3.Row
        try:
            yield c
        finally:
            c.close()

    def initialize(self, bankroll, at=None):
        initial=money(bankroll)
        if initial<=0:
            raise ValueError('Positive initial bankroll required')
        at=aware(at or now())
        with self.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            c.execute('CREATE TABLE IF NOT EXISTS config (id INTEGER PRIMARY KEY CHECK(id=1), initial INTEGER, started TEXT)')
            c.execute('CREATE TABLE IF NOT EXISTS bets (id TEXT PRIMARY KEY, placed TEXT, settled TEXT, events TEXT, market TEXT, odds REAL, stake INTEGER, mode TEXT, result TEXT, pnl INTEGER, closing REAL)')
            old=c.execute('SELECT * FROM config').fetchone()
            if old and old['initial']!=initial:
                raise ValueError('Existing bankroll cannot be overwritten')
            if not old:
                c.execute('INSERT INTO config VALUES (1,?,?)',(initial,at.isoformat()))
            c.commit()
        self.export()

    def _status(self,c,at,mode):
        if mode not in {'paper','manual'}:
            raise ValueError('Mode must be paper or manual')
        config=c.execute('SELECT * FROM config').fetchone()
        if not config:
            raise ValueError('Initialize journal first')
        started=aware(config['started'])
        if at<started:
            raise ValueError('Timestamp precedes journal initialization')
        rows=[dict(r) for r in c.execute('SELECT * FROM bets WHERE mode=?',(mode,))]
        if any(aware(r['placed'])>at or (r['settled'] and aware(r['settled'])>at) for r in rows):
            raise ValueError('Cannot operate before existing journal entries')
        midnight=at.replace(hour=0,minute=0,second=0,microsecond=0)
        monday=midnight-timedelta(days=midnight.weekday())
        settled=[r for r in rows if r['settled']]
        balance=config['initial']+sum(r['pnl'] for r in settled)
        pending=[r for r in rows if not r['settled']]
        exposure=sum(r['stake'] for r in pending)
        available=max(0,balance-exposure)
        budgets=[]
        losses=[]
        for boundary,limit in ((midnight,5),(monday,10)):
            opening=config['initial']+sum(r['pnl'] for r in settled if aware(r['settled'])<boundary)
            loss=sum(max(0,-r['pnl']) for r in settled if aware(r['settled'])>=boundary)
            losses.append(loss)
            budgets.append(max(0,opening*limit//100-loss-exposure))
        count=sum(aware(r['placed']).date()==at.date() for r in rows)
        peak=config['initial']; running=peak; max_dd=0
        for r in sorted(settled,key=lambda r:(r['settled'],r['id'])):
            running+=r['pnl']; peak=max(peak,running)
            max_dd=max(max_dd,(peak-running)/peak if peak else 0)
        total_stake=sum(r['stake'] for r in settled if r['result']!='void')
        return {'mode':mode,'balance_cop':balance/100,'available_cop':available/100,
                'exposure_cop':exposure/100,'risk_budget_cop':min(*budgets,available)/100,
                'daily_loss_cop':losses[0]/100,'weekly_loss_cop':losses[1]/100,
                'tickets_today':count,'slots':max(0,5-count),'roi':sum(r['pnl'] for r in settled)/total_stake if total_stake else 0,
                'drawdown':(peak-balance)/peak if peak else 0,'max_drawdown':max_dd,
                'paper_until':(started+timedelta(days=28)).isoformat(),
                'paper_required':at<started+timedelta(days=28),
                'message':'Hoy no apostar' if min(budgets)<=0 or count>=5 or available<=0 else 'Presupuesto disponible; no implica una recomendación'}

    def status(self,at=None,mode='paper'):
        with self.connect() as c:
            return self._status(c,aware(at or now()),mode)

    def record(self,bet_id,events,market,odds,stake,at=None,mode='paper'):
        at=aware(at or now())
        if not bet_id or not events or len(events)!=len(set(events)) or not all(isinstance(e,str) and e.strip() for e in events) or not market.strip():
            raise ValueError('Unique event IDs, market and bet ID required')
        if len(events)!=1:
            raise ValueError('Combination recording disabled pending joint validation')
        if not math.isfinite(odds) or not 1.5<=odds<=3.5:
            raise ValueError('Odds must be between 1.50 and 3.50')
        amount=money(stake)
        if amount<=0:
            raise ValueError('Positive stake required')
        with self.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            s=self._status(c,at,mode)
            if mode=='manual' and s['paper_required']:
                raise ValueError('First 28 days are paper only')
            if s['slots']==0 or amount>money(s['risk_budget_cop']) or amount*50>money(s['balance_cop']):
                raise ValueError('Daily/weekly loss, exposure, ticket or 2% stake limit exceeded')
            for r in c.execute('SELECT * FROM bets WHERE mode=?',(mode,)):
                if (not r['settled'] or aware(r['placed']).date()==at.date()) and set(events)&set(json.loads(r['events'])):
                    raise ValueError('Overlapping event exposure')
            c.execute('INSERT INTO bets VALUES (?,?,NULL,?,?,?,?,?,NULL,NULL,NULL)',
                      (bet_id,at.isoformat(),json.dumps(events),market,odds,amount,mode))
            c.commit()
        self.export()

    def settle(self,bet_id,result,closing=None,at=None):
        at=aware(at or now())
        if result not in {'win','loss','void'}:
            raise ValueError('Result must be win, loss or void')
        if closing is not None and (not math.isfinite(closing) or closing<=1):
            raise ValueError('Closing decimal odds must be finite and >1')
        with self.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            r=c.execute('SELECT * FROM bets WHERE id=?',(bet_id,)).fetchone()
            if not r:
                raise ValueError('Unknown bet ID')
            if r['settled']:
                if r['result']==result and r['closing']==closing:
                    return  # Safe repeat; no duplicate settlement.
                raise ValueError('Settlement already exists; conflicting update refused')
            self._status(c,at,r['mode'])
            pnl=int(Decimal(r['stake'])*(Decimal(str(r['odds']))-1)) if result=='win' else -r['stake'] if result=='loss' else 0
            c.execute('UPDATE bets SET settled=?,result=?,pnl=?,closing=? WHERE id=?',
                      (at.isoformat(),result,pnl,closing,bet_id))
            c.commit()
        self.export()

    def export(self):
        with (self.directory/'.export.lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX)
            self._export_unlocked()

    def _export_unlocked(self):
        """CSV is a regenerable view; SQLite is transactional source of truth."""
        with self.connect() as c:
            rows=[dict(r) for r in c.execute('SELECT * FROM bets ORDER BY COALESCE(settled,placed),id')]
            config=c.execute('SELECT * FROM config').fetchone()
        fields=['id','fecha','liquidacion','evento','mercado','cuota','stake_cop','modo','resultado','ganancia_perdida_cop','roi_acumulado','drawdown','cuota_cierre','clv']
        state={m:[config['initial'],config['initial'],0,0] for m in ('paper','manual')}
        # Unique temporary file avoids concurrent exporters overwriting each other's temp path.
        import tempfile
        with tempfile.NamedTemporaryFile(mode='w',dir=self.directory,suffix='.csv',delete=False,newline='') as f:
            temp=Path(f.name)
            writer=csv.DictWriter(f,fieldnames=fields); writer.writeheader()
            for r in rows:
                s=state[r['mode']]
                if r['settled']:
                    s[0]+=r['pnl']; s[1]=max(s[1],s[0]); s[2]+=r['pnl']
                    if r['result']!='void':s[3]+=r['stake']
                writer.writerow(dict(zip(fields,[r['id'],r['placed'],r['settled'],r['events'],r['market'],r['odds'],r['stake']/100,r['mode'],r['result'],None if r['pnl'] is None else r['pnl']/100,s[2]/s[3] if s[3] else 0,(s[1]-s[0])/s[1] if s[1] else 0,r['closing'],r['odds']/r['closing']-1 if r['closing'] else None])))
        temp.replace(self.directory/'bets.csv')
