"""Daily allocation with explicit qualification; conditional thresholds aren't wagers."""
import csv
import math
from .value import conditional_singles, stake_cop


def load_betplay_csv(path):
    output={}
    with open(path,newline='',encoding='utf-8-sig') as f:
        reader=csv.DictReader(f)
        if not {'partido','mercado','cuota'}<=set(reader.fieldnames or []):
            raise ValueError('CSV requires partido,mercado,cuota (include selection in mercado)')
        for row in reader:
            key=(row['partido'].strip(),row['mercado'].strip())
            odds=float(row['cuota'])
            if not all(key) or key in output or not math.isfinite(odds) or odds<=1:
                raise ValueError('Empty/duplicate market or invalid decimal odds')
            output[key]=odds
    return output


def plan(candidates,ledger,at=None,quotes=None):
    status=ledger.status(at)
    if not status['slots'] or not status['risk_budget_cop']:
        return {'message':'Hoy no apostar','tickets':[],'conditional':[],'status':status}
    # Rank deterministically by probability; no assumed live quote or live execution.
    options=conditional_singles(sorted(candidates,key=lambda c:(-c.probability,c.event,c.selection)),status['balance_cop'],status['risk_budget_cop'])
    tickets=[]; conditional=[]; used=set(); budget=status['risk_budget_cop']
    with ledger.connect() as c:
        import json
        from .ledger import aware, now
        day=aware(at or now()).date()
        for r in c.execute("SELECT * FROM bets WHERE mode='paper'"):
            if not r['settled'] or aware(r['placed']).date()==day:
                used.update(json.loads(r['events']))
    for o in options:
        if len(tickets)+len(conditional)>=status['slots']:break
        event=o['events'][0]; market=o['selections'][0]
        if event in used:continue
        odds=(quotes or {}).get((event,market))
        if odds is None:
            stake=stake_cop(o['probability'],o['minimum_odds'],status['balance_cop'],budget)
            if stake:
                o['stake_at_minimum_cop']=stake
                conditional.append(o); used.add(event); budget-=stake
            continue
        stake=stake_cop(o['probability'],odds,status['balance_cop'],budget)
        if stake:
            tickets.append({**o,'odds':odds,'stake_cop':stake,'conditional':False})
            used.add(event); budget-=stake
    return {'message':'Candidatos paper; comprobar cuota y datos' if tickets or conditional else 'Hoy no apostar',
            'tickets':tickets,'conditional':conditional,'status':status,
            'maximum_planned_exposure_cop':status['risk_budget_cop']-budget}
