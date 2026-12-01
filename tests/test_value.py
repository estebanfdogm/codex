import pytest
from sportsvalue.value import Candidate,minimum_odds,stake_cop,conditional_singles,conditional_combinations


def candidate(event,p=.8,**kw):
    return Candidate(event,'Ganador',p,**dict(eligible=True,data_sufficient=True,injuries_confirmed=True,liquid=True,**kw))


def test_strict_threshold_and_bounds():
    assert minimum_odds(.7)==1.51
    assert minimum_odds(.5)==2.11
    assert minimum_odds(.3) is None
    assert minimum_odds(.9)==1.5


@pytest.mark.parametrize('p',[0,1,float('nan'),float('inf'),-.2])
def test_invalid_probability(p):
    with pytest.raises(ValueError):minimum_odds(p)


def test_stake_caps_and_no_value():
    assert stake_cop(.8,2,100000,5000)==2000
    assert stake_cop(.8,2,100000,500)==500
    assert stake_cop(.5,2,100000,5000)==0
    assert stake_cop(.8,4,100000,5000)==0


def test_no_unvalidated_candidates():
    assert conditional_singles([Candidate('A','Ganador',.8)],100000,5000)==[]
    assert conditional_combinations([candidate('B'),Candidate('A','Ganador',.8)],100000,5000)==[]


def test_combinations_are_conservative_and_disabled():
    out=conditional_combinations([candidate('A'),candidate('B')],100000,5000)
    assert out[0]['probability_lower_bound']==pytest.approx(.6)
    assert out[0]['probability_lower_bound'] < .8*.8
    assert not out[0]['enabled_for_recommendations']
    assert conditional_combinations([candidate('A'),candidate('A')],100000,5000)==[]


def test_impossible_value_combination_discarded():
    assert conditional_combinations([candidate('A',.6),candidate('B',.6)],100000,5000)==[]
