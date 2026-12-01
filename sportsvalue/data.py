"""Public CSV archive and authenticated Odds API adapter; no Betplay access."""
import csv
import hashlib
import io
import json
import logging
import os
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen

log = logging.getLogger(__name__)


@dataclass
class Event:
    day: date
    sport: str
    league: str
    home: str
    away: str
    home_score: float
    away_score: float
    markets: dict
    offer: list
    context: dict = field(default_factory=dict)
    # Historical archive does not supply quote observation timestamps.
    timestamp_verified: bool = False
    offer_book: str = "b365"


def football_archive(code, season, directory, refresh=False):
    if code not in {"E0", "SP1"} or not re.fullmatch(r"[0-9]{4}",season) or (int(season[:2])+1)%100 != int(season[2:]):
        raise ValueError("Unsupported league/season")
    path = Path(directory) / f"{code}-{season}.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    url = f"https://www.football-data.co.uk/mmz4281/{season}/{code}.csv"
    if refresh or not path.exists():
        with urlopen(url, timeout=45) as response:
            raw = response.read()
        if not {"Date", "HomeTeam", "FTHG"} <= set(next(csv.reader(io.StringIO(raw.decode('utf-8-sig'))))):
            raise ValueError("Unexpected archive schema")
        path.write_bytes(raw)
    raw = path.read_bytes()
    meta = {"url": url, "sha256": hashlib.sha256(raw).hexdigest(),
            "retrieved_at": datetime.now(timezone.utc).isoformat(),
            "quote_timestamps_verified": False}
    sidecar = path.with_suffix('.provenance.json')
    if refresh or not sidecar.exists():
        sidecar.write_text(json.dumps(meta,indent=2))
    events = []
    def prices(row, prefix):
        try:
            odds = [float(row[prefix+s]) for s in ('H','D','A')]
            return odds if all(x > 1 for x in odds) else None
        except (KeyError,ValueError):
            return None
    for row in csv.DictReader(io.StringIO(raw.decode('utf-8-sig'))):
        try:
            day = datetime.strptime(row['Date'], '%d/%m/%Y').date()
            hg, ag = int(row['FTHG']), int(row['FTAG'])
        except (ValueError,KeyError):
            continue
        markets = {name: odds for name,prefix in
                   [('pinnacle','PS'),('williamhill','WH'),('bwin','BW')]
                   if (odds := prices(row,prefix)) is not None}
        # Never use closing columns (...C...) in the decision reference.
        events.append(Event(day,'football',code,row['HomeTeam'],row['AwayTeam'],
                            hg,ag,markets,prices(row,'B365') or []))
    log.info('%s %s: %s results', code,season,len(events))
    return events


def fetch_odds(sport, output):
    """Explicit command consumes API quota. Persist safe data only, never request URL/key."""
    key = os.environ.get('ODDS_API_KEY')
    if not key:
        raise ValueError('Configure ODDS_API_KEY in the environment')
    if not sport or any(c not in 'abcdefghijklmnopqrstuvwxyz0123456789_' for c in sport):
        raise ValueError('Invalid sport key')
    query = urlencode({'apiKey': key, 'regions': 'eu,uk', 'markets': 'h2h', 'oddsFormat':'decimal'})
    try:
        with urlopen(f'https://api.the-odds-api.com/v4/sports/{sport}/odds/?{query}',timeout=30) as r:
            payload = json.load(r)
    except Exception:
        # Underlying exception can contain the credential-bearing URL.
        raise RuntimeError('Odds API request failed; check access, quota and sport key') from None
    Path(output).parent.mkdir(parents=True,exist_ok=True)
    Path(output).write_text(json.dumps({'fetched_at':datetime.now(timezone.utc).isoformat(),
                                      'events':payload},ensure_ascii=False,indent=2))
    return len(payload)
