"""Manual historical research in Actions; preserve production account and bot offset."""
import csv
import json
import os
from pathlib import Path
from sportsvalue.engine import load_config
from sportsvalue.historical import archives,run,render,NAMES
from sportsvalue.ledger import now
from sportsvalue.persistence import GitStore,flush_outbox
from sportsvalue.tracker import queue
from sportsvalue.transport import HTTP,Telegram


def main():
    if os.environ.get('GITHUB_ACTIONS')!='true':raise RuntimeError('Ejecutar exclusivamente en GitHub Actions')
    config=load_config();store=GitStore();http=HTTP(store.state,config)
    root=store.directory/'research';root.mkdir(exist_ok=True)
    rows,manifest=archives(http,root/'football-data',config)
    result,bets=run(rows,manifest,config);result['at']=now().isoformat();result['run_url']=os.environ['RUN_URL']
    result['config']=config
    report=render(result,config)
    (root/'backtest.json').write_text(json.dumps(result,indent=2,ensure_ascii=False),encoding='utf-8')
    (root/'backtest.md').write_text(report,encoding='utf-8')
    with (root/'simulated-bets.csv').open('w',newline='',encoding='utf-8') as f:
        fields=list(bets[0]) if bets else ['league','market','day','stake','pnl','clv']
        writer=csv.DictWriter(f,fields);writer.writeheader();writer.writerows(bets)
    store.state['historical_validation']=result
    msg='Backtest histórico: '+('habilitadas '+', '.join(NAMES[k]+' 1X2' for k in result['enabled']) if result['enabled'] else 'ninguna liga/mercado supera el filtro histórico.')
    msg+='\n'+str(sum(m['rows'] for m in manifest))+' partidos; '+str(len(manifest))+' CSV cacheados.\n'
    for code,r in result['leagues'].items():
        from sportsvalue.historical import pct
        msg+=f"{NAMES[code]}: {r['bets']} apuestas, ROI {pct(r['roi'])}, CLV {pct(r['clv'])}.\n"
    msg+=os.environ['RUN_URL']
    digest=__import__('hashlib').sha256(json.dumps(result['leagues'],sort_keys=True).encode()).hexdigest()[:16]
    queue(store.state,'backtest:'+digest,msg)
    store.save('Cache historical CSVs and persist locked holdout validation',extra_paths=['research/'])
    flush_outbox(store,Telegram(http,os.environ.get('TELEGRAM_BOT_TOKEN'),os.environ.get('TELEGRAM_CHAT_ID')))
    output=Path('reports');output.mkdir(exist_ok=True)
    (output/'backtest.md').write_text(report,encoding='utf-8')
    (output/'backtest.json').write_text(json.dumps(result,indent=2,ensure_ascii=False),encoding='utf-8')
    with open(os.environ['GITHUB_STEP_SUMMARY'],'a',encoding='utf-8') as f:f.write(report)
    print(json.dumps({'csv':len(manifest),'matches':sum(x['rows'] for x in manifest),'enabled':result['enabled'],'portfolio':result['portfolio']}))


if __name__=='__main__':main()
