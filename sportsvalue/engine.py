"""Scheduled analysis, calibrated value selection and settlement."""
import csv
from datetime import datetime,timedelta
import hashlib
import io
import json
import math
from pathlib import Path
from zoneinfo import ZoneInfo
import yaml
from .data import Event
from .ledger import aware
from .live import team_name
from .market import consensus,blend
from .paper_study import forecast,LEAGUES
from .tracker import balance,metrics,queue,settle_bet,short_id,summary
from .transport import ProviderError
from .strategy import limits,stake,qualified

SPORTS = {'E0':'soccer_epl','SP1':'soccer_spain_la_liga','I1':'soccer_italy_serie_a','D1':'soccer_germany_bundesliga','F1':'soccer_france_ligue_one'}


def load_config(path='config.yaml', mode=None):
    config = yaml.safe_load(Path(path).read_text(encoding='utf-8'))
    if mode:
        config['mode'] = mode
    if config['mode'] not in {'real','paper'} or config['timezone'] != 'America/Bogota':
        raise ValueError('MODE o zona horaria inválidos')
    for name in ['edge_min','kelly_fraction','max_bet_fraction','max_daily_fraction','max_daily_loss_fraction','max_weekly_loss_fraction']:
        if not isinstance(config[name],(int,float)) or not math.isfinite(config[name]) or not 0<config[name]<=1:
            raise ValueError(f'Config inválida: {name}')
    for name in ['max_daily_bets','min_calibration_samples','min_disable_samples','min_clv_samples','api_daily_budget','api_reserve','http_attempts','closing_window_minutes','max_quote_age_minutes','cache_results_seconds','cache_fixtures_seconds','cache_history_seconds','cache_odds_seconds']:
        if not isinstance(config[name],int) or isinstance(config[name],bool) or config[name]<0:
            raise ValueError(f'Config inválida: {name}')
    if not 1<config['odds_min']<=config['odds_max'] or not set(config['leagues']) <= set(LEAGUES):
        raise ValueError('Rango de cuotas o ligas inválidos')
    for name in ['min_bet_cop','max_bet_cop','stake_step_cop','api_monthly_budget','api_max_leagues_per_execution','backtest_min_bets','backtest_bootstrap_samples']:
        if not isinstance(config[name],int) or isinstance(config[name],bool) or config[name]<=0:raise ValueError('Config inválida: '+name)
    if config['min_bet_cop']>config['max_bet_cop'] or config['min_bet_cop']%config['stake_step_cop'] or not set(config['backtest_leagues'])<=set(LEAGUES):raise ValueError('Mínimo o ligas inválidos')
    if not .8<=config['backtest_confidence']<1 or not all(0<=w<=1 for w in config['backtest_weights']):raise ValueError('Backtest inválido')
    return config


def parse_history(raw, code):
    events=[]
    for row in csv.DictReader(io.StringIO(raw.decode('utf-8-sig'))):
        try:
            try:day=datetime.strptime(row['Date'],'%d/%m/%Y').date()
            except ValueError:day=datetime.strptime(row['Date'],'%d/%m/%y').date()
            home,away=int(row['FTHG']),int(row['FTAG'])
            if home<0 or away<0:
                continue
            events.append(Event(day,'football',code,row['HomeTeam'],row['AwayTeam'],home,away,{},[]))
        except (KeyError,ValueError,TypeError):
            continue
    if not events:
        raise ValueError('Histórico sin resultados')
    return events


def load_histories(http, at, config, full=True):
    year=at.year if at.month>=7 else at.year-1
    histories={}; issues=[]
    for code in config['leagues']:
        events=[]
        for start in (range(config.get('backtest_start_year',2022),year+1) if full else [year]):
            season=f'{start%100:02d}{(start+1)%100:02d}'
            urls=[f'https://www.football-data.co.uk/mmz4281/{season}/{code}.csv',f'https://football-data.co.uk/mmz4281/{season}/{code}.csv']
            cache=Path(http.history_directory)/f'{code}-{season}.csv' if getattr(http,'history_directory',None) else None
            if cache and cache.exists() and start<year:
                events+=parse_history(cache.read_bytes(),code)
                continue
            for url in urls:
                try:
                    raw=http.request(url,'Football Data',ttl=config['cache_results_seconds'] if start==year else config['cache_history_seconds'],raw=True)
                    events+=parse_history(raw,code)
                    break
                except (ProviderError,ValueError):
                    continue
            else:
                issues.append(f'{LEAGUES[code]}: resultados no disponibles para {season}')
        if events:
            histories[code]=events
    return histories,issues


def generate_predictions(state,http,at,config):
    histories,issues=load_histories(http,at,config)
    rows=[]
    for url in ['https://www.football-data.co.uk/fixtures.csv','https://football-data.co.uk/fixtures.csv']:
        try:
            raw=http.request(url,'Football Data',ttl=config['cache_fixtures_seconds'],raw=True)
            reader=csv.DictReader(io.StringIO(raw.decode('utf-8-sig')))
            if not {'Div','Date','Time','HomeTeam','AwayTeam'}<=set(reader.fieldnames or []):
                raise ValueError('Agenda incompleta')
            rows=list(reader);break
        except (ProviderError,ValueError):
            continue
    if not rows:
        issues.append('Agenda no disponible')
        for code,history in histories.items():
            names={team_name(n):n for e in history for n in (e.home,e.away)}
            try:
                for event in http.odds(SPORTS[code],ttl=config['cache_odds_seconds']):
                    kickoff=aware(event['commence_time']).astimezone(ZoneInfo('Europe/London'))
                    home=names.get(team_name(event['home_team']));away=names.get(team_name(event['away_team']))
                    if home and away:
                        rows.append({'Div':code,'Date':kickoff.strftime('%d/%m/%Y'),'Time':kickoff.strftime('%H:%M'),'HomeTeam':home,'AwayTeam':away})
            except (ProviderError,KeyError,TypeError,ValueError):
                continue
    for pick in forecast(rows,histories,at):
        ident=short_id(pick)
        # Immutable prospective probabilities, never rewritten after outcomes.
        state['predictions'].setdefault(ident,{**pick,'short_id':ident,'history_start_year':config.get('backtest_start_year',2022)})
    return histories,issues


def calibrated(p, temperature):
    p=max(.001,min(.999,p))
    return 1/(1+math.exp(-math.log(p/(1-p))/temperature))


def recalibrate(state,at,config):
    rows=sorted([p for p in state['predictions'].values() if p.get('actual') is not None and aware(p['generated_at'])<aware(p['kickoff']) and aware(p['kickoff']).date()<at.date()],key=lambda p:p['kickoff'])
    count=len(rows); temperature=1.;validated=False; loss=None
    if count>=max(10,config['min_calibration_samples']):
        cut=int(count*.8); train,hold=rows[:cut],rows[cut:]
        def logloss(sample,temp):
            return -sum(math.log(max(1e-12,calibrated(p['probability'],temp) if p['actual']==p['outcome'] else 1-calibrated(p['probability'],temp))) for p in sample)/len(sample)
        temperature=min([.75,1.,1.25,1.5,2.,3.],key=lambda t:logloss(train,t))
        loss=logloss(hold,temperature)
        validated=loss<=logloss(hold,1.)
        if not validated:
            temperature=1.
    state['calibration']={'at':at.isoformat(),'samples':count,'temperature':temperature,'holdout_log_loss':loss,'validated':validated}
    for dimension in ['sport','league','market']:
        groups={b.get(dimension) for b in state['bets'].values() if b['mode']==config['mode']}
        for group in groups:
            bets=[b for b in state['bets'].values() if b['mode']==config['mode'] and b.get(dimension)==group]
            m=metrics(state,config['mode'],bets)
            if m['settled']>=config['min_disable_samples'] and m['clv_n']>=config['min_clv_samples'] and m['roi'] is not None and m['roi']<0 and m['clv'] is not None and m['clv']<0:
                state['disabled'].setdefault(f'{dimension}:{group}',{'at':at.isoformat(),'samples':m['settled'],'roi':m['roi'],'clv':m['clv']})


def auto_settle(state,http,at,config,histories=None):
    if histories is None:
        histories,_=load_histories(http,at,config,False) if any(not b.get('result') for b in state['bets'].values()) or any(p.get('actual') is None and aware(p['kickoff']).date()<at.date() for p in state['predictions'].values()) else ({},[])
    results={(code,e.day.isoformat(),team_name(e.home),team_name(e.away)):e for code,events in histories.items() for e in events if e.day<at.date()}
    api_scores={}
    for ident,pick in state['predictions'].items():
        if aware(pick['kickoff']).date()>=at.date():
            continue
        day=aware(pick['kickoff']).astimezone(ZoneInfo('Europe/London')).date().isoformat()
        result=results.get((pick['league'],day,team_name(pick['home']),team_name(pick['away'])))
        scores=None
        if result:
            scores=(result.home_score,result.away_score);source='Football Data'
        elif pick.get('api_event_id') and any(b['prediction_id']==ident and not b.get('result') for b in state['bets'].values()):
            sport=SPORTS[pick['league']]
            try:
                if sport not in api_scores:
                    api_scores[sport]=http.odds(sport,'scores',config['cache_results_seconds'])
                matches=[e for e in api_scores[sport] if e.get('id')==pick['api_event_id'] and e.get('completed') is True]
                if len(matches)==1:
                    e=matches[0]; values={s['name']:s['score'] for s in (e.get('scores') or [])}
                    if set(values)=={e['home_team'],e['away_team']} and team_name(e['home_team'])==team_name(pick['home']) and team_name(e['away_team'])==team_name(pick['away']) and all(str(v).isdigit() for v in values.values()):
                        scores=(int(values[e['home_team']]),int(values[e['away_team']]));source='Odds API'
            except (ProviderError,ValueError,KeyError,TypeError):
                pass
        if scores:
            actual=0 if scores[0]>scores[1] else 1 if scores[0]==scores[1] else 2
            pick.setdefault('actual',actual)
            pick['result']='acierto' if actual==pick['outcome'] else 'fallo'
            pick['checked_at']=at.isoformat()
            for key,b in state['bets'].items():
                if b['prediction_id']==ident and not b.get('result'):
                    result='gano' if actual==pick['outcome'] else 'perdio'
                    settle_bet(state,key,result,at,source)
                    queue(state,'settled:'+key,f'{ident}: {result} ({int(scores[0])}-{int(scores[1])})\n'+summary(state,b['mode']))
        else:
            for key,b in state['bets'].items():
                if b['prediction_id']==ident and not b.get('result'):
                    queue(state,'need-result:'+key,f'Resultado pendiente {ident}. Envía /resultado {ident} gano|perdio|nula')


def update_quotes(state,http,at,config,monitor=False):
    issues=[]
    candidates=[p for p in state['predictions'].values() if aware(p['kickoff'])>at and (aware(p['kickoff']).date()==at.date()) and (not monitor or aware(p['kickoff'])-at<=timedelta(minutes=config['closing_window_minutes']))]
    # Daily refresh also verifies the configured feeds when no match starts today.
    # Monitors keep the narrow pregame window to preserve the monthly quota.
    leagues={p['league'] for p in candidates} if monitor else set(config['leagues'])
    ordered=sorted(leagues)
    if ordered:
        offset=at.date().toordinal()%len(ordered)
        ordered=(ordered[offset:]+ordered[:offset])[:config['api_max_leagues_per_execution']]
    for code in ordered:
        try:
            events=http.odds(SPORTS[code],ttl=config['cache_odds_seconds'])
        except ProviderError as error:
            state.setdefault('provider_health',{})[code]={'at':at.isoformat(),'status':str(error)}
            issues.append(str(error));continue
        state.setdefault('provider_health',{})[code]={'at':at.isoformat(),'status':'ok','events':len(events)}
        for p in [p for p in candidates if p['league']==code]:
            matches=[e for e in events if team_name(e.get('home_team',''))==team_name(p['home']) and team_name(e.get('away_team',''))==team_name(p['away']) and abs((aware(e['commence_time'])-aware(p['kickoff'])).total_seconds())<7200]
            if len(matches)!=1:
                continue
            e=matches[0]; p['api_event_id']=e['id']; outcomes=[e['home_team'],'Draw',e['away_team']]; markets={}; latest={}
            for b in e.get('bookmakers',[]):
                for market in b.get('markets',[]):
                    if market.get('key')!='h2h':continue
                    try:
                        stamp=aware(market.get('last_update',b.get('last_update')))
                        prices={o['name']:float(o['price']) for o in market['outcomes']}
                        if set(prices)!=set(outcomes) or not at-timedelta(minutes=config['max_quote_age_minutes'])<=stamp<=at or any(not math.isfinite(v) or v<=1 for v in prices.values()):continue
                        markets[b['key']]=[prices[o] for o in outcomes];latest[b['key']]=stamp.isoformat()
                    except (KeyError,TypeError,ValueError):continue
            if len(markets)>=2 and config['closing_bookmaker'] in markets:
                p['live_market']=consensus(markets,{config['closing_bookmaker']:3.})
                p['live_at']=at.isoformat()
            book=config['closing_bookmaker']
            if book in markets:
                price=markets[book][p['outcome']]
                from .market import no_vig
                p['reference_live']={'odds':price,'at':latest[book],'book':book,'probabilities':no_vig(markets[book])}
                if monitor:
                    for b in state['bets'].values():
                        if b['prediction_id']==p['short_id'] and b['placed_at']<latest[book] and not b.get('result'):
                            b['closing']={'odds':price,'at':latest[book],'book':book,'observed_at':at.isoformat()}
                    if p.get('recommended_min') and p.get('recommended_mode')==config['mode'] and price<p['recommended_min']:
                        queue(state,'lost-value:'+p['short_id']+':'+config['mode'],f'{p["short_id"]}: cuota {price:.2f} inferior al mínimo {p["recommended_min"]:.2f} ({book})')
    return issues


def select_value(state,at,config,registry=None):
    mode=config['mode']; bank=balance(state,mode)
    if bank is None or bank<=0:return []
    slots,budget=limits(bank,[b for b in state['bets'].values() if b['mode']==mode],at,config)
    calibration=state.get('calibration',{})
    prospective=calibration.get('samples',0)>=config['min_calibration_samples'] and calibration.get('validated',False)
    picks=[]
    for ident,p in state['predictions'].items():
        if not at<aware(p['kickoff']) or aware(p['kickoff']).date()!=at.date() or mode in p.get('omitted_modes',[]) or mode+':'+ident in state['bets']:continue
        if any(k in state['disabled'] for k in ['sport:football',f'league:{p["league"]}','market:1X2']):continue
        historical=qualified(state,p['league'],config)
        if not historical and not prospective:continue
        if not historical and config['require_historical_validation'] and (registry or {}).get(f'{p["league"]}-prueba',{}).get('eligible') is not True:continue
        if not p.get('live_market') or not p.get('live_at') or at-aware(p['live_at'])>timedelta(minutes=config['max_quote_age_minutes']):continue
        prob=calibrated(p['probability'],calibration.get('temperature',1.))
        # Blend only the selected outcome, preserving binary probability semantics.
        prob=.5*prob+.5*p['live_market'][p['outcome']]
        if historical:
            if p.get('history_start_year')!=config.get('backtest_start_year',2022):continue
            reference=p.get('reference_live',{})
            if not reference.get('probabilities') or at-aware(reference['at'])>timedelta(minutes=config['max_quote_age_minutes']):continue
            weight=state['historical_validation']['leagues'][p['league']]['own_weight']
            prob=weight*p['probability']+(1-weight)*reference['probabilities'][p['outcome']]
        minimum=max(config['odds_min'],(math.floor((1+config['edge_min'])/prob*100)+1)/100)
        if minimum>config['odds_max']:continue
        quote=reference['odds'] if historical else minimum
        amount=stake(bank,prob,quote,budget,config)
        if amount<=0:continue
        picks.append({'id':ident,'pick':p,'probability':prob,'minimum':minimum,'stake':amount,'edge':prob*minimum-1,'confidence':'media','selection_edge':prob*quote-1})
    selected=[]
    for row in sorted(picks,key=lambda r:(-r['selection_edge'],r['pick']['league'],r['pick']['home'],r['pick']['away'])):
        if len(selected)>=slots or budget<config['min_bet_cop']*100:break
        step=config['stake_step_cop']*100
        row['stake']=min(row['stake'],budget//step*step)
        budget-=row['stake'];selected.append(row)
    return selected


def render_value(rows):
    if not rows:
        return 'Hoy no hay apuestas con valor'
    lines=[]
    for row in rows:
        p=row['pick'];selection=(p['home'],'Empate',p['away'])[p['outcome']]
        lines.append(f'{row["id"]} · {p["home"]} vs. {p["away"]}\n'
                     f'{aware(p["kickoff"]):%d/%m %H:%M} Colombia · 1X2 (90 minutos)\n'
                     f'Selección: {selection}\nMínima Betplay: {row["minimum"]:.2f} · Stake: {row["stake"]/100:,.0f} COP\n'
                     f'Probabilidad: {row["probability"]:.1%} · Edge al mínimo: {row["edge"]:.1%} · Confianza: {row["confidence"]}')
    return '\n\n'.join(lines)


def weekly(state,at,config):
    if at.weekday()!=0 or at.hour<8:return
    mode=config['mode'];boundary=at.replace(hour=0,minute=0,second=0,microsecond=0)
    bets=[b for b in state['bets'].values() if b['mode']==mode and b.get('settled_at') and boundary-timedelta(days=7)<=aware(b['settled_at'])<boundary]
    lines=['Resumen semanal\n'+summary(state,mode,bets)]
    for dimension in ['sport','league','market']:
        for value in sorted({b[dimension] for b in bets}):
            m=metrics(state,mode,[b for b in bets if b[dimension]==value]);clv='N/D' if m['clv'] is None else f'{m["clv"]:.1%}'
            roi='N/D' if m['roi'] is None else f'{m["roi"]:.1%}'
            lines.append(f'{value}: {m["settled"]} · P/L {m["pnl_cop"]:,.0f} COP · ROI {roi} · CLV {clv}')
    queue(state,f'weekly:{mode}:{at.isocalendar().year}-{at.isocalendar().week}','\n'.join(lines))
