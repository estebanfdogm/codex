from datetime import datetime,timedelta
import io
import json
from pathlib import Path
from urllib.error import HTTPError,URLError
import pytest
from sportsvalue.application import cycle
from sportsvalue.engine import load_config,render_value,recalibrate,select_value
from sportsvalue.ledger import BOGOTA
from sportsvalue.persistence import flush_outbox
from sportsvalue.tracker import initial_state,command,process_updates,balance,metrics,settle_bet,queue,export_state
from sportsvalue.transport import HTTP,ProviderError,SafeRedirect

T=datetime(2026,12,1,8,tzinfo=BOGOTA)
P={'id':'E0|event','short_id':'TESTID','league':'E0','home':'A','away':'B','outcome':0,'probability':.7,
   'kickoff':(T+timedelta(days=1,hours=7)).isoformat(),'generated_at':T.isoformat(),'result':None}


def state():
    s=initial_state();s['predictions']['TESTID']=dict(P);return s


def update(number,text,chat=123):
    return {'update_id':number,'message':{'date':int(T.timestamp()),'chat':{'id':chat,'type':'private'},'from':{'id':chat},'text':text}}


def test_commands_record_real_separate_from_paper_and_deduplicate():
    s=state()
    process_updates(s,[update(1,'/bankroll 100000'),update(2,'/tomada TESTID 2 1000')],123,'real',T)
    process_updates(s,[update(1,'/bankroll 100000'),update(2,'/tomada TESTID 2 1000')],123,'real',T)
    assert len(s['bets'])==1 and len(s['accounts']['real'])==1 and s['offset']==3
    assert s['accounts']['paper']==[]
    assert 'TESTID' in command(s,'/pendientes','real',T)
    command(s,'/resultado TESTID gano','real',T+timedelta(days=2))
    command(s,'/resultado TESTID gano','real',T+timedelta(days=2))
    assert balance(s,'real')==10100000
    assert metrics(s,'real')['roi']==1 and metrics(s,'real')['yield']==1
    with pytest.raises(ValueError):command(s,'/resultado TESTID perdio','real',T)
    with pytest.raises(ValueError):command(s,'/omitida TESTID','real',T)
    with pytest.raises(ValueError):command(s,'/tomada TESTID 2.1 1000','real',T)


def test_weekly_summary_is_deduplicated_and_uses_previous_week():
    from sportsvalue.engine import weekly
    s=state();cfg=load_config();command(s,'/bankroll 50000','real',T)
    command(s,'/tomada TESTID 2 1000','real',T)
    command(s,'/resultado TESTID gano','real',T+timedelta(days=1))
    monday=T+timedelta(days=6)
    weekly(s,monday,cfg);weekly(s,monday+timedelta(hours=3),cfg)
    messages=[v['text'] for k,v in s['outbox'].items() if k.startswith('weekly:')]
    assert len(messages)==1 and 'Liquidadas: 1' in messages[0] and 'E0:' in messages[0] and '1X2:' in messages[0]


def test_provider_quota_reserve_prevents_request(monkeypatch):
    monkeypatch.setenv('ODDS_API_KEY','TEST_ONLY')
    s=initial_state();s['quota']={'remaining':1}
    def forbidden(*args,**kwargs):pytest.fail('Quota reserve should prevent network use')
    h=HTTP(s,load_config(),opener=forbidden)
    with pytest.raises(ProviderError,match='cuota reservada'):h.odds('soccer_epl')


def test_repeated_daily_report_does_not_overwrite_published_minimum():
    s=state();cfg=load_config();cfg.update(min_calibration_samples=0,require_historical_validation=False)
    command(s,'/bankroll 50000','real',T)
    p=s['predictions']['TESTID'];p['kickoff']=(T+timedelta(hours=7)).isoformat()
    p.update(live_market=[.6,.2,.2],live_at=T.isoformat(),recommended_min=1.8,recommended_mode='real')
    s['calibration']={'validated':True,'samples':100,'temperature':1.}
    rows=select_value(s,T,cfg,{})
    assert rows and p['recommended_min']==1.8


def test_foreign_sender_cannot_modify_balance_and_bad_commands_are_acknowledged():
    s=state()
    process_updates(s,[update(1,'/bankroll 999999',999),update(2,'/bankroll nonsense'),update(3,'/tomada TESTID nan 1000')],123,'real',T)
    assert balance(s,'real') is None and not s['bets'] and len(s['outbox'])==2
    assert s['offset']==4
    forged=update(4,'/bankroll 555');forged['message']['from']['id']=999
    process_updates(s,[forged],123,'real',T)
    assert balance(s,'real') is None


def test_bankroll_adjustment_is_audited_not_a_history_reset():
    s=state();command(s,'/bankroll 100000','real',T);command(s,'/tomada TESTID 2 1000','real',T)
    command(s,'/resultado TESTID perdio','real',T+timedelta(days=1))
    command(s,'/bankroll 120000','real',T+timedelta(days=2))
    assert len(s['bets'])==1 and len(s['accounts']['real'])==2 and balance(s,'real')==12000000
    assert metrics(s,'real')['pnl_cop']==-1000


def test_metrics_clv_streak_drawdown_and_sqlite_csv_export(tmp_path):
    s=state();command(s,'/bankroll 100000','real',T);command(s,'/tomada TESTID 2 1000','real',T)
    b=s['bets']['real:TESTID'];b['closing']={'odds':1.8,'at':(T+timedelta(hours=1)).isoformat(),'book':'pinnacle'}
    command(s,'/resultado TESTID perdio','real',T+timedelta(days=1))
    m=metrics(s,'real');assert m['clv']==pytest.approx(2/1.8-1) and m['streak']==-1 and m['max_drawdown']==.01
    export_state(s,tmp_path)
    import sqlite3
    with sqlite3.connect(tmp_path/'tracking.sqlite3') as db:assert db.execute('SELECT count(*) FROM bets').fetchone()[0]==1
    assert 'real:TESTID' in (tmp_path/'bets.csv').read_text()
    b['closing']['at']=(T-timedelta(minutes=1)).isoformat()
    assert metrics(s,'real')['clv'] is None


def test_outbox_commits_before_send_and_keeps_uncertain_delivery():
    s=initial_state();queue(s,'a','Confirmación')
    events=[]
    class Store:
        state=s
        def save(self,*args):events.append(s['outbox']['a']['status'])
    class TG:
        def send(self,text):
            assert events==['sending']
            raise ProviderError('Telegram','timeout',True)
    with pytest.raises(ProviderError):flush_outbox(Store(),TG())
    assert s['outbox']['a']['status']=='uncertain'
    flush_outbox(Store(),TG())
    assert events==['sending','uncertain']


class Response(io.BytesIO):
    def __init__(self,body,headers=None):super().__init__(body);self.headers=headers or {}


def test_http_backoff_cache_rate_limit_and_no_secret_in_error():
    calls=[];sleeps=[]
    def opener(req,timeout):
        calls.append(req)
        if len(calls)==1:raise HTTPError(req.full_url,429,'limit',{'Retry-After':'1'},None)
        return Response(b'{"ok":true}')
    s=initial_state();cfg=load_config();h=HTTP(s,cfg,clock=lambda:123,sleep=sleeps.append,opener=opener)
    assert h.request('https://example/data','Source',ttl=60)=={'ok':True}
    assert h.request('https://example/data','Source',ttl=60)=={'ok':True}
    assert len(calls)==2 and len(sleeps)==1
    def fail(req,timeout):raise URLError('PRIVATE_TOKEN')
    h.opener=fail
    with pytest.raises(ProviderError) as error:h.request('https://example/send','Telegram',fields={'text':'hello'})
    assert error.value.uncertain and 'PRIVATE_TOKEN' not in str(error.value)
    assert all('PRIVATE_TOKEN' not in str(v) for v in s.values())


def test_cross_host_redirect_drops_credentials():
    from urllib.request import Request
    req=Request('https://api.github.com/file',headers={'Authorization':'Bearer TEST','x-api-key':'TEST'})
    moved=SafeRedirect().redirect_request(req,None,302,'Found',{},'https://blob.example/file')
    assert not moved.has_header('Authorization') and not moved.has_header('X-api-key')


def test_minimal_report_and_config_validation(tmp_path):
    assert render_value([])=='Hoy no hay apuestas con valor'
    cfg=Path('config.yaml').read_text().replace('mode: real','mode: invalid')
    p=tmp_path/'config.yaml';p.write_text(cfg)
    with pytest.raises(ValueError):load_config(p)
    assert load_config()['mode']=='real'


class Feed:
    def __init__(self):self.after=False;self.at=T
    def request(self,url,provider,**kwargs):
        if 'fixtures.csv' in url:
            return b'Div,Date,Time,HomeTeam,AwayTeam\nE0,02/12/2026,20:00,A,B\n'
        header='Date,HomeTeam,AwayTeam,FTHG,FTAG\n'
        rows=''.join(f'{(T-timedelta(days=201-i)):%d/%m/%Y},A,B,2,1\n' for i in range(200))
        if self.after:rows+='02/12/2026,A,B,2,0\n'
        return (header+rows).encode()
    def odds(self,sport,endpoint='odds',ttl=0):
        if endpoint=='scores':return []
        return [{'id':'api-1','home_team':'A','away_team':'B','commence_time':P['kickoff'],
                 'bookmakers':[{'key':book,'last_update':(self.at-timedelta(minutes=1)).isoformat(),
                    'markets':[{'key':'h2h','outcomes':[{'name':'A','price':2.0},{'name':'Draw','price':3.5},{'name':'B','price':4.0}]}]} for book in ['pinnacle','bwin']]}]


def test_daily_verifies_feeds_without_today_candidates_but_monitor_does_not():
    from sportsvalue.engine import update_quotes
    s=initial_state();cfg=load_config();calls=[]
    class EmptyFeed:
        def odds(self,sport,**kwargs):calls.append(sport);return []
    assert update_quotes(s,EmptyFeed(),T,cfg,monitor=True)==[]
    assert calls==[] and 'provider_health' not in s
    assert update_quotes(s,EmptyFeed(),T,cfg)==[]
    assert set(calls)=={'soccer_epl','soccer_spain_la_liga'}
    assert all(v['status']=='ok' and v['events']==0 for v in s['provider_health'].values())


def test_e2e_synthetic_data_model_value_report_commands_closing_settlement(tmp_path):
    s=initial_state();cfg=load_config();cfg.update(leagues=['E0'],min_calibration_samples=10,require_historical_validation=False)
    command(s,'/bankroll 100000','real',T)
    for i in range(10):
        old=dict(P,id=f'old-{i}',short_id=f'OLD{i}',probability=.7,actual=0,outcome=0,
                 generated_at=(T-timedelta(days=30+i)).isoformat(),kickoff=(T-timedelta(days=29+i)).isoformat())
        s['predictions'][f'OLD{i}']=old
    class TG:
        chat='123'
        inbox=[]
        sent=[]
        def updates(self,offset):return [u for u in self.inbox if u['update_id']>=offset]
        def send(self,text):
            assert store.saved and any(v['status']=='sending' for v in store.saved[-1]['outbox'].values())
            self.sent.append(text);return len(self.sent)
    class Store:
        state=s
        saved=[]
        def save(self,*args):self.saved.append(json.loads(json.dumps(s)))
    store=Store()
    tg=TG();feed=Feed()
    # Generate a real prospective prediction for tomorrow (synthetic feed).
    cycle(s,tg,feed,T,cfg,'daily',{})
    ident=next(k for k in s['predictions'] if not k.startswith('OLD'))
    tomorrow=T+timedelta(days=1);feed.at=tomorrow
    cycle(s,tg,feed,tomorrow,cfg,'daily',{})
    report=s['outbox'][f'daily:real:{tomorrow.date()}']['text']
    assert ident in report and 'Stake:' in report and 'Confianza:' in report
    assert 'garantiz' not in report and 'advertencia' not in report
    flush_outbox(store,tg)
    assert any(ident in message for message in tg.sent)
    tg.inbox=[update(50,f'/tomada {ident} 2 1000')]
    cycle(s,tg,feed,tomorrow,cfg,'commands',{})
    assert len(s['bets'])==1
    before=datetime.fromisoformat(P['kickoff'])-timedelta(minutes=10);feed.at=before
    cycle(s,tg,feed,before,cfg,'monitor',{})
    assert s['bets']['real:'+ident]['closing']['book']=='pinnacle'
    feed.after=True
    cycle(s,tg,feed,T+timedelta(days=2),cfg,'commands',{})
    assert s['bets']['real:'+ident]['result']=='gano' and balance(s,'real')==10100000
    flush_outbox(store,tg)
    cycle(s,tg,feed,T+timedelta(days=2),cfg,'commands',{})
    assert len(s['bets'])==1 and balance(s,'real')==10100000
    sent_count=len(tg.sent);flush_outbox(store,tg);assert len(tg.sent)==sent_count
    export_state(s,tmp_path/'record')
    import os
    if os.environ.get('E2E_RESULT_PATH'):
        result={'scenario':'isolated_simulated_feeds_and_telegram','production_bets_created':0,
                'stages':['data','model','value','report','telegram_simulator','record','closing_snapshot','settlement','csv','sqlite'],
                'initial_balance_cop':100000,'final_balance_cop':101000,'stake_cop':1000,'profit_cop':1000,
                'bets':len(s['bets']),'settlement':'gano','duplicate_send_on_repeat':False,'duplicate_settlement_on_repeat':False}
        output=Path(os.environ['E2E_RESULT_PATH']);output.parent.mkdir(parents=True,exist_ok=True)
        output.write_text(json.dumps(result,indent=2),encoding='utf-8')


def test_auto_disable_requires_both_negative_roi_and_clv_with_sample():
    s=state();cfg=load_config();cfg.update(min_disable_samples=2,min_clv_samples=2)
    command(s,'/bankroll 100000','real',T)
    for i in range(2):
        ident=f'X{i}';s['predictions'][ident]=dict(P,short_id=ident)
        command(s,f'/tomada {ident} 2 1000','real',T)
        s['bets']['real:'+ident]['closing']={'odds':2.2,'at':(T+timedelta(hours=1)).isoformat(),'book':'pinnacle'}
        settle_bet(s,'real:'+ident,'perdio',T+timedelta(days=1),'test')
    recalibrate(s,T+timedelta(days=2),cfg)
    assert {'sport:football','league:E0','market:1X2'}<=set(s['disabled'])


def test_git_state_conflict_aborts_before_external_confirmation(tmp_path):
    import subprocess
    from sportsvalue.persistence import GitStore,StateConflict
    remote=tmp_path/'remote.git';source=tmp_path/'source'
    def git(*args,cwd=None):
        return subprocess.run(['git',*map(str,args)],cwd=cwd,capture_output=True,text=True,check=True).stdout
    git('init','--bare',remote);git('clone',remote,source)
    git('config','user.email','test@example.com',cwd=source);git('config','user.name','Test',cwd=source)
    export_state(initial_state(),source/'tracking')
    git('add','tracking',cwd=source);git('commit','-m','Bootstrap',cwd=source)
    git('push','origin','HEAD:data',cwd=source)
    first=GitStore(source,tmp_path/'first');second=GitStore(source,tmp_path/'second')
    command(first.state,'/bankroll 100000','real',T);first.save()
    command(second.state,'/bankroll 200000','real',T)
    with pytest.raises(StateConflict,match='Conflicto'):
        second.save()
    recovered=GitStore(source,tmp_path/'recovered')
    assert balance(recovered.state,'real')==10000000


def test_authorized_initial_real_bankroll_runs_once_without_resetting_adjustments():
    s=initial_state();cfg=load_config()
    class TG:
        chat='123'
        def updates(self,offset):return []
    cycle(s,TG(),object(),T,cfg,'monitor',{})
    assert balance(s,'real')==5000000 and len(s['accounts']['real'])==1
    command(s,'/bankroll 45000','real',T+timedelta(minutes=1))
    cycle(s,TG(),object(),T+timedelta(minutes=2),cfg,'monitor',{})
    assert balance(s,'real')==4500000 and len(s['accounts']['real'])==2
    assert s['accounts']['paper']==[]
