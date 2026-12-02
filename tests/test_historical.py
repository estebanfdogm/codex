from copy import deepcopy
from datetime import date,datetime,timedelta
import pytest
from sportsvalue.engine import load_config,select_value
from sportsvalue.historical import parse,predictions,simulate,intervals,eligibility,archives,run,MODEL
from sportsvalue.strategy import stake,limits,qualified,fingerprint
from sportsvalue.tracker import initial_state
from sportsvalue.ledger import BOGOTA
from sportsvalue.transport import HTTP,ProviderError


def rows(n=12):
    return [dict(day=date(2020,1,1)+timedelta(days=i//2),league='E0',season='1920',home='A' if i%2 else 'C',
                 away='B' if i%2 else 'D',hg=2,ag=1,opening=[2,3.5,4],offer=[2,3.5,4],closing=[1.8,3.5,5]) for i in range(n)]


def test_walk_forward_no_same_day_or_future_result_leakage():
    before=rows();after=deepcopy(before)
    for r in after[6:]:r.update(hg=0,ag=8)
    a=predictions(before,min_training=2,min_team=1);b=predictions(after,min_training=2,min_team=1)
    day=before[6]['day']
    assert [(p['own'],p['trained_before_day']) for p in a if p['day']<=day]==[(p['own'],p['trained_before_day']) for p in b if p['day']<=day]
    assert a[-1]['own']!=b[-1]['own']


def test_closing_prices_never_change_probability_or_stake():
    cfg=load_config();a=rows(40)
    for r in a:r.update(own=[.7,.2,.1],market=[.5,.3,.2],y=0)
    b=deepcopy(a)
    for r in b:r['closing']=[10,2,2]
    x=simulate(a,{'E0':.5},cfg);y=simulate(b,{'E0':.5},cfg)
    assert x['bets'] and [(v['stake'],v['pnl']) for v in x['bets']]==[(v['stake'],v['pnl']) for v in y['bets']]
    assert x['bets'][0]['clv']!=y['bets'][0]['clv']


def test_stake_minimum_rounding_never_overrides_caps_or_budget():
    c=load_config();bank=5_000_000
    assert stake(bank,.3501,3,250_000,c)==50_000
    assert stake(bank,.7,2,40_000,c)==0
    assert stake(2_000_000,.7,2,250_000,c)==0
    assert stake(bank,.8,2,250_000,c)==100_000
    assert stake(bank,.52,2,250_000,c)==0


def test_weekly_loss_and_pending_exposure_block_recommendations():
    c=load_config();at=datetime(2026,12,2,8,tzinfo=BOGOTA)
    settled={'placed_at':(at-timedelta(days=1)).isoformat(),'settled_at':(at-timedelta(days=1)).isoformat(),'stake':500_000,'pnl':-500_000,'result':'perdio'}
    assert limits(4_500_000,[settled],at,c)[1]==0
    pending={'placed_at':at.isoformat(),'stake':250_000,'result':None}
    assert limits(5_000_000,[pending],at,c)[1]==0


def test_week_bootstrap_and_gate_reject_positive_point_with_uncertain_interval():
    c=load_config();bets=[{'day':str(date(2020,1,1)+timedelta(days=7*i)),'pnl':100 if i%2 else -99,'stake':100,'clv':.01 if i%2 else -.009} for i in range(40)]
    a=intervals(bets,100,.95,1)
    assert a==intervals(bets,100,.95,1) and a['roi'][0]<0<a['roi'][1]
    result={'bets':400,'clv_n':400,'roi':.005,'clv':.0005,'ci':a}
    assert not eligibility(result,c)[0]
    result['ci']={'weeks':40,'roi':[.001,.1],'clv':[.001,.02]}
    assert eligibility(result,c)==(True,[])
    result['bets']=299
    assert not eligibility(result,c)[0]


def test_eligibility_is_invalidated_by_strategy_changes():
    c=load_config();s=initial_state()
    s['historical_validation']={'model_version':MODEL,'strategy_fingerprint':fingerprint(c),'leagues':{'E0':{'eligible':True}}}
    assert qualified(s,'E0',c) and not qualified(s,'SP1',c)
    c['min_bet_cop']=600
    assert not qualified(s,'E0',c)


def test_qualified_history_can_replace_prospective_wait_but_only_for_matching_policy():
    c=load_config();s=initial_state();at=datetime(2026,12,1,8,tzinfo=BOGOTA)
    s['accounts']['real']=[{'at':at.isoformat(),'delta':5_000_000}]
    p={'id':'p','short_id':'P','league':'E0','home':'A','away':'B','outcome':0,'probability':.75,
       'kickoff':(at+timedelta(hours=6)).isoformat(),'history_start_year':2017,
       'live_market':[.6,.2,.2],'live_at':at.isoformat(),
       'reference_live':{'probabilities':[.6,.2,.2],'at':at.isoformat(),'odds':2}}
    s['predictions']['P']=p
    s['historical_validation']={'model_version':MODEL,'strategy_fingerprint':fingerprint(c),'leagues':{'E0':{'eligible':True,'own_weight':.5}}}
    assert not s['calibration'] and select_value(s,at,c)
    p['league']='SP1'
    assert select_value(s,at,c)==[]
    p['league']='E0';p['history_start_year']=2022
    assert select_value(s,at,c)==[]


def test_archive_cache_keeps_raw_csv_and_hash_without_redownload(tmp_path):
    c=load_config();c.update(backtest_leagues=['E0'],backtest_start_year=2019,backtest_end_year=2019)
    header='Date,HomeTeam,AwayTeam,FTHG,FTAG,B365H,B365D,B365A,PSH,PSD,PSA,PSCH,PSCD,PSCA\n'
    raw=(header+''.join(f'01/01/2020,A{i},B{i},1,0,2,3,4,2,3,4,1.9,3,4\n' for i in range(250))).encode()
    class Feed:
        calls=0
        def request(self,*args,**kwargs):self.calls+=1;return raw
    feed=Feed();a,m=archives(feed,tmp_path,c);b,n=archives(feed,tmp_path,c)
    assert feed.calls==1 and a==b and m==n and m[0]['paired_odds']==250
    assert (tmp_path/'E0-1920.csv').read_bytes()==raw


def test_live_reuses_cached_two_digit_season_dates(tmp_path):
    from sportsvalue.engine import load_histories
    header=b'Date,HomeTeam,AwayTeam,FTHG,FTAG\n'
    (tmp_path/'SP1-1718.csv').write_bytes(header+b'18/08/17,A,B,1,0\n')
    c=load_config();c['leagues']=['SP1']
    class Feed:
        history_directory=tmp_path
        calls=[]
        def request(self,url,*args,**kwargs):
            assert '/1819/' in url
            self.calls.append(url);return header+b'17/08/2018,A,B,0,1\n'
    feed=Feed();history,issues=load_histories(feed,datetime(2018,9,1,tzinfo=BOGOTA),c)
    assert not issues and len(feed.calls)==1
    assert [e.day for e in history['SP1']]==[date(2017,8,18),date(2018,8,17)]


def test_unreliable_pinnacle_period_excluded_and_missing_close_is_not_imputed():
    raw=b'Date,HomeTeam,AwayTeam,FTHG,FTAG,B365H,PSH,PSCH\n22/07/2025,A,B,1,0,2,2,\n23/07/2025,C,D,1,0,2,2,2\n'
    p=parse(raw,'E0','2526')
    assert len(p)==1 and p[0]['closing'] is None


def test_monthly_budget_and_league_limit_before_requests(monkeypatch):
    c=load_config();s=initial_state();at=datetime(2026,12,1,tzinfo=BOGOTA)
    s['quota']={'month':'2026-12','day':'2026-12-01','remaining':31,'used_month':469,'used_today':0}
    h=HTTP(s,c,clock=lambda:at.timestamp(),opener=lambda *a,**k:pytest.fail('Quota must block request'))
    with pytest.raises(ProviderError):h.request('https://api.the-odds-api.com/v4/sports/soccer_epl/odds/','Odds API')
    monkeypatch.setenv('ODDS_API_KEY','TEST');h.sports={'one','two'}
    with pytest.raises(ProviderError,match='ligas'):h.odds('three')


def test_holdout_outcomes_do_not_choose_development_weights(monkeypatch):
    import sportsvalue.historical as hist
    c=load_config();c.update(backtest_leagues=['E0'],backtest_bootstrap_samples=50,backtest_development_start='2019-01-01',backtest_holdout_start='2020-01-01')
    prepared=[]
    for start in [date(2019,1,1),date(2020,1,1)]:
        for i in range(40):
            prepared.append(dict(day=start+timedelta(days=i),league='E0',home='A',away='B',own=[.7,.2,.1],market=[.5,.3,.2],offer=[2,3.5,4],closing=[1.8,3.5,5],y=i%3))
    monkeypatch.setattr(hist,'predictions',lambda r:r)
    a,_=run(prepared,[],c);changed=deepcopy(prepared)
    for r in changed:
        if r['day']>=date(2020,1,1):r['y']=0
    b,_=run(changed,[],c)
    assert a['leagues']['E0']['own_weight']==b['leagues']['E0']['own_weight']
    assert a['development_trials']==b['development_trials']
