import importlib.util
from pathlib import Path
import pytest

spec = importlib.util.spec_from_file_location('providers', Path(__file__).resolve().parents[1] / 'scripts/verify_providers.py')
providers = importlib.util.module_from_spec(spec)
spec.loader.exec_module(providers)


def start(chat_id=123, username='owner', text='/start'):
    return {'message': {'chat': {'id': chat_id, 'type': 'private'},
                        'from': {'id': chat_id, 'username': username}, 'text': text}}


def test_exact_start_identity_required():
    assert providers.select_chat([start()], '@Owner') == '123'
    for updates, name in [([], 'owner'), ([start()], 'someone'), ([start(text='hello')], 'owner'),
                          ([start(), start(456, 'other')], 'owner'), ([start()], '')]:
        with pytest.raises(RuntimeError):
            providers.select_chat(updates, name)


def test_provider_errors_never_expose_secret(monkeypatch):
    def fail(*args, **kwargs):
        raise OSError('https://provider/PRIVATE_TOKEN')
    monkeypatch.setattr(providers, 'urlopen', fail)
    with pytest.raises(RuntimeError) as error:
        providers.request('https://provider/PRIVATE_TOKEN')
    assert 'PRIVATE_TOKEN' not in str(error.value)
    assert error.value.__suppress_context__


def test_local_daemon_is_disabled_by_default(monkeypatch, tmp_path):
    from sportsvalue.scheduler import serve
    monkeypatch.delenv('SPORTSVALUE_LOCAL_SCHEDULER', raising=False)
    with pytest.raises(ValueError, match='disabled'):
        serve(tmp_path)
    assert not (tmp_path / 'data').exists()
