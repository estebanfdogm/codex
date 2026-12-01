from datetime import datetime,timedelta,timezone
import io
import json
from pathlib import Path
import pytest
from sportsvalue.ledger import Ledger,BOGOTA
from sportsvalue.daily import run_daily
from sportsvalue.notify import send_telegram
from sportsvalue.reporting import render
from sportsvalue.results import settle_pending
from sportsvalue.scheduler import next_run
from sportsvalue.value import Candidate

T=datetime(2026,12,1,8,tzinfo=BOGOTA)


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for k in ('ODDS_API_KEY','TELEGRAM_BOT_TOKEN','TELEGRAM_CHAT_ID','BANKROLL_INITIAL_COP'):
        monkeypatch.delenv(k,raising=False)


def metadata():
    return {('match','1X2: A'):{'home':'A','away':'B','commence_time':'2026-12-01T18:00:00Z',
            'sport_label':'Fútbol','league_label':'Premier','market_label':'Resultado del partido (90 minutos)',
            'selection_label':'A','confidence':'medio','explanation':'EJEMPLO SINTÉTICO: probabilidad de prueba.'}}


def test_hold_report_without_secrets_or_bankroll(tmp_path):
    result=run_daily(tmp_path,T,True)
    report=Path(result['report']).read_text()
    assert 'Hoy no apostar' in report
    assert 'N/D' in report
    assert result['delivery']=='missing_configuration'
    assert result['tickets']==0


def test_daily_bankroll_not_reset_and_delivery_dedup(tmp_path,monkeypatch):
    monkeypatch.setenv('BANKROLL_INITIAL_COP','100000')
    monkeypatch.setenv('TELEGRAM_BOT_TOKEN','TEST_SECRET')
    monkeypatch.setenv('TELEGRAM_CHAT_ID','123')
    sent=[]
    monkeypatch.setattr('sportsvalue.daily.send_telegram',lambda report:sent.append(report) or 99)
    first=run_daily(tmp_path,T,True)
    ledger=Ledger(tmp_path/'data/journal')
    ledger.record('p',['event'],'Ganador A',2,1000,T)
    ledger.settle('p','loss',at=T)
    second=run_daily(tmp_path,T+timedelta(minutes=1),True)
    assert first['delivery']=='sent' and second['delivery']=='already_sent'
    assert len(sent)==1
    assert ledger.status(T+timedelta(minutes=2))['balance_cop']==99000
    assert 'TEST_SECRET' not in Path(second['report']).read_text()


def test_delivery_failure_retains_report_and_allows_retry(tmp_path,monkeypatch):
    monkeypatch.setenv('BANKROLL_INITIAL_COP','100000')
    monkeypatch.setenv('TELEGRAM_BOT_TOKEN','TEST_SECRET');monkeypatch.setenv('TELEGRAM_CHAT_ID','123')
    def fail(report):raise RuntimeError('safe error')
    monkeypatch.setattr('sportsvalue.daily.send_telegram',fail)
    result=run_daily(tmp_path,T,True)
    assert result['delivery']=='failed' and Path(result['report']).exists()
    monkeypatch.setattr('sportsvalue.daily.send_telegram',lambda report:42)
    assert run_daily(tmp_path,T,True)['delivery']=='sent'


def test_conditional_not_recorded_and_quoted_paper_is_recorded_once(tmp_path,monkeypatch):
    monkeypatch.setenv('BANKROLL_INITIAL_COP','100000')
    c=Candidate('match','1X2: A',.8,True,True,True,True)
    monkeypatch.setattr('sportsvalue.daily.build',lambda *args:([c],metadata(),[]))
    first=run_daily(tmp_path,T)
    assert first['conditional']==1
    ledger=Ledger(tmp_path/'data/journal')
    assert ledger.status(T)['exposure_cop']==0
    report=Path(first['report']).read_text()
    assert '13:00' in report and 'EJEMPLO SINTÉTICO' in report
    assert 'Apuesta solo si Betplay paga al menos 1.50' in report
    q=tmp_path/'quotes.csv';q.write_text('partido,mercado,cuota\nmatch,1X2: A,2.00\n')
    import os
    os.utime(q,(T.timestamp(),T.timestamp()))
    second=run_daily(tmp_path,T,quotes_file=q)
    assert second['tickets']==1
    assert ledger.status(T)['exposure_cop']==2000
    third=run_daily(tmp_path,T,quotes_file=q)
    assert third['tickets']==0
    with ledger.connect() as connection:
        assert connection.execute('SELECT COUNT(*) FROM bets').fetchone()[0]==1


def test_render_escapes_provider_text_and_converts_time():
    m=metadata();m[('match','1X2: A')]['home']='<script>*x*'
    t={'events':['match'],'selections':['1X2: A'],'probability':.8,'minimum_odds':1.5,
       'conditional':True,'stake_at_minimum_cop':2000}
    out=render(T,{'tickets':[],'conditional':[t]},m)
    assert '<script>' not in out
    assert '13:00' in out and 'PAPER' in out
    assert 'no se ha verificado' in out


@pytest.mark.parametrize('hour,done,expected_day,expected_hour',[
    (7,False,1,8),(8,False,1,8),(9,False,1,9),(9,True,2,8),(7,True,1,8)])
def test_scheduler_timezone_catchup(hour,done,expected_day,expected_hour):
    result=next_run(T.replace(hour=hour).astimezone(timezone.utc),done)
    assert result.day==expected_day and result.hour==expected_hour
    assert result.tzinfo==BOGOTA


def test_score_settlement_known_result_and_repeat_safe(tmp_path):
    b=Ledger(tmp_path);b.initialize(100000,T)
    b.record('one',['soccer_epl/id'],'1X2: A',2,1000,T)
    calls=[]
    def scores(sport):
        calls.append(sport)
        return [{'id':'id','completed':True,'commence_time':T.isoformat(),
                 'home_team':'A','away_team':'B','scores':[{'name':'A','score':'2'},{'name':'B','score':'1'}]}]
    updated,issues=settle_pending(b,T+timedelta(days=1),scores)
    assert len(updated)==1
    assert b.status(T+timedelta(days=1))['balance_cop']==101000
    assert settle_pending(b,T+timedelta(days=1),scores)==([],[])
    assert calls==['soccer_epl']


@pytest.mark.parametrize('score,complete',[('?',True),('2',False),('-1',True)])
def test_incomplete_scores_do_not_settle(tmp_path,score,complete):
    b=Ledger(tmp_path);b.initialize(100000,T)
    b.record('one',['soccer_epl/id'],'1X2: A',2,1000,T)
    data=[{'id':'id','completed':complete,'commence_time':T.isoformat(),'home_team':'A','away_team':'B',
           'scores':[{'name':'A','score':score},{'name':'B','score':'1'}]}]
    assert settle_pending(b,T+timedelta(days=1),lambda sport:data)[0]==[]
    assert b.status(T+timedelta(days=1))['exposure_cop']==1000


def test_unsupported_settlement_stays_pending(tmp_path):
    b=Ledger(tmp_path);b.initialize(100000,T)
    b.record('one',['ufc/id'],'Ganador A',2,1000,T)
    updated,issues=settle_pending(b,T+timedelta(days=1),lambda s:pytest.fail('No network allowed'))
    assert not updated and issues


def test_telegram_document_transport_and_secret_safe_failure(monkeypatch):
    monkeypatch.setenv('TELEGRAM_BOT_TOKEN','TEST_SECRET');monkeypatch.setenv('TELEGRAM_CHAT_ID','123')
    requests=[]
    def ok(req,timeout):
        requests.append(req)
        return io.BytesIO(json.dumps({'ok':True,'result':{'message_id':7}}).encode())
    monkeypatch.setattr('sportsvalue.notify.urlopen',ok)
    assert send_telegram('Paper report')==7
    assert b'filename="reporte.md"' in requests[0].data
    def fail(*args,**kwargs):raise OSError('TEST_SECRET')
    monkeypatch.setattr('sportsvalue.notify.urlopen',fail)
    with pytest.raises(RuntimeError) as error:send_telegram('Report')
    assert 'TEST_SECRET' not in str(error.value)
    assert error.value.__suppress_context__


def test_missing_telegram_bindings():
    with pytest.raises(ValueError):send_telegram('report')


def test_live_pipeline_never_invents_injury_liquidity_evidence(tmp_path,monkeypatch):
    from sportsvalue import live
    from sportsvalue.data import Event
    monkeypatch.setenv('ODDS_API_KEY','TEST_SECRET')
    monkeypatch.setattr(live,'LEAGUES',{'soccer_epl':('E0','Premier')})
    history=[Event(T.date()-timedelta(days=220-i),'football','E0','A','B',1,0,{},[]) for i in range(220)]
    monkeypatch.setattr(live,'football_archive',lambda *args,**kw:history)
    event={'id':'id','home_team':'A','away_team':'B','commence_time':(T+timedelta(hours=3)).isoformat(),
           'bookmakers':[{'key':book,'last_update':T.isoformat(),'markets':[{'key':'h2h','outcomes':
              [{'name':'A','price':2},{'name':'Draw','price':3},{'name':'B','price':4}]}]} for book in ('pinnacle','bwin')]}
    def odds(sport,path):
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(json.dumps({'events':[event]}))
    monkeypatch.setattr(live,'fetch_odds',odds)
    registry=tmp_path/'validation.json';registry.write_text(json.dumps({'E0-prueba':{'eligible':True}}))
    candidates,meta,diagnostics=live.build(T,tmp_path/'data',registry)
    assert len(candidates)==3
    assert all(c.eligible and c.data_sufficient and not c.qualified for c in candidates)
    assert ('soccer_epl/id','1X2: A') in meta
    for book in event['bookmakers']:book['last_update']=(T-timedelta(hours=2)).isoformat()
    assert live.build(T,tmp_path/'data',registry)[0]==[]


def test_missing_score_timestamp_is_not_settled(tmp_path):
    b=Ledger(tmp_path);b.initialize(100000,T)
    b.record('one',['soccer_epl/id'],'1X2: A',2,1000,T)
    data=[{'id':'id','completed':True,'commence_time':None,'home_team':'A','away_team':'B',
           'scores':[{'name':'A','score':'2'},{'name':'B','score':'1'}]}]
    updated,issues=settle_pending(b,T+timedelta(days=1),lambda sport:data)
    assert not updated and issues
    assert b.status(T+timedelta(days=1))['exposure_cop']==1000
