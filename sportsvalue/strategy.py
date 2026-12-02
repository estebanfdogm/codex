"""Shared live/historical sizing, loss reserves and validation fingerprint."""
import hashlib
import json
import math
from datetime import timedelta
from .ledger import aware

RULES=['edge_min','kelly_fraction','max_bet_fraction','max_daily_fraction','max_daily_bets',
       'odds_min','odds_max','min_bet_cop','max_bet_cop','stake_step_cop',
       'max_daily_loss_fraction','max_weekly_loss_fraction']


def fingerprint(config):
    keys=RULES+['backtest_start_year','backtest_min_bets','backtest_confidence']
    return hashlib.sha256(json.dumps({k:config[k] for k in keys},sort_keys=True).encode()).hexdigest()


def stake(bank, probability, odds, budget, config):
    """All balances and return values are integer cents, config stakes are COP."""
    if not config['odds_min']<=odds<=config['odds_max'] or probability*odds-1<=config['edge_min']:
        return 0
    minimum=round(config['min_bet_cop']*100); step=round(config['stake_step_cop']*100)
    cap=min(int(bank*config['max_bet_fraction']),round(config['max_bet_cop']*100),int(budget))
    if cap<minimum:return 0
    kelly=(probability*odds-1)/(odds-1)*config['kelly_fraction']
    desired=max(minimum,math.floor(bank*kelly/step)*step)
    return max(0,min(desired,cap//step*step)) if cap//step*step>=minimum else 0


def limits(bank,bets,at,config):
    at=aware(at); day=at.replace(hour=0,minute=0,second=0,microsecond=0)
    week=day-timedelta(days=day.weekday())
    daily=[b for b in bets if aware(b['placed_at']).date()==at.date()]
    budget=min(max(0,bank-sum(b['stake'] for b in bets if not b.get('result'))),
               max(0,int(bank*config['max_daily_fraction'])-sum(b['stake'] for b in daily)))
    for boundary,key in [(day,'max_daily_loss_fraction'),(week,'max_weekly_loss_fraction')]:
        realized=sum(b.get('pnl',0) for b in bets if b.get('settled_at') and boundary<=aware(b['settled_at'])<=at)
        baseline=max(0,bank-realized)
        reserved=sum(b['stake'] for b in bets if not b.get('result'))
        budget=min(budget,max(0,int(baseline*config[key])+min(0,realized)-reserved))
    return max(0,config['max_daily_bets']-len(daily)),budget


def qualified(state,league,config):
    evidence=state.get('historical_validation',{})
    return (evidence.get('strategy_fingerprint')==fingerprint(config)
            and evidence.get('model_version')=='Poisson-Elo-historical-v2'
            and evidence.get('leagues',{}).get(league,{}).get('eligible') is True)
