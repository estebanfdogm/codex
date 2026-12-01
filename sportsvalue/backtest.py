"""Expanding-window evaluation: predict every game in a day before updating any."""
from collections import defaultdict
from itertools import groupby
import math
from .models import Football, Elo
from .market import consensus, blend


def metrics(predictions):
    if not predictions:
        return {'n':0,'log_loss':None,'brier':None,'ece':None,'calibration':[]}
    loss = brier = 0.0
    bins = defaultdict(list)
    for p,y in predictions:
        loss -= math.log(max(1e-15,p[y]))
        brier += sum((v-int(i==y))**2 for i,v in enumerate(p))
        for i,v in enumerate(p):
            bins[min(9,int(v*10))].append((v,int(i==y)))
    calibration = [{'bin':i,'n':len(v),'predicted':sum(x for x,y in v)/len(v),
                    'observed':sum(y for x,y in v)/len(v)} for i,v in sorted(bins.items())]
    ece = sum(x['n']*abs(x['predicted']-x['observed']) for x in calibration)/sum(x['n'] for x in calibration)
    return {'n':len(predictions),'log_loss':loss/len(predictions),'brier':brier/len(predictions),
            'ece':ece,'calibration':calibration}


def evaluate(events, test_start, test_end, min_training=200, min_team_games=5):
    if test_start >= test_end:
        raise ValueError('Empty evaluation interval')
    identities = {(e.sport,e.league) for e in events}
    if len(identities) != 1:
        raise ValueError('Evaluate one sport/league at a time')
    football = events[0].sport == 'football'
    model = Football() if football else Elo(home_advantage=0 if events[0].sport in {'tennis','mma'} else 60)
    predictions = {key:[] for key in ('own','market','blend')}
    profits, trace = [], []
    trained = excluded = 0
    team_games = defaultdict(int)
    for day, group in groupby(sorted(events,key=lambda e:e.day),key=lambda e:e.day):
        batch = list(group)
        if day >= test_end:
            break
        for e in batch:
            if day < test_start:
                continue
            if trained < min_training or min(team_games[e.home],team_games[e.away]) < min_team_games or len(e.markets)<2 or 'pinnacle' not in e.markets or not e.offer:
                excluded += 1
                continue
            if not football and e.home_score == e.away_score:
                excluded += 1
                continue
            own = model.predict(e.home,e.away) if football else model.predict(e.home,e.away,e.context)
            market = consensus(e.markets)
            if len(own) != len(market) or len(e.offer) != len(own):
                raise ValueError('Outcome order/market dimensions mismatch')
            p, confidence = blend(own,market)
            y = (0 if e.home_score>e.away_score else 1 if e.home_score==e.away_score else 2) if football else int(e.home_score<e.away_score)
            for key,probs in [('own',own),('market',market),('blend',p)]:
                predictions[key].append((probs,y))
            choices = [(p[i]*o-1,i,o) for i,o in enumerate(e.offer) if 1.5<=o<=3.5 and p[i]*o-1>.05]
            selected = max(choices) if choices else None
            if selected:
                _, i, odds = selected
                profits.append(odds-1 if i==y else -1)
            trace.append({'date':str(day),'home':e.home,'away':e.away,'own':own,'market':market,
                          'blend':p,'outcome':y,'confidence':confidence,'trained_before_day':trained,
                          'reference_bet':selected,'timestamp_verified':e.timestamp_verified})
        # Archive has dates only: conservatively use results on subsequent days.
        for e in batch:
            if football:
                model.update(e.home,e.away,e.home_score,e.away_score)
            else:
                model.update(e.home,e.away,e.home_score,e.away_score,e.context)
            trained += 1
            team_games[e.home] += 1
            team_games[e.away] += 1
    return {'metrics':{key:metrics(v) for key,v in predictions.items()},
            'reference_flat_stake_roi':sum(profits)/len(profits) if profits else None,
            'reference_bets':len(profits),'reference_profit_units':sum(profits),
            'excluded':excluded,'eligible':False,
            'eligibility_reason':'Research only: requires timestamped executable Betplay odds, verified context/liquidity and independent confirmation.',
            'trace':trace}
