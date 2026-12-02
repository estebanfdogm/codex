"""Opening-only walk-forward predictions, locked temporal holdout and week bootstrap."""
import csv
from collections import defaultdict
from datetime import date,datetime,timedelta
from itertools import groupby
import hashlib
import io
import json
import math
from pathlib import Path
import random
from .backtest import metrics
from .ledger import BOGOTA
from .market import no_vig
from .models import Football
from .strategy import fingerprint,limits,stake

NAMES={'E0':'Premier League','SP1':'LaLiga','I1':'Serie A','D1':'Bundesliga','F1':'Ligue 1'}
MODEL='Poisson-Elo-historical-v2'


def prices(row,prefix):
    try:
        values=[float(row[prefix+s]) for s in 'HDA']
        return values if all(math.isfinite(v) and v>1 for v in values) else None
    except (KeyError,TypeError,ValueError):return None


def parse(raw,league,season):
    reader=csv.DictReader(io.StringIO(raw.decode('utf-8-sig')))
    if not {'Date','HomeTeam','AwayTeam','FTHG','FTAG','B365H','PSH','PSCH'}<=set(reader.fieldnames or []):
        raise ValueError('Esquema histórico incompleto: '+league+' '+season)
    rows=[];seen=set()
    for source in reader:
        try:
            try:day=datetime.strptime(source['Date'],'%d/%m/%Y').date()
            except ValueError:day=datetime.strptime(source['Date'],'%d/%m/%y').date()
            hg,ag=int(source['FTHG']),int(source['FTAG'])
            if hg<0 or ag<0 or day>=date(2025,7,23):continue
            ident=(day,source['HomeTeam'],source['AwayTeam'])
            if ident in seen:raise ValueError('Partido duplicado')
            seen.add(ident)
            rows.append({'day':day,'league':league,'season':season,'home':source['HomeTeam'],
                         'away':source['AwayTeam'],'hg':hg,'ag':ag,'opening':prices(source,'PS'),
                         'offer':prices(source,'B365'),'closing':prices(source,'PSC')})
        except (KeyError,TypeError):continue
        except ValueError as error:
            if str(error)=='Partido duplicado':raise
            continue
    return rows


def archives(http,directory,config):
    directory=Path(directory);directory.mkdir(parents=True,exist_ok=True)
    all_rows=[];manifest=[]
    for league in config['backtest_leagues']:
        for start in range(config['backtest_start_year'],config['backtest_end_year']+1):
            season=f'{start%100:02d}{(start+1)%100:02d}'
            path=directory/f'{league}-{season}.csv'
            url=f'https://www.football-data.co.uk/mmz4281/{season}/{league}.csv'
            downloaded=not path.exists()
            raw=http.request(url,'Football Data',raw=True) if downloaded else path.read_bytes()
            rows=parse(raw,league,season)
            if len(rows)<250:raise ValueError('Temporada incompleta: '+league+' '+season)
            if downloaded:path.write_bytes(raw)
            item={'league':league,'season':season,'rows':len(rows),'sha256':hashlib.sha256(raw).hexdigest(),'url':url,
                  'paired_odds':sum(all(r[k] for k in ['opening','offer','closing']) for r in rows)}
            manifest.append(item);all_rows+=rows
    (directory/'manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    return all_rows,manifest


def predictions(rows,min_training=200,min_team=5):
    """All games on a date are predicted before ANY result on that date is learned."""
    output=[]
    for league in sorted({r['league'] for r in rows}):
        model=Football();counts=defaultdict(int);latest=None
        for day,group in groupby(sorted([r for r in rows if r['league']==league],key=lambda r:r['day']),key=lambda r:r['day']):
            batch=list(group)
            for r in sorted(batch,key=lambda r:(r['home'],r['away'])):
                if model.count>=min_training and latest is not None and (day-latest).days<=14 and min(counts[r['home']],counts[r['away']])>=min_team and r['opening'] and r['offer']:
                    own=model.predict(r['home'],r['away'])
                    output.append({**r,'own':own,'market':no_vig(r['opening']),
                                   'y':0 if r['hg']>r['ag'] else 1 if r['hg']==r['ag'] else 2,
                                   'trained_before_day':model.count})
            for r in batch:
                model.update(r['home'],r['away'],r['hg'],r['ag'])
                counts[r['home']]+=1;counts[r['away']]+=1
            latest=day
    return sorted(output,key=lambda r:(r['day'],r['league'],r['home'],r['away']))


def probabilities(row,weight):
    return [weight*a+(1-weight)*b for a,b in zip(row['own'],row['market'])]


def simulate(rows,weights,config):
    bank=round(config['initial_bankroll_cop']*100); peak=bank;maxdd=0.;bets=[];scores=defaultdict(list)
    for day,group in groupby(rows,key=lambda r:r['day']):
        at=datetime.combine(day,datetime.min.time(),BOGOTA);batch=list(group);choices=[]
        for r in batch:
            p=probabilities(r,weights[r['league']]);scores[r['league']].append((p,r['y']))
            # Same policy as live: the outcome with the largest own-model probability.
            outcome=max(range(3),key=lambda i:r['own'][i]);odds=r['offer'][outcome]
            if config['odds_min']<=odds<=config['odds_max'] and p[outcome]*odds-1>config['edge_min']:
                choices.append((r,p,outcome,odds))
        # With identical fields, prospective IDs provide the same stable daily ordering.
        choices.sort(key=lambda v:(-v[1][v[2]]*v[3]+1,v[0]['league'],v[0]['home'],v[0]['away']))
        selected=[]
        for r,p,outcome,odds in choices:
            slots,budget=limits(bank,bets,at,config)
            if not slots:break
            amount=stake(bank,p[outcome],odds,budget,config)
            if not amount:continue
            b={'league':r['league'],'market':'1X2','day':str(day),'placed_at':at.isoformat(),
               'stake':amount,'odds':odds,'pnl':0,'result':None,
               'clv':odds*no_vig(r['closing'])[outcome]-1 if r['closing'] else None,
               'raw_clv':odds/r['closing'][outcome]-1 if r['closing'] else None,
               'won':outcome==r['y'],'home':r['home'],'away':r['away']}
            bets.append(b);selected.append(b)
        # No reinvestment of today's winnings in today's slate, no opening/closing leakage.
        for b in selected:
            b['pnl']=round(b['stake']*(b['odds']-1)) if b['won'] else -b['stake']
            b['result']='gano' if b['won'] else 'perdio';b['settled_at']=(at+timedelta(hours=23,minutes=59)).isoformat()
            bank+=b['pnl'];peak=max(peak,bank);maxdd=max(maxdd,(peak-bank)/peak)
    return {'bets':bets,'scores':dict(scores),'final_bank_cop':bank/100,'max_drawdown':maxdd}


def quantile(values,q):
    a=sorted(values);pos=(len(a)-1)*q;lo=int(pos);hi=min(lo+1,len(a)-1)
    return a[lo]+(a[hi]-a[lo])*(pos-lo)


def intervals(bets,samples,confidence,seed):
    """Resample whole calendar weeks, keeping cross-match correlation within a week."""
    blocks=defaultdict(lambda:[0,0,0.,0])
    for b in bets:
        d=date.fromisoformat(b['day']);week=d-timedelta(days=d.weekday());v=blocks[week]
        v[0]+=b['pnl'];v[1]+=b['stake']
        if b['clv'] is not None:v[2]+=b['clv'];v[3]+=1
    if len(blocks)<2:return {'roi':[None,None],'clv':[None,None],'weeks':len(blocks)}
    values=list(blocks.values());rng=random.Random(seed);rois=[];clvs=[]
    for _ in range(samples):
        draw=rng.choices(values,k=len(values));turn=sum(v[1] for v in draw)
        rois.append(sum(v[0] for v in draw)/turn)
        n=sum(v[3] for v in draw)
        if n:clvs.append(sum(v[2] for v in draw)/n)
    alpha=(1-confidence)/2
    return {'roi':[quantile(rois,alpha),quantile(rois,1-alpha)],
            'clv':[quantile(clvs,alpha),quantile(clvs,1-alpha)] if clvs else [None,None],'weeks':len(blocks)}


def summarize(sim,league,config,confidence):
    bets=[b for b in sim['bets'] if b['league']==league];turn=sum(b['stake'] for b in bets);profit=sum(b['pnl'] for b in bets)
    clvs=[b['clv'] for b in bets if b['clv'] is not None]
    equity=peak=round(config['initial_bankroll_cop']*100);dd=0
    for b in bets:equity+=b['pnl'];peak=max(peak,equity);dd=max(dd,(peak-equity)/peak)
    ci=intervals(bets,config['backtest_bootstrap_samples'],confidence,config['backtest_seed'])
    roi=profit/turn if turn else None
    return {'market':'1X2','bets':len(bets),'turnover_cop':turn/100,'profit_cop':profit/100,
            'roi':roi,'yield':roi,'max_drawdown':dd,'clv':sum(clvs)/len(clvs) if clvs else None,
            'clv_n':len(clvs),'ci':ci,'metrics':metrics(sim['scores'].get(league,[]))}


def eligibility(result,config):
    reasons=[]
    if result['bets']<config['backtest_min_bets']:reasons.append(f"muestra {result['bets']} < {config['backtest_min_bets']}")
    if result['clv_n']<config['backtest_min_bets']:reasons.append('cierres insuficientes')
    if result['ci']['weeks']<30:reasons.append('menos de 30 semanas con apuestas')
    for field in ['roi','clv']:
        if result[field] is None or result[field]<=0:reasons.append(field.upper()+' no positivo')
        if result['ci'][field][0] is None or result['ci'][field][0]<=0:reasons.append('IC '+field.upper()+' incluye cero o negativos')
    return not reasons,reasons


def run(rows,manifest,config):
    prepared=predictions(rows)
    start=date.fromisoformat(config['backtest_development_start']);cut=date.fromisoformat(config['backtest_holdout_start'])
    dev=[r for r in prepared if start<=r['day']<cut];hold=[r for r in prepared if r['day']>=cut]
    confidence=1-(1-config['backtest_confidence'])/(2*len(config['backtest_leagues']))
    trials=[]
    for weight in config['backtest_weights']:
        sim=simulate(dev,{k:weight for k in config['backtest_leagues']},config)
        per={k:summarize(sim,k,config,confidence) for k in config['backtest_leagues']}
        trials.append({'weight':weight,'leagues':per})
    weights={};selection={}
    for league in config['backtest_leagues']:
        passing=[t for t in trials if eligibility(t['leagues'][league],config)[0]]
        # Fallback improves predictive log-loss only on development, never on final results.
        chosen=max(passing,key=lambda t:t['leagues'][league]['ci']['clv'][0]) if passing else min(trials,key=lambda t:t['leagues'][league]['metrics']['log_loss'] if t['leagues'][league]['metrics']['log_loss'] is not None else math.inf)
        weights[league]=chosen['weight'];selection[league]='development_CLV' if passing else 'development_log_loss'
    final=simulate(hold,weights,config);per={k:summarize(final,k,config,confidence) for k in config['backtest_leagues']}
    for league,result in per.items():
        result['eligible'],result['reasons']=eligibility(result,config)
        result['own_weight']=weights[league];result['selection_basis']=selection[league]
    return {'schema':1,'model_version':MODEL,'strategy_fingerprint':fingerprint(config),
            'development':[str(start),str(cut)],'holdout':[str(cut),str(max(r['day'] for r in rows))],
            'confidence_family':config['backtest_confidence'],'confidence_per_league':confidence,
            'manifest':manifest,'development_trials':trials,'leagues':per,
            'portfolio':{'final_bank_cop':final['final_bank_cop'],'max_drawdown':final['max_drawdown'],'bets':len(final['bets'])},
            'enabled':[k for k,v in per.items() if v['eligible']]},final['bets']


def pct(value):return 'N/D' if value is None else f'{value:.2%}'


def render(result,config):
    lines=['# Backtest histórico — 1X2','',
           f"Desarrollo: {result['development'][0]} a {result['development'][1]} (exclusivo). Prueba final: {result['holdout'][0]} a {result['holdout'][1]}.",
           'Modelo Poisson-Elo con actualización diaria: todas las predicciones del día se calculan antes de incorporar sus resultados. Cuotas PS previas al cierre para probabilidades no-vig, B365 previas al cierre para el precio simulado; PSC solo para medir CLV.',
           'Las cuotas previas al cierre del archivo no son necesariamente la primera cuota de apertura y no tienen hora de observación. No son precios ejecutados en Betplay. Se excluyen datos desde el 23/07/2025 por la incidencia de Pinnacle documentada por la fuente.',
           f"Bootstrap por bloques de semana: {config['backtest_bootstrap_samples']} réplicas; cada IC {result['confidence_per_league']:.1%}, Bonferroni para cobertura familiar {result['confidence_family']:.0%} en ROI y CLV de las cinco ligas. Intervalos condicionales a las apuestas simuladas; no se reentrena el modelo en cada réplica.",'',
           '| Liga | Mercado | Apuestas | ROI / yield | IC ROI | DD máx. atribuido | CLV justo | IC CLV | Log-loss | Brier | ECE | Habilitada |',
           '|---|---|---:|---:|---|---:|---:|---|---:|---:|---:|---|']
    for code,r in result['leagues'].items():
        def ci(field):return ' / '.join(pct(v) for v in r['ci'][field])
        m=r['metrics'];fmt=lambda v:'N/D' if v is None else f'{v:.4f}'
        lines.append(f"| {NAMES[code]} | 1X2 | {r['bets']} | {pct(r['roi'])} | {ci('roi')} | {pct(r['max_drawdown'])} | {pct(r['clv'])} | {ci('clv')} | {fmt(m['log_loss'])} | {fmt(m['brier'])} | {pct(m['ece'])} | {'Sí' if r['eligible'] else 'No'} |")
    lines+=['','CLV justo = cuota tomada × probabilidad no-vig del cierre Pinnacle − 1. ROI y yield = beneficio / volumen apostado. DD atribuido: curva de contribución de esa liga al portfolio con saldo inicial de 50.000 COP. Métricas probabilísticas sobre todos los partidos predecibles, no solo los apostados.',
            f"Portfolio: {result['portfolio']['bets']} apuestas; saldo final {result['portfolio']['final_bank_cop']:,.2f} COP; DD {pct(result['portfolio']['max_drawdown'])}.",'',
            '## Habilitación','',('Habilitadas: '+', '.join(result['enabled'])) if result['enabled'] else 'Ninguna liga/mercado supera el filtro histórico.']
    for code,r in result['leagues'].items():lines.append(f"- {NAMES[code]}: peso propio {r['own_weight']:.0%}, Pinnacle {1-r['own_weight']:.0%}; "+('; '.join(r['reasons']) or 'ROI y CLV con límite inferior positivo y muestra suficiente.'))
    lines+=['','## Ajustes sin reutilizar la prueba final','',
            'Se prueban los pesos propios '+', '.join(str(w) for w in config['backtest_weights'])+' en desarrollo. Si no pasan ROI/CLV, se elige menor log-loss de desarrollo. Ese peso se congela y se prueba una sola vez en el holdout. No se sigue buscando hasta obtener un resultado positivo en ese mismo holdout.','',
            '| Liga | Peso propio | Apuestas desarrollo | ROI desarrollo | CLV desarrollo | Log-loss desarrollo |','|---|---:|---:|---:|---:|---:|']
    for trial in result['development_trials']:
        for code,r in trial['leagues'].items():lines.append(f"| {NAMES[code]} | {trial['weight']:.0%} | {r['bets']} | {pct(r['roi'])} | {pct(r['clv'])} | {r['metrics']['log_loss']} |")
    lines+=['','## Calibración en prueba final','','| Liga | Bin | N | Probabilidad media | Frecuencia observada |','|---|---:|---:|---:|---:|']
    for code,r in result['leagues'].items():
        for b in r['metrics']['calibration']:lines.append(f"| {NAMES[code]} | {b['bin']} | {b['n']} | {pct(b['predicted'])} | {pct(b['observed'])} |")
    lines+=['','## Reglas y procedencia','',json.dumps({k:config[k] for k in __import__('sportsvalue.strategy',fromlist=['RULES']).RULES},ensure_ascii=False),
            '',f"Mínimo configurable {config['backtest_min_bets']} apuestas y cierres, al menos 30 semanas; límites inferiores de ambos IC > 0. El mínimo de apuesta configurado es un parámetro del usuario, no una comprobación de las condiciones actuales de Betplay.",
            'Stakes en centavos internos; Kelly fraccional elevado al mínimo solo si caben todos los topes. Las pérdidas diarias/semanales y la exposición pendiente reservan presupuesto. Un único bankroll de 50.000 COP para todas las ligas, sin recapitalizar.',
            'Los archivos y sus SHA-256 se conservan en research/football-data/manifest.json en la rama data. Backtest.json conserva métricas, calibración, configuración y decisiones. No se mezclan apuestas simuladas con el diario real.',
            '', '[Descripción de columnas y calidad de cuotas](https://www.football-data.co.uk/data.php) · [Notas del CSV](https://www.football-data.co.uk/notes.txt)']
    return '\n'.join(lines)+'\n'
