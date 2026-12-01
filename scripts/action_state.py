"""Restore latest GitHub Actions state artifact; fail closed on lost/expired state.

Only reads Actions API and files inside data/. Run from repository root. No Git
push, no state reset after the first run, no credentials in archives or URLs.
"""
import io
import json
import os
from pathlib import Path
import sys
from urllib.request import Request,HTTPRedirectHandler,build_opener
from urllib.parse import urlparse
import zipfile


class SafeRedirect(HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        target=super().redirect_request(req,fp,code,msg,headers,newurl)
        if urlparse(req.full_url).netloc!=urlparse(newurl).netloc:
            target.remove_header('Authorization')
        return target


def get(url):
    req=Request(url,headers={'Authorization':f'Bearer {os.environ["GH_TOKEN"]}',
                            'Accept':'application/vnd.github+json','X-GitHub-Api-Version':'2022-11-28'})
    with build_opener(SafeRedirect()).open(req,timeout=45) as r:return r.read()


def restore():
    repo=os.environ['GITHUB_REPOSITORY']
    run_id=os.environ['GITHUB_RUN_ID']
    base=f'https://api.github.com/repos/{repo}/actions'
    artifacts=[]; page=1
    while True:
        response=json.loads(get(f'{base}/artifacts?name=sportsvalue-state&per_page=100&page={page}'))
        batch=response['artifacts']; artifacts+=batch
        if len(batch)<100:break
        page+=1
    # Never restore current-run output if a previous attempt partially failed.
    previous=artifacts # A same-run retry must recover its latest state, not roll back to yesterday.
    if not previous:
        # A published initialized report proves a journal existed outside Actions.
        # Never silently replace that journal or restart its 28-day paper clock.
        for report in Path('reports/daily').glob('*.md'):
            if 'Paper obligatorio hasta: 20' in report.read_text(encoding='utf-8'):
                raise RuntimeError('An existing paper journal is documented in reports. Migrate the original journal backup before running in Actions; refusing bankroll or paper clock reset.')
        # Actions run history, not missing artifacts alone, decides whether bootstrap is safe.
        runs=json.loads(get(f'{base}/workflows/daily.yml/runs?per_page=100'))['workflow_runs']
        if not any(str(r['id'])==run_id for r in runs):
            raise RuntimeError('Current run missing from history; bootstrap readiness unverified.')
        older=[r for r in runs if str(r['id'])!=run_id]
        if older:raise RuntimeError('Previous automation exists but state is missing. Restore backup; refusing bankroll reset.')
        if int(os.environ.get('GITHUB_RUN_ATTEMPT','1'))!=1:
            raise RuntimeError('First-run retry requires checking original state; refusing automatic reset.')
        if not os.environ.get('BANKROLL_INITIAL_COP'):
            raise RuntimeError('Configure repository variable BANKROLL_INITIAL_COP before first automation run.')
        Path('data').mkdir(exist_ok=True)
        Path('data/automation-state.json').write_text(json.dumps({'initialized_by_run':run_id}))
        print('First automation run: new paper journal authorized by explicit bankroll configuration.')
        return
    artifact=max(previous,key=lambda a:a['created_at'])
    if artifact.get('expired'):raise RuntimeError('Latest state expired. Restore backup; refusing bankroll reset.')
    raw=get(f'{base}/artifacts/{artifact["id"]}/zip')
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        if sum(i.file_size for i in archive.infolist())>64*1024*1024:
            raise RuntimeError('State archive exceeds expected size')
        for item in archive.infolist():
            path=Path(item.filename)
            if path.is_absolute() or '..' in path.parts:raise RuntimeError('Unsafe archive path')
            # upload-artifact common root is data/: journal/, runtime/, automation-state.json
            allowed=(path.parts and path.parts[0] in {'journal','runtime','automation-state.json'})
            if not allowed:raise RuntimeError('Unexpected state archive member')
        archive.extractall('data')
    if not Path('data/journal/ledger.sqlite3').is_file():
        raise RuntimeError('State artifact has no journal; refusing bankroll reset.')
    import sqlite3
    with sqlite3.connect('data/journal/ledger.sqlite3') as c:
        if c.execute('PRAGMA integrity_check').fetchone()[0]!='ok':raise RuntimeError('Journal integrity failure')
        if not c.execute('SELECT * FROM config WHERE id=1').fetchone():raise RuntimeError('Missing journal config')
    print('Persistent journal restored; original bankroll and paper clock preserved.')


if __name__=='__main__':
    try:
        if sys.argv[1:]!=['restore']:raise ValueError('Use restore')
        restore()
    except Exception as error:
        # Network exceptions can include provider data. Print type only plus safe known runtime error.
        safe=str(error) if isinstance(error,RuntimeError) else type(error).__name__
        raise SystemExit(f'Automation state unavailable: {safe}') from None
