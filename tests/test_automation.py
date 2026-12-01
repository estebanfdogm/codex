import importlib.util
import io
import json
from pathlib import Path
import sqlite3
import zipfile
import pytest
from sportsvalue.ledger import Ledger,BOGOTA
from datetime import datetime

SCRIPT=Path(__file__).resolve().parents[1]/'scripts/action_state.py'
spec=importlib.util.spec_from_file_location('action_state',SCRIPT)
state=importlib.util.module_from_spec(spec);spec.loader.exec_module(state)


@pytest.fixture
def action(tmp_path,monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv('GITHUB_REPOSITORY','owner/repo')
    monkeypatch.setenv('GITHUB_RUN_ID','20')
    monkeypatch.setenv('GITHUB_RUN_ATTEMPT','1')
    monkeypatch.setenv('BANKROLL_INITIAL_COP','100000')
    return tmp_path


def test_first_bootstrap_requires_explicit_bankroll(action,monkeypatch):
    def get(url):
        return json.dumps({'artifacts':[]} if '/artifacts?' in url else {'workflow_runs':[{'id':20}]}).encode()
    monkeypatch.setattr(state,'get',get)
    monkeypatch.delenv('BANKROLL_INITIAL_COP')
    with pytest.raises(RuntimeError,match='BANKROLL_INITIAL'):state.restore()
    monkeypatch.setenv('BANKROLL_INITIAL_COP','100000')
    state.restore()
    assert Path('data/automation-state.json').exists()


def test_lost_state_never_resets_bankroll(action,monkeypatch):
    def get(url):
        return json.dumps({'artifacts':[]} if '/artifacts?' in url else {'workflow_runs':[{'id':20},{'id':19}]}).encode()
    monkeypatch.setattr(state,'get',get)
    with pytest.raises(RuntimeError,match='state is missing'):state.restore()


def test_documented_external_journal_blocks_new_paper_clock(action,monkeypatch):
    reports=action/'reports/daily';reports.mkdir(parents=True)
    (reports/'2026-12-01.md').write_text('Paper obligatorio hasta: 2026-12-29T13:03:58.474243-05:00.')
    monkeypatch.setattr(state,'get',lambda url:json.dumps({'artifacts':[]}).encode())
    with pytest.raises(RuntimeError,match='Migrate the original journal'):state.restore()
    assert not (action/'data/automation-state.json').exists()


def artifact_get(raw,expired=False):
    artifact={'id':1,'created_at':'2026-12-01T13:00:00Z','expired':expired,'workflow_run':{'id':19}}
    return lambda url: json.dumps({'artifacts':[artifact]}).encode() if '/artifacts?' in url else raw


def test_recover_journal_retains_paper_clock_and_balance(action,monkeypatch):
    b=Ledger(action/'source');t=datetime(2026,12,1,8,tzinfo=BOGOTA)
    b.initialize(100000,t);b.record('one',['event'],'A',2,1000,t);b.settle('one','loss',at=t)
    archive=io.BytesIO()
    with zipfile.ZipFile(archive,'w') as z:z.writestr('journal/ledger.sqlite3',b.db.read_bytes())
    monkeypatch.setattr(state,'get',artifact_get(archive.getvalue()))
    state.restore()
    recovered=Ledger(action/'data/journal').status(t)
    assert recovered['balance_cop']==99000
    assert recovered['paper_until']=='2026-12-29T08:00:00-05:00'


def test_expired_and_unsafe_archives_fail_closed(action,monkeypatch):
    monkeypatch.setattr(state,'get',artifact_get(b'',expired=True))
    with pytest.raises(RuntimeError,match='expired'):state.restore()
    archive=io.BytesIO()
    with zipfile.ZipFile(archive,'w') as z:z.writestr('../escape','x')
    monkeypatch.setattr(state,'get',artifact_get(archive.getvalue()))
    with pytest.raises(RuntimeError,match='Unsafe'):state.restore()
    assert not (action.parent/'escape').exists()


def test_cross_host_redirect_strips_github_authorization():
    from urllib.request import Request
    request=Request('https://api.github.com/zip',headers={'Authorization':'Bearer SECRET'})
    redirected=state.SafeRedirect().redirect_request(request,None,302,'Found',{},'https://blob.example/state.zip')
    assert not redirected.has_header('Authorization')
