from datetime import datetime, timedelta
import io
import json
import zipfile
import pytest
from sportsvalue import information as info
from sportsvalue.data import Event
from sportsvalue.ledger import BOGOTA

T = datetime(2026, 12, 2, 8, tzinfo=BOGOTA)


def test_fresh_information_preserves_journal_and_deduplicates(tmp_path, monkeypatch):
    journal = tmp_path / 'data/journal/ledger.sqlite3'
    journal.parent.mkdir(parents=True); journal.write_bytes(b'ORIGINAL_JOURNAL')
    monkeypatch.delenv('ODDS_API_KEY', raising=False)
    rows = [Event(T.date()-timedelta(days=1), 'football', 'E0', 'A', 'B', 2, 1, {}, []),
            Event(T.date(), 'football', 'E0', 'Future', 'Hidden', 9, 0, {}, [])]
    monkeypatch.setattr(info, 'football_archive', lambda *args, **kwargs: rows)
    sent = []
    monkeypatch.setattr(info, 'send_telegram', lambda report: sent.append(report) or 7)
    first = info.run_information(tmp_path, T)
    assert first['delivery'] == 'sent' and first['journal_modified'] is False
    assert 'A 2–1 B' in sent[0] and 'Future' not in sent[0]
    assert '2026-12-02' in sent[0] and 'Estado de validación' in sent[0] and 'ODDS_API_KEY pendiente' in sent[0]
    receipts = json.loads((tmp_path / 'data/information-receipts.json').read_text())
    assert info.run_information(tmp_path, T, receipts)['delivery'] == 'already_sent'
    assert len(sent) == 1 and journal.read_bytes() == b'ORIGINAL_JOURNAL'


def test_failed_sources_still_report_without_initializing_journal(tmp_path, monkeypatch):
    def fail(*args, **kwargs): raise RuntimeError('SECRET')
    monkeypatch.setattr(info, 'football_archive', fail)
    monkeypatch.delenv('ODDS_API_KEY', raising=False)
    monkeypatch.setattr(info, 'send_telegram', lambda report: 9)
    info.run_information(tmp_path, T)
    report = (tmp_path/'reports/information/2026-12-02.md').read_text()
    assert 'SECRET' not in report and 'no disponibles' in report
    assert not (tmp_path/'data/journal').exists()


def test_manual_preview_keeps_daily_receipt(tmp_path, monkeypatch):
    monkeypatch.setattr(info, 'build_information', lambda *args: 'Experimental paper preview')
    monkeypatch.setattr(info, 'send_telegram', lambda report: 99)
    result = info.run_information(tmp_path, T, {'2026-12-02':7}, preview=True)
    assert result['delivery'] == 'sent_preview'
    assert json.loads((tmp_path/'data/information-receipts.json').read_text()) == {'2026-12-02':7}
    assert not (tmp_path/'data/journal').exists()


def test_information_receipts_survive_between_runners():
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, 'w') as z:
        z.writestr('information-receipts.json', json.dumps({'2026-12-02': 7}))
    def fetch(url):
        return json.dumps({'artifacts':[{'id':1, 'created_at':'2026-12-02', 'expired':False}]}).encode() if '/artifacts?' in url else archive.getvalue()
    assert info.restore_receipts(fetch, 'owner/repo', '20') == {'2026-12-02':7}
    def missing(url):
        return json.dumps({'artifacts':[]} if '/artifacts?' in url else {'workflow_runs':[{'id':19},{'id':20}]}).encode()
    with pytest.raises(RuntimeError, match='receipts missing'):
        info.restore_receipts(missing, 'owner/repo', '20')
