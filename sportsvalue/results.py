"""Conservative settlement of league full-time 1X2 paper bets from Odds API scores."""
import json
import logging
import os
import re
from urllib.parse import urlencode
from urllib.request import urlopen
from .ledger import aware

# No knockout matches: extra-time score semantics are ambiguous without extra fields.
SUPPORTED={'soccer_epl','soccer_spain_la_liga'}
log=logging.getLogger(__name__)


def fetch_scores(sport):
    if sport not in SUPPORTED:raise ValueError('Unsupported score settlement sport')
    key=os.environ.get('ODDS_API_KEY')
    if not key:raise ValueError('ODDS_API_KEY absent')
    query=urlencode({'apiKey':key,'daysFrom':3,'dateFormat':'iso'})
    try:
        with urlopen(f'https://api.the-odds-api.com/v4/sports/{sport}/scores/?{query}',timeout=30) as r:
            data=json.load(r)
        if not isinstance(data,list):raise ValueError('Invalid scores response')
    except Exception:
        raise RuntimeError('Scores API request failed; credentials and request URL omitted') from None
    return data


def settle_pending(ledger,at,fetcher=fetch_scores):
    """Journal event ID sport/event-id; market '1X2: exact outcome name'.

    Other market formats remain pending, rather than guessing results. No void
    inference, no automatic manual-money settlement, and no invented closing odds.
    """
    at=aware(at)
    with ledger.connect() as c:
        pending=[dict(r) for r in c.execute("SELECT * FROM bets WHERE settled IS NULL AND mode='paper'")]
    cache={}; updated=[]; diagnostics=[]
    for bet in pending:
        events=json.loads(bet['events'])
        if len(events)!=1 or '/' not in events[0] or not bet['market'].startswith('1X2: '):
            diagnostics.append(f"Ticket {bet['id']}: formato sin liquidación automática; sigue pendiente.")
            continue
        sport,event_id=events[0].split('/',1)
        if sport not in SUPPORTED:
            diagnostics.append(f"Ticket {bet['id']}: deporte/mercado sin liquidador verificado.")
            continue
        if sport not in cache:
            try:cache[sport]=fetcher(sport)
            except (ValueError,RuntimeError):
                cache[sport]=[]; diagnostics.append(f'{sport}: resultados no disponibles; no se liquidaron por suposición.')
        matches=[e for e in cache[sport] if e.get('id')==event_id]
        if len(matches)!=1:continue
        e=matches[0]
        if e.get('completed') is not True:continue
        try:
            if aware(e['commence_time'])>at:continue
            scores=e['scores']
            if len(scores)!=2:continue
            names=[e['home_team'],e['away_team']]
            if len({s['name'] for s in scores})!=2:continue
            values={s['name']:s['score'] for s in scores}
            if set(values)!=set(names) or any(not re.fullmatch(r'\d+',str(x)) for x in values.values()):continue
            h,a=(int(values[n]) for n in names)
            winner=names[0] if h>a else names[1] if h<a else 'Draw'
            selection=bet['market'][5:]
            if selection not in {*names,'Draw'}:continue
            ledger.settle(bet['id'],'win' if selection==winner else 'loss',at=at)
            updated.append(f"{bet['id']}: {'ganada' if selection==winner else 'perdida'} (paper).")
        except (KeyError,TypeError,ValueError):
            diagnostics.append(f"Ticket {bet['id']}: respuesta incompleta; se mantiene pendiente.")
    return updated,diagnostics
