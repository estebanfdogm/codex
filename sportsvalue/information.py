"""Daily information for paper trials; never opens or creates the betting journal."""
import io
import json
import os
from pathlib import Path
import zipfile
from .data import football_archive, fetch_odds
from .ledger import aware, now
from .notify import send_telegram
from .reporting import text


def restore_receipts(fetch, repo, run_id, attempt='1'):
    base = f'https://api.github.com/repos/{repo}/actions'
    artifacts = json.loads(fetch(base + '/artifacts?name=sportsvalue-information-receipts&per_page=100'))['artifacts']
    if not artifacts:
        runs = json.loads(fetch(base + '/workflows/daily.yml/runs?per_page=100'))['workflow_runs']
        if not any(str(r['id']) == str(run_id) for r in runs) or any(str(r['id']) != str(run_id) for r in runs) or str(attempt) != '1':
            raise RuntimeError('Information delivery receipts missing; refusing an unverified duplicate delivery.')
        return {}
    latest = max(artifacts, key=lambda a: a['created_at'])
    if latest.get('expired'):
        raise RuntimeError('Information receipts expired; restore backup before sending again.')
    raw = fetch(f'{base}/artifacts/{latest["id"]}/zip')
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        if archive.namelist() != ['information-receipts.json'] or archive.infolist()[0].file_size > 65536:
            raise RuntimeError('Invalid information receipts archive.')
        receipts = json.loads(archive.read('information-receipts.json'))
    if not isinstance(receipts, dict) or any(not isinstance(k, str) or len(k) != 10 or not isinstance(v, int) or isinstance(v, bool) or v <= 0 for k, v in receipts.items()):
        raise RuntimeError('Invalid information receipts; no delivery attempted.')
    return receipts


def build_information(root, at, study_section=None):
    root = Path(root); at = aware(at)
    cache = root / 'data/information-cache'
    lines = [f'# Información diaria para pruebas — {at:%Y-%m-%d}', '',
             f'Generado: {at:%H:%M} — America/Bogota. **PAPER: dinero ficticio.**', '',
             '## Estado de validación', '',
             'Ningún deporte ni combinada está validado para recomendar apuestas. '
             'Los pronósticos de seguimiento, cuando aparecen, son investigación prospectiva separada del bankroll.', '',
             '## Datos recientes', '']
    if study_section:
        lines[4:4] = [study_section, '']
    year = at.year if at.month >= 7 else at.year - 1
    season = f'{year % 100:02d}{(year + 1) % 100:02d}'
    for sport, code, label in [('soccer_epl', 'E0', 'Premier League'), ('soccer_spain_la_liga', 'SP1', 'LaLiga')]:
        lines += [f'### {label}', '']
        try:
            events = football_archive(code, season, cache, refresh=True)
            recent = sorted((e for e in events if e.day < at.date()), key=lambda e: (e.day, e.home, e.away), reverse=True)[:3]
            lines += [f'- {e.day}: {text(e.home)} {int(e.home_score)}–{int(e.away_score)} {text(e.away)}.' for e in recent]
            if not recent:
                lines.append('- No hay resultados anteriores a hoy en la fuente consultada.')
        except (OSError, ValueError, KeyError, TypeError, RuntimeError):
            lines.append('- Resultados no disponibles en esta consulta; no se inventan partidos ni marcadores.')
        lines += [f'- [Fuente de resultados](https://www.football-data.co.uk/mmz4281/{season}/{code}.csv). Puede actualizarse con retraso.', '']
        if os.environ.get('ODDS_API_KEY'):
            try:
                path = cache / f'{sport}.json'
                fetch_odds(sport, path)
                payload = json.loads(path.read_text(encoding='utf-8'))
                today = []
                for event in payload['events']:
                    kickoff = aware(event['commence_time'])
                    if kickoff.date() == at.date() and kickoff > at:
                        today.append((kickoff, event))
                lines.append('Partidos de hoy encontrados en el proveedor (solo agenda):')
                for kickoff, event in sorted(today, key=lambda row: row[0])[:10]:
                    lines.append(f'- {kickoff:%H:%M} Colombia: {text(event["home_team"])} vs. {text(event["away_team"])}.')
                if not today:
                    lines.append('- No se encontraron próximos partidos para hoy en esta respuesta.')
            except (OSError, ValueError, KeyError, TypeError, RuntimeError):
                lines.append('- Agenda/cuotas no verificadas: proveedor no disponible o respuesta incompleta.')
            lines.append('')
    if not os.environ.get('ODDS_API_KEY'):
        lines += ['## Cuotas y agenda', '', 'ODDS_API_KEY pendiente: no se consultó la API de cuotas en vivo. La agenda y las cuotas de referencia del seguimiento experimental, si aparecen, proceden del CSV público; sus probabilidades las calcula el modelo sin validar. No se simulan precios disponibles ni se verifican ofertas de Betplay.', '']
    lines += ['## Diario y límites', '',
              '- Bankroll inicial elegido: 100.000 COP ficticios; no es una confirmación del saldo actual.',
              '- El diario original de Cloud sigue pendiente de migración. Este modo no lo abre, inicializa, liquida ni modifica.',
              '- El reloj paper original se conserva; no hay transición automática a dinero real.',
              '- Lesiones y liquidez sin verificar; deportes y combinadas bloqueados.',
              '- No se accede a Betplay ni se colocan apuestas.', '',
              'Entrega prevista cada día a las 08:00 America/Bogota mediante GitHub Actions; GitHub puede retrasarla.', '']
    return '\n'.join(lines)


def run_information(root='.', at=None, receipts=None, study_section=None, preview=False):
    root = Path(root); at = aware(at or now()); day = at.date().isoformat()
    receipts = dict(receipts or {})
    output = root / ('reports/preview' if preview else 'reports/information'); output.mkdir(parents=True, exist_ok=True)
    report = build_information(root, at, study_section)
    path = output / f'{day}.md'; path.write_text(report, encoding='utf-8')
    if day in receipts and not preview:
        delivery = 'already_sent'
    else:
        message_id = send_telegram(report)
        if not preview:
            receipts[day] = message_id
        delivery = 'sent_preview' if preview else 'sent'
    state = root / 'data/information-receipts.json'; state.parent.mkdir(parents=True, exist_ok=True)
    state.write_text(json.dumps(dict(sorted(receipts.items())[-100:]), indent=2), encoding='utf-8')
    return {'date': day, 'report': str(path), 'delivery': delivery, 'mode': 'information', 'journal_modified': False}
