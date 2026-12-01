"""Daily football research forecasts. Missing quality evidence always blocks picks."""
from datetime import timedelta
import json
import os
from pathlib import Path
import unicodedata
from .data import football_archive,fetch_odds
from .ledger import aware
from .market import consensus,blend
from .models import Football
from .value import Candidate

LEAGUES={'soccer_epl':('E0','Premier League'),'soccer_spain_la_liga':('SP1','LaLiga')}
ALIASES={'manchesterunited':'manunited','manchestercity':'mancity','newcastleunited':'newcastle',
         'wolverhamptonwanderers':'wolves','nottinghamforest':"nott'mforest",'tottenhamhotspur':'tottenham',
         'westhamunited':'westham','brightonandhovealbion':'brighton',
         'atleticomadrid':'athmadrid','athleticbilbao':'athbilbao','realbetis':'betis',
         'realsociedad':'sociedad','celtavigo':'celta'}


def team_name(name):
    s=''.join(c for c in unicodedata.normalize('NFKD',name).lower() if c.isalnum())
    mapped=ALIASES.get(s,s)
    return ''.join(c for c in mapped if c.isalnum())


def build(at,directory,validation_file):
    """No source supplies verified injuries/liquidity yet, so those gates stay false."""
    at=aware(at); directory=Path(directory)
    diagnostics=[]; candidates=[]; metadata={}
    if not os.environ.get('ODDS_API_KEY'):
        return [],{},['ODDS_API_KEY ausente: sin cuotas actuales; no se generaron candidatos.']
    registry={}
    try:registry=json.loads(Path(validation_file).read_text())
    except (OSError,ValueError):diagnostics.append('Validación histórica ausente o ilegible: deportes bloqueados.')
    for sport,(code,label) in LEAGUES.items():
        try:
            path=directory/f'live-{sport}.json'
            fetch_odds(sport,path)
            payload=json.loads(path.read_text()); events=payload['events']
            start_year=at.year if at.month>=7 else at.year-1
            history=[]
            for year in range(2022,start_year+1):
                season=f'{year%100:02d}{(year+1)%100:02d}'
                history+=football_archive(code,season,directory,refresh=year==start_year)
            model=Football(); counts={}; names={}; latest=None
            for e in sorted(history,key=lambda e:e.day):
                if e.day>=at.date():continue
                model.update(e.home,e.away,e.home_score,e.away_score)
                latest=e.day
                for name in (e.home,e.away):
                    counts[name]=counts.get(name,0)+1; names[team_name(name)]=name
            eligible=registry.get(f'{code}-prueba',{}).get('eligible') is True
            produced=0
            for event in events:
                kickoff=aware(event['commence_time'])
                if kickoff<=at or kickoff.date()!=at.date():continue
                home=names.get(team_name(event['home_team'])); away=names.get(team_name(event['away_team']))
                if not home or not away:continue
                outcomes=[event['home_team'],'Draw',event['away_team']]
                markets={}
                for book in event.get('bookmakers',[]):
                    if book['key'] not in {'pinnacle','bwin','williamhill'}:continue
                    for market in book.get('markets',[]):
                        if market.get('key')!='h2h':continue
                        stamp_value=market.get('last_update',book.get('last_update'))
                        if not stamp_value:continue
                        stamp=aware(stamp_value)
                        if not at-timedelta(hours=1)<=stamp<=at:continue
                        prices={o['name']:float(o['price']) for o in market['outcomes']}
                        if set(prices)==set(outcomes):markets[book['key']]=[prices[o] for o in outcomes]
                if 'pinnacle' not in markets or len(markets)<2:continue
                own=model.predict(home,away); market=consensus(markets); p,confidence=blend(own,market)
                sufficient=bool(model.count>=200 and latest and (at.date()-latest).days<=14 and min(counts.get(home,0),counts.get(away,0))>=5)
                canonical=f'{sport}/{event["id"]}'
                for i,outcome in enumerate(outcomes):
                    selection=f'1X2: {outcome}'
                    c=Candidate(canonical,selection,p[i],eligible,sufficient,False,False)
                    candidates.append(c)
                    metadata[(canonical,selection)]={'home':event['home_team'],'away':event['away_team'],
                        'commence_time':kickoff.isoformat(),'sport_label':'Fútbol','league_label':label,
                        'market_label':'Resultado del partido (90 minutos)','selection_label':'Empate' if outcome=='Draw' else outcome,
                        'confidence':confidence,'explanation':f'Probabilidad del modelo combinada con cuotas de mercado sin margen; modelo {own[i]:.1%}, mercado {market[i]:.1%}.'}
                    produced+=1
            diagnostics.append(f'{label}: {produced} pronósticos exploratorios; elegibilidad histórica={eligible}. Lesiones/liquidez no verificadas: selecciones bloqueadas.')
        except (OSError,ValueError,KeyError,TypeError,RuntimeError):
            # URLs with credentials can appear in low-level errors: never forward them.
            diagnostics.append(f'{label}: fuente incompleta o no disponible; se descartó el deporte para hoy.')
            candidates=[c for c in candidates if not c.event.startswith(sport+'/')]
    diagnostics.append('NBA, MLB, ATP/WTA, UFC y otras ligas: sin validación y contexto suficientes; descartados.')
    return candidates,metadata,diagnostics
