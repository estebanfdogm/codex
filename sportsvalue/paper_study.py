"""Prospective research predictions, separate from qualified bets and bankroll."""
import csv
from datetime import datetime, timedelta
import io
import json
import math
from pathlib import Path
from urllib.request import urlopen
from zoneinfo import ZoneInfo
import zipfile
from .data import football_archive
from .ledger import aware
from .models import Football
from .reporting import text
from .value import minimum_odds

LEAGUES = {'E0': 'Premier League', 'SP1': 'LaLiga', 'I1':'Serie A', 'D1':'Bundesliga', 'F1':'Ligue 1'}
FIXTURES_URL = 'https://www.football-data.co.uk/fixtures.csv'


def fetch_fixtures():
    with urlopen(FIXTURES_URL, timeout=45) as response:
        raw = response.read()
    reader = csv.DictReader(io.StringIO(raw.decode('utf-8-sig')))
    if not {'Div', 'Date', 'HomeTeam', 'AwayTeam', 'Time'} <= set(reader.fieldnames or []):
        raise ValueError('Unexpected fixture schema')
    return list(reader)


def forecast(rows, histories, at):
    at = aware(at); candidates = []
    for code, history in histories.items():
        model = Football(); counts = {}; latest = None
        for e in sorted(history, key=lambda e: e.day):
            if e.day >= at.date():
                continue
            model.update(e.home, e.away, e.home_score, e.away_score)
            latest = e.day
            for name in (e.home, e.away):
                counts[name] = counts.get(name, 0) + 1
        if model.count < 200 or latest is None or (at.date() - latest).days > 14:
            continue
        for row in rows:
            if row.get('Div') != code:
                continue
            try:
                kickoff = aware(datetime.strptime(row['Date'] + ' ' + row['Time'], '%d/%m/%Y %H:%M').replace(tzinfo=ZoneInfo('Europe/London')))
                home, away = row['HomeTeam'], row['AwayTeam']
                if not at < kickoff <= at + timedelta(days=3) or min(counts.get(home, 0), counts.get(away, 0)) < 5:
                    continue
                probabilities = model.predict(home, away)
                outcome = max(range(3), key=lambda i: probabilities[i])
                p = probabilities[outcome]
                # Select for prospective observation by model probability, not claimed value.
                reference = None
                for book in ('B365', 'WH', 'BW', 'PS'):
                    try:
                        price = float(row[book + ('H', 'D', 'A')[outcome]])
                        if math.isfinite(price) and price > 1:
                            reference = {'book': book, 'odds': price}
                            break
                    except (KeyError, ValueError, TypeError):
                        pass
                key = '|'.join((code, kickoff.isoformat(), home, away))
                candidates.append({'id': key, 'league': code, 'home': home, 'away': away,
                                   'kickoff': kickoff.isoformat(), 'generated_at': at.isoformat(),
                                   'outcome': outcome, 'probability': p, 'own_probabilities': probabilities, 'reference': reference,
                                   'minimum_odds': minimum_odds(p), 'model': 'Poisson-Elo-v1-unvalidated',
                                   'result': None})
            except (ValueError, KeyError, TypeError):
                continue
    return sorted(candidates, key=lambda c: (-c['probability'], c['kickoff'], c['id']))


def settle(study, histories, at):
    at = aware(at)
    results = {(code, e.day.isoformat(), e.home, e.away): e for code, events in histories.items()
               for e in events if e.day < at.date()}
    for pick in study:
        if pick.get('result') is not None:
            continue
        source_day = aware(pick['kickoff']).astimezone(ZoneInfo('Europe/London')).date().isoformat()
        event = results.get((pick['league'], source_day, pick['home'], pick['away']))
        if event is not None:
            actual = 0 if event.home_score > event.away_score else 1 if event.home_score == event.away_score else 2
            pick['result'] = 'acierto' if actual == pick['outcome'] else 'fallo'
            pick['score'] = f'{int(event.home_score)}-{int(event.away_score)}'
            pick['checked_at'] = at.isoformat()
    return study


def restore_study(fetch, repo):
    base = f'https://api.github.com/repos/{repo}/actions'
    artifacts = json.loads(fetch(base + '/artifacts?name=sportsvalue-paper-study&per_page=100'))['artifacts']
    if not artifacts:
        return []
    latest = max(artifacts, key=lambda a: a['created_at'])
    if latest.get('expired'):
        raise RuntimeError('Paper study expired; restore its backup. Original journal untouched.')
    raw = fetch(f'{base}/artifacts/{latest["id"]}/zip')
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        if archive.namelist() != ['paper-study.json'] or archive.infolist()[0].file_size > 4 * 1024 * 1024:
            raise RuntimeError('Invalid paper study archive.')
        study = json.loads(archive.read('paper-study.json'))
    required = {'id', 'league', 'home', 'away', 'kickoff', 'generated_at', 'outcome', 'probability', 'reference', 'minimum_odds', 'model', 'result'}
    if not isinstance(study, list) or any(not isinstance(p, dict) or not required <= set(p) for p in study):
        raise RuntimeError('Paper study is incomplete; no predictions overwritten.')
    return study


def update_study(root, at, study):
    root = Path(root); at = aware(at); issues = []; histories = {}
    cache = root / 'data/information-cache'
    year = at.year if at.month >= 7 else at.year - 1
    for code in LEAGUES:
        try:
            history = []
            for start in range(2022, year + 1):
                season = f'{start % 100:02d}{(start + 1) % 100:02d}'
                history += football_archive(code, season, cache, refresh=start == year)
            histories[code] = history
        except (OSError, ValueError, KeyError, TypeError, RuntimeError):
            issues.append(f'{LEAGUES[code]}: histórico incompleto; no se pronostica esa liga.')
    study = settle([dict(p) for p in study], histories, at)
    try:
        candidates = forecast(fetch_fixtures(), histories, at)
    except (OSError, ValueError, KeyError, TypeError, RuntimeError):
        candidates = []
        issues.append('Agenda de próximos partidos no disponible; no se inventan selecciones.')
    known = {p['id'] for p in study}
    today_count = sum(aware(p['generated_at']).date() == at.date() for p in study)
    for pick in candidates:
        if today_count >= 3:
            break
        if pick['id'] not in known:
            study.append(pick); known.add(pick['id']); today_count += 1
    path = root / 'data/paper-study.json'; path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(study, ensure_ascii=False, indent=2), encoding='utf-8')
    return study, issues


def render_study(study, at, issues=()):
    at = aware(at)
    upcoming = [p for p in study if p['result'] is None and aware(p['kickoff']) > at]
    upcoming.sort(key=lambda p: (p['kickoff'], p['id']))
    lines = ['## Selecciones concretas de seguimiento paper', '',
             '**Pronósticos experimentales, sin validación de rentabilidad.** Se elige el resultado 1X2 de mayor probabilidad del modelo; no se ha demostrado que supere al mercado. '
             'No se verificaron lesiones ni liquidez. No son recomendaciones habilitadas para dinero real ni tickets del bankroll.', '']
    for i, p in enumerate(upcoming[:9], 1):
        selection = (p['home'], 'Empate', p['away'])[p['outcome']]
        kickoff = aware(p['kickoff'])
        lines += [f'### {i}. {text(p["home"])} vs. {text(p["away"])}', '',
                  f'- {LEAGUES[p["league"]]} · {kickoff:%Y-%m-%d %H:%M} Colombia (agenda publicada; confirmar cambios).',
                  f'- **Selección paper: {text(selection)} — resultado del partido en 90 minutos (1X2).**',
                  f'- Probabilidad calculada: {p["probability"]:.1%}. No está calibrada para este período; confianza sin validar.',
                  f'- Cuota justa matemática del modelo: {1/p["probability"]:.2f}.']
        if p['reference']:
            lines.append(f'- Cuota de referencia publicada: {p["reference"]["odds"]:.2f} ({text(p["reference"]["book"])}); es una captura del CSV, no una cuota en vivo ni de Betplay.')
        else:
            lines.append('- Cuota de referencia: no disponible.')
        if p['minimum_odds']:
            lines.append(f'- Umbral matemático para edge >5% según el modelo: {p["minimum_odds"]:.2f}. No prueba que exista valor real ni una oferta disponible.')
        if p['reference'] and (p['minimum_odds'] is None or p['reference']['odds'] < p['minimum_odds']):
            lines.append('- **Cuota publicada insuficiente para el umbral del modelo: descartar como apuesta. Se conserva solo para comparar el pronóstico.**')
        elif p['reference'] and not 1.5 <= p['reference']['odds'] <= 3.5:
            lines.append('- **Cuota publicada fuera del rango 1,50–3,50: descartar como apuesta. Solo seguimiento.**')
        else:
            lines.append('- Elegibilidad para apostar: bloqueada por validación, lesiones y liquidez pendientes, aunque el precio supere el umbral matemático.')
        lines += ['- Registro: 1 pronóstico para comparar acierto/fallo; sin stake ni modificación de los 100.000 COP ficticios.',
                  f'- Registrado antes del partido: {text(p["generated_at"])}.', '']
    if not upcoming:
        lines += ['No hay partidos futuros con agenda e histórico suficientes en esta consulta. No se fabrican apuestas.', '']
    done = [p for p in study if p['result'] is not None]
    hits = sum(p['result'] == 'acierto' for p in done)
    lines += ['### Comparación del seguimiento', '',
              f'- Pronósticos registrados: {len(study)}; resueltos: {len(done)}; aciertos: {hits}; fallos: {len(done)-hits}.',
              '- Se comprueban resultados de días anteriores. Un partido sin resultado verificable permanece pendiente.',
              '- Acierto no equivale a rentabilidad; sin cuotas ejecutables no se calcula ROI ni se inventa CLV.',
              '- Combinadas desactivadas. El diario y el reloj paper originales permanecen intactos.', '',
              '[Fuente de agenda y cuotas publicadas](https://www.football-data.co.uk/matches.php). Se actualiza por tandas; las cuotas pueden estar desactualizadas.', '']
    lines += [f'- {text(issue)}' for issue in issues]
    return '\n'.join(lines)
