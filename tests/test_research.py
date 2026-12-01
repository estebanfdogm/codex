from datetime import date, timedelta
import math
import pytest
from sportsvalue.market import no_vig, consensus, blend
from sportsvalue.models import Football, Elo
from sportsvalue.data import Event, fetch_odds
from sportsvalue.backtest import evaluate, metrics


def event(day, home='A', away='B', hg=1, ag=0):
    return Event(day,'football','test',home,away,hg,ag,
                 {'pinnacle':[2.,3.,4.], 'bwin':[2.1,3.1,3.9]},[2.1,3.1,3.9])


def test_no_vig_and_weighting():
    assert no_vig([2,2]) == [.5,.5]
    a,b = [2.,3.,4.],[3.,4.,2.]
    p = consensus({'pinnacle':a,'bwin':b})
    assert p == pytest.approx([(3*x+y)/4 for x,y in zip(no_vig(a),no_vig(b))])
    assert sum(p)==pytest.approx(1)


@pytest.mark.parametrize('odds',[[1,2],[0,2],[float('nan'),2],[float('inf'),2],[2]])
def test_bad_odds(odds):
    with pytest.raises(ValueError): no_vig(odds)


def test_incomplete_markets_rejected():
    with pytest.raises(ValueError): consensus({'a':[2,2],'b':[2,3,4]})


def test_disagreement_reduces_signal_and_confidence():
    p, confidence = blend([.9,.1],[.5,.5])
    assert p==pytest.approx([.6,.4])
    assert confidence=='bajo'


def test_poisson_distribution_and_elo_learning():
    m = Football()
    assert sum(m.predict('A','B'))==pytest.approx(1)
    original = m.predict('A','B')[0]
    for _ in range(10): m.update('A','B',3,0)
    assert m.predict('A','B')[0]>original
    e = Elo(home_advantage=0)
    assert e.predict('A','B')==[.5,.5]
    assert e.predict('A','B',{'rest_elo':20})[0]>.5


def test_metrics_known_values():
    m=metrics([([.5,.5],0),([.5,.5],1)])
    assert m['log_loss']==pytest.approx(math.log(2))
    assert m['brier']==.5
    assert m['ece']==0
    assert metrics([])['log_loss'] is None


def test_no_same_day_or_future_result_leakage():
    start=date(2024,1,1)
    events=[event(start),event(start,'C','D'),event(start+timedelta(days=1))]
    baseline=evaluate(events,start,start+timedelta(days=3),min_training=0,min_team_games=0)
    events[0].home_score=0
    events[0].away_score=9
    events[-1].home_score=99
    changed=evaluate(events,start,start+timedelta(days=3),min_training=0,min_team_games=0)
    for i in (0,1):
        assert baseline['trace'][i]['own']==changed['trace'][i]['own']
    assert baseline['trace'][2]['trained_before_day']==2
    assert baseline['trace'][2]['own']!=changed['trace'][2]['own']
    # Changing only a future outcome cannot affect any probability.
    events[0].home_score=1; events[0].away_score=0
    future=evaluate(events,start,start+timedelta(days=3),min_training=0,min_team_games=0)
    assert [r['own'] for r in baseline['trace']]==[r['own'] for r in future['trace']]


def test_sparse_data_never_eligible():
    d=date(2024,1,1)
    result=evaluate([event(d)],d,d+timedelta(days=1))
    assert result['metrics']['blend']['n']==0
    assert result['reference_flat_stake_roi'] is None
    assert not result['eligible']


def test_odds_needs_key(monkeypatch,tmp_path):
    monkeypatch.delenv('ODDS_API_KEY',raising=False)
    with pytest.raises(ValueError, match='ODDS_API_KEY'):
        fetch_odds('soccer_epl',tmp_path/'odds.json')


def test_odds_failure_does_not_leak_key(monkeypatch,tmp_path):
    monkeypatch.setenv('ODDS_API_KEY','SECRET_TEST')
    def fail(*args,**kwargs): raise RuntimeError('https://x?key=SECRET_TEST')
    monkeypatch.setattr('sportsvalue.data.urlopen',fail)
    with pytest.raises(RuntimeError) as error:
        fetch_odds('soccer_epl',tmp_path/'odds.json')
    assert 'SECRET_TEST' not in str(error.value)
    assert error.value.__suppress_context__


def test_archive_uses_initial_not_closing_odds(tmp_path):
    from sportsvalue.data import football_archive
    (tmp_path/'E0-2425.csv').write_text(
        'Date,HomeTeam,AwayTeam,FTHG,FTAG,PSH,PSD,PSA,PSCH,PSCD,PSCA,WHH,WHD,WHA,B365H,B365D,B365A\n'
        '01/01/2025,A,B,1,0,2,3,4,1.1,9,20,2,3,4,2,3,4\n')
    rows=football_archive('E0','2425',tmp_path)
    assert rows[0].markets['pinnacle']==[2,3,4]
    assert not rows[0].timestamp_verified


def test_insufficient_team_history_excluded():
    d=date(2024,1,1)
    result=evaluate([event(d)],d,d+timedelta(days=1),min_training=0)
    assert result['excluded']==1
    assert result['trace']==[]
