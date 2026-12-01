"""Conditional thresholds and conservative combination evaluation. No execution."""
from dataclasses import dataclass
from decimal import Decimal, ROUND_FLOOR
from itertools import combinations
import math


@dataclass(frozen=True)
class Candidate:
    event: str
    selection: str
    probability: float
    eligible: bool = False
    data_sufficient: bool = False
    injuries_confirmed: bool = False
    liquid: bool = False

    @property
    def qualified(self):
        return all((self.eligible,self.data_sufficient,self.injuries_confirmed,self.liquid))


def validate_probability(p):
    if not math.isfinite(p) or not 0 < p < 1:
        raise ValueError('Probability must be finite and strictly between 0 and 1')


def minimum_odds(p):
    """Smallest hundredth with STRICTLY >5% model edge, within [1.50,3.50]."""
    validate_probability(p)
    threshold = Decimal('1.05') / Decimal(str(p))
    odds = max(Decimal('1.50'), (threshold*100).to_integral_value(rounding=ROUND_FLOOR)/100+Decimal('.01'))
    return float(odds) if odds <= Decimal('3.50') else None


def stake_cop(p, odds, bankroll, risk_budget):
    validate_probability(p)
    if any(not math.isfinite(v) for v in (odds,bankroll,risk_budget)) or odds<=1 or bankroll<0 or risk_budget<0:
        raise ValueError('Invalid bankroll/odds/risk budget')
    if not 1.5<=odds<=3.5 or p*odds-1<=.05:
        return 0
    kelly = max(0.,(p*odds-1)/(odds-1))*.25
    return math.floor(min(bankroll*kelly,bankroll*.02,risk_budget))


def conditional_singles(candidates,bankroll,risk_budget):
    if any(not math.isfinite(v) or v<0 for v in (bankroll,risk_budget)):
        raise ValueError('Invalid bankroll or risk budget')
    output=[]
    for c in candidates:
        validate_probability(c.probability)
        if not c.qualified:
            continue
        odds=minimum_odds(c.probability)
        if odds is not None:
            output.append({'events':[c.event],'selections':[c.selection],
                           'probability':c.probability,'minimum_odds':odds,
                           'stake_at_minimum_cop':stake_cop(c.probability,odds,bankroll,risk_budget),
                           'conditional':True,'method':'individual'})
    return output


def conditional_combinations(candidates,bankroll,risk_budget):
    """Two legs only. Frechet lower bound avoids assuming independence.

    The bound is conditional on the validity of both estimated marginals; it is
    not a confidence bound, a calibrated joint model, or proof of profitability.
    Never allocate these alongside overlapping single bets without portfolio controls.
    """
    output=[]
    for a,b in combinations(candidates,2):
        validate_probability(a.probability); validate_probability(b.probability)
        if a.event==b.event or not a.qualified or not b.qualified:
            continue
        p=max(0.,a.probability+b.probability-1)
        if p<=0:
            continue
        odds=minimum_odds(p)
        if odds is None:
            continue
        stake=stake_cop(p,odds,bankroll,risk_budget)
        if stake:
            output.append({'events':[a.event,b.event],
                           'selections':[a.selection,b.selection],'probability_lower_bound':p,
                           'minimum_total_odds':odds,'stake_at_minimum_cop':stake,
                           'conditional':True,'method':'frechet_bound',
                           'confidence':'bajo','enabled_for_recommendations':False,
                           'reason':'Requires independent joint backtest and portfolio validation.'})
    return output
