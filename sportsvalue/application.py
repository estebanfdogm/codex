"""Application transaction: updates -> settlement -> value -> durable outbox."""
import json
import os
from pathlib import Path
from .engine import generate_predictions,auto_settle,recalibrate,update_quotes,select_value,render_value,weekly
from .ledger import aware
from .tracker import process_updates,queue,short_id,command
from .strategy import qualified


def import_legacy(state,fetch,repo):
    if state.get('legacy_imported'):return
    from .paper_study import restore_study
    study=restore_study(fetch,repo)
    for p in study:
        ident=short_id(p)
        state['predictions'].setdefault(ident,{**p,'short_id':ident})
    state['legacy_imported']=True
    state['legacy_note']='Original Cloud ledger and artifacts preserved externally; real account initialized only by /bankroll.'


def cycle(state,telegram,http,at,config,action='daily',registry=None):
    at=aware(at); mode=config['mode']
    from .historical import NAMES
    config=dict(config,leagues=list(dict.fromkeys(config['leagues']+[k for k in NAMES if qualified(state,k,config)])))
    # Fetch updates before doing any other provider work; never log message contents.
    for _ in range(10):
        updates=telegram.updates(state['offset'])
        if mode=='real' and not state['accounts']['real'] and config.get('initial_bankroll_cop') is not None:
            reply=command(state,'/bankroll '+str(config['initial_bankroll_cop']),mode,at)
            state['audit'].append({'at':at.isoformat(),'command':'/bankroll','mode':mode,'source':'user_authorized_initial_config'})
            queue(state,'initial-bankroll:real',reply)
        process_updates(state,updates,telegram.chat,mode,at)
        if len(updates)<100:break
    histories=None;issues=[]
    if action=='daily':
        histories,issues=generate_predictions(state,http,at,config)
    if action in {'daily','commands'}:
        auto_settle(state,http,at,config,histories)
        recalibrate(state,at,config)
        weekly(state,at,config)
    if action in {'daily','monitor'}:
        issues+=update_quotes(state,http,at,config,monitor=action=='monitor')
    state['sources']={'at':at.isoformat(),'issues':issues}
    report=None
    if action=='daily':
        rows=select_value(state,at,config,registry)
        report=render_value(rows)
        if state.get('historical_validation') and not any(qualified(state,k,config) for k in NAMES):
            report+='\nNinguna liga/mercado supera el filtro histórico.'
        remaining=state.get('quota',{}).get('remaining')
        if remaining is not None:report+=f'\nCuotas: {remaining} requests restantes.'
        if report!='Hoy no hay apuestas con valor' and issues:
            report+='\n\nFuentes: '+'; '.join(sorted(set(issues)))
        report_key=f'daily:{mode}:{at.date()}'
        if report_key not in state['outbox']:
            for row in rows:
                row['pick']['recommended_min']=row['minimum']
                row['pick']['recommended_at']=at.isoformat()
                row['pick']['recommended_mode']=mode
            queue(state,report_key,report)
    return {'mode':mode,'action':action,'report':report,'predictions':len(state['predictions']),'bets':len(state['bets']),'offset':state['offset'],'source_issues':issues}
