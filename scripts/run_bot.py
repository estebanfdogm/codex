"""GitHub Actions entry point. Credentials stay in environment bindings."""
import argparse
import json
import os
from pathlib import Path
from sportsvalue.application import cycle,import_legacy
from sportsvalue.engine import load_config
from sportsvalue.ledger import now
from sportsvalue.persistence import GitStore,flush_outbox,StateConflict
from sportsvalue.transport import HTTP,Telegram,ProviderError


def main():
    from dotenv import load_dotenv
    load_dotenv(override=False)
    parser=argparse.ArgumentParser()
    parser.add_argument('--action',choices=['auto','daily','commands','monitor','alert'],default='auto')
    args=parser.parse_args()
    config=load_config(mode=os.environ.get('MODE') or None)
    at=now()
    if args.action=='alert':
        telegram=Telegram(HTTP({},config),os.environ.get('TELEGRAM_BOT_TOKEN'),os.environ.get('TELEGRAM_CHAT_ID'))
        failure=Path('runtime/failure.txt').read_text() if Path('runtime/failure.txt').exists() else 'tests o workflow'
        telegram.send(f'Fallo del bot: {failure}. '+os.environ.get('RUN_URL',''))
        return
    if os.environ.get('GITHUB_ACTIONS')!='true':
        raise RuntimeError('Ejecutar en GitHub Actions')
    action=args.action
    if action=='auto':
        schedule=os.environ.get('WORKFLOW_SCHEDULE','')
        action='daily' if schedule=='0 13 * * *' else 'commands' if schedule=='0 */3 * * *' else 'monitor'
    store=GitStore()
    # GitHub keeps only one pending concurrency job. A later timer recovers a
    # daily report displaced/delayed by another pending job, without resending.
    if args.action=='auto' and at.hour>=8 and f'daily:{config["mode"]}:{at.date()}' not in store.state['outbox']:
        action='daily'
    http=HTTP(store.state,config)
    http.history_directory=store.directory/'research'/'football-data'
    telegram=Telegram(http,os.environ.get('TELEGRAM_BOT_TOKEN'),os.environ.get('TELEGRAM_CHAT_ID'))
    def github_get(url):
        return http.request(url,'GitHub',headers={'Authorization':'Bearer '+os.environ['GH_TOKEN'],'Accept':'application/vnd.github+json'},raw=True)
    import_legacy(store.state,github_get,os.environ['GITHUB_REPOSITORY'])
    registry=json.loads(Path('reports/results.json').read_text(encoding='utf-8'))
    result=cycle(store.state,telegram,http,at,config,action,registry)
    store.save('Persist commands, analysis and settlements before Telegram confirmation')
    flush_outbox(store,telegram)
    if result['report'] is not None:
        path=Path(f'reports/live/{at.date()}.md');path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(result['report'],encoding='utf-8')
        with open(os.environ['GITHUB_STEP_SUMMARY'],'a',encoding='utf-8') as summary:
            summary.write(result['report'])
    print(json.dumps(result,ensure_ascii=False))


if __name__=='__main__':
    try:main()
    except Exception as error:
        cause=str(error) if isinstance(error,(ProviderError,StateConflict)) else type(error).__name__
        Path('runtime').mkdir(exist_ok=True)
        Path('runtime/failure.txt').write_text(cause,encoding='utf-8')
        raise SystemExit(cause) from None
