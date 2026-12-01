from datetime import datetime, timedelta
from sportsvalue.data import Event
from sportsvalue.ledger import BOGOTA
from sportsvalue import paper_study as ps

T = datetime(2026, 12, 1, 8, tzinfo=BOGOTA)


def history():
    return [Event(T.date()-timedelta(days=200-i), 'football', 'E0', 'A', 'B', 2, 1, {}, []) for i in range(200)]


def fixtures():
    return [{'Div':'E0', 'Date':'02/12/2026', 'Time':'20:00', 'HomeTeam':'A', 'AwayTeam':'B', 'B365H':'2.1'}]


def test_forecast_future_known_teams_and_time_conversion():
    picks = ps.forecast(fixtures(), {'E0':history()}, T)
    assert len(picks) == 1
    assert picks[0]['kickoff'] == '2026-12-02T15:00:00-05:00'
    assert picks[0]['reference'] == {'book':'B365', 'odds':2.1}
    assert picks[0]['model'].endswith('unvalidated')
    assert ps.forecast(fixtures(), {'E0':history()[:5]}, T) == []
    unknown = fixtures(); unknown[0]['HomeTeam'] = 'Unknown'
    assert ps.forecast(unknown, {'E0':history()}, T) == []
    assert ps.forecast(fixtures(), {'E0':history()}, T+timedelta(days=5)) == []


def test_no_future_result_leak_and_settle_without_bankroll():
    original = ps.forecast(fixtures(), {'E0':history()}, T)[0]
    future = Event(T.date()+timedelta(days=1), 'football', 'E0', 'A', 'B', 99, 0, {}, [])
    changed = ps.forecast(fixtures(), {'E0':history()+[future]}, T)[0]
    assert original['probability'] == changed['probability']
    assert ps.settle([original], {'E0':[future]}, T+timedelta(days=1))[0]['result'] is None
    assert ps.settle([original], {'E0':[future]}, T+timedelta(days=2))[0]['result'] == 'acierto'


def test_study_registration_idempotent_and_original_journal_untouched(tmp_path, monkeypatch):
    journal = tmp_path/'data/journal/ledger.sqlite3'
    journal.parent.mkdir(parents=True); journal.write_bytes(b'ORIGINAL')
    monkeypatch.setattr(ps, 'LEAGUES', {'E0':'Premier League'})
    monkeypatch.setattr(ps, 'football_archive', lambda *args, **kwargs:history())
    monkeypatch.setattr(ps, 'fetch_fixtures', fixtures)
    study, _ = ps.update_study(tmp_path, T, [])
    again, _ = ps.update_study(tmp_path, T, study)
    assert len(study) == len(again) == 1
    assert journal.read_bytes() == b'ORIGINAL'
    rendered = ps.render_study(study, T)
    assert 'Selección paper: A' in rendered and 'sin stake' in rendered
    study[0]['reference'] = {'book':'B365', 'odds':1.1}
    assert 'descartar como apuesta' in ps.render_study(study, T)
