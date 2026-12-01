from datetime import datetime,timedelta
import csv
import pytest
from sportsvalue.ledger import Ledger,BOGOTA
from sportsvalue.planner import plan,load_betplay_csv
from sportsvalue.value import Candidate

T=datetime(2026,12,1,8,tzinfo=BOGOTA)


@pytest.fixture
def book(tmp_path):
    b=Ledger(tmp_path/'journal'); b.initialize(100000,T); return b


def add(b,i,stake=2000,t=T):
    b.record(str(i),[f'event-{i}'],'Ganador A',2,stake,t)


def test_settlement_bankroll_csv_and_idempotency(book):
    add(book,1)
    assert book.status(T)['available_cop']==98000
    book.settle('1','win',closing=1.8,at=T+timedelta(hours=2))
    book.settle('1','win',closing=1.8,at=T+timedelta(hours=2))
    s=book.status(T+timedelta(hours=3))
    assert s['balance_cop']==102000
    assert s['roi']==1
    rows=list(csv.DictReader((book.directory/'bets.csv').open()))
    assert len(rows)==1
    assert float(rows[0]['clv'])==pytest.approx(2/1.8-1)
    with pytest.raises(ValueError):book.settle('1','loss',at=T+timedelta(hours=3))


def test_daily_budget_includes_pending(book):
    add(book,1); add(book,2); add(book,3,1000)
    assert book.status(T)['risk_budget_cop']==0
    with pytest.raises(ValueError): add(book,4,1)
    for i in (1,2,3):book.settle(str(i),'loss',at=T+timedelta(hours=1))
    assert book.status(T+timedelta(hours=2))['message']=='Hoy no apostar'
    assert book.status(T+timedelta(days=1))['risk_budget_cop']==4750


def test_weekly_stop_persists_across_days(book):
    for day,stakes in enumerate(((2000,2000,1000),(1900,1900,950),(250,))):
        for j,stake in enumerate(stakes):
            ident=f'{day}-{j}'; at=T+timedelta(days=day)
            add(book,ident,stake,at)
        for j,stake in enumerate(stakes):
            book.settle(f'{day}-{j}','loss',at=at)
    assert book.status(T+timedelta(days=3))['weekly_loss_cop']==10000
    assert book.status(T+timedelta(days=3))['risk_budget_cop']==0
    assert book.status(T+timedelta(days=6))['risk_budget_cop']>0 # Monday resets week


def test_ticket_count_void_and_overlap(book):
    add(book,1,100)
    with pytest.raises(ValueError):book.record('other',['event-1'],'Otro mercado',2,100,T)
    book.settle('1','void',at=T)
    for i in range(2,6):add(book,i,100)
    assert book.status(T)['slots']==0
    with pytest.raises(ValueError): add(book,6,100)


def test_paper_lock_separate_balances_and_drawdown(book):
    with pytest.raises(ValueError):book.record('live',['x'],'A',2,100,T,mode='manual')
    add(book,1); book.settle('1','loss',at=T)
    assert book.status(T)['drawdown']==.02
    assert book.status(T)['max_drawdown']==.02
    future=T+timedelta(days=28)
    book.record('manual',['x'],'A',2,100,future,mode='manual')
    assert book.status(future,mode='manual')['balance_cop']==100000
    assert book.status(future)['balance_cop']==98000


def test_reinitialize_cannot_reset_paper_clock_or_bankroll(book):
    with pytest.raises(ValueError):book.initialize(200000,T)
    book.initialize(100000,T+timedelta(days=20))
    assert not book.status(T+timedelta(days=29))['paper_required']


def test_invalid_inputs_and_backdated_operations(book):
    with pytest.raises(ValueError):book.record('1',['x'],'A',2,3000,T)
    with pytest.raises(ValueError):book.record('1',['x','y'],'A',2,100,T)
    with pytest.raises(ValueError):book.record('1',['x'],'A',float('nan'),100,T)
    with pytest.raises(ValueError):book.status(T.replace(tzinfo=None))
    add(book,1)
    with pytest.raises(ValueError):book.settle('1','loss',at=T-timedelta(seconds=1))


def test_planner_caps_portfolio_and_filters(book):
    candidates=[Candidate(str(i),'A',.8,True,True,True,True) for i in range(8)]
    candidates.append(Candidate('invalid','A',.99))
    p=plan(candidates,book,T,{(str(i),'A'):2. for i in range(8)})
    assert len(p['tickets'])==3
    assert p['maximum_planned_exposure_cop']==5000
    assert sum(t['stake_cop'] for t in p['tickets'])==5000
    assert plan([Candidate('x','A',.8)],book,T)['message']=='Hoy no apostar'
    conditional=plan(candidates,book,T)
    assert len(conditional['conditional'])<=5
    assert not conditional['tickets']
    assert book.status(T)['exposure_cop']==0 # Planning is not placing/recording a wager.


def test_betplay_csv(tmp_path):
    p=tmp_path/'odds.csv'; p.write_text('partido,mercado,cuota\nA-B,Ganador A,2.10\n')
    assert load_betplay_csv(p)=={('A-B','Ganador A'):2.1}
    p.write_text('partido,mercado,cuota\nA-B,A,2\nA-B,A,2.1\n')
    with pytest.raises(ValueError):load_betplay_csv(p)


def test_cli_roundtrip_and_limit_rejection(tmp_path):
    import subprocess,sys,json
    base=[sys.executable,'-m','sportsvalue','journal','--directory',str(tmp_path/'cli')]
    def run(*args):return subprocess.run([*base,*args],capture_output=True,text=True)
    assert run('status').returncode==1
    assert run('init','--bankroll','100000').returncode==0
    args=['record','--id','cli','--event','A-B','--market','Ganador A','--odds','2','--stake','1000']
    assert run(*args).returncode==0
    rejected=run('record','--id','over','--event','C-D','--market','Ganador C','--odds','2','--stake','3000')
    assert rejected.returncode==1
    settled=run('settle','--id','cli','--result','loss')
    assert settled.returncode==0
    assert json.loads(settled.stdout)['balance_cop']==99000
    assert (tmp_path/'cli'/'bets.csv').exists()
