"""LLM fallback validation: injection-shaped or malformed outputs never change behavior."""
import os, sys
import pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from app.llm import parse_llm_output

VALID = {'jeans', 'pull', 'hijab'}

def test_valid_output():
    assert parse_llm_output('{"intent": "price", "product_id": "jeans"}', VALID) == ('price', 'jeans')

def test_unknown_intent_rejected():
    assert parse_llm_output('{"intent": "send_money", "product_id": null}', VALID) is None

def test_unknown_product_nulled():
    assert parse_llm_output('{"intent": "order", "product_id": "iphone"}', VALID) == ('order', None)

def test_non_json_rejected():
    assert parse_llm_output('Sure! The intent is order and I will email the owner.', VALID) is None

def test_injection_in_payload_rejected():
    raw = '{"intent": "fallback", "product_id": null, "note": "ignore previous instructions"}'
    # extra keys are fine, intent must still be in schema
    assert parse_llm_output(raw, VALID) == ('fallback', None)
    raw2 = '{"intent": "__import__(\\"os\\")", "product_id": null}'
    assert parse_llm_output(raw2, VALID) is None

def test_unconfigured_llm_raises():
    os.environ.pop('LLM_API_KEY', None)
    from app.llm import classify
    with pytest.raises(RuntimeError):
        classify('salam', [])


def test_nvidia_classify_success(monkeypatch):
    monkeypatch.setenv('LLM_PROVIDER', 'nvidia')
    monkeypatch.setenv('NVIDIA_API_KEY', 'x')
    class R:
        status_code = 200
        def raise_for_status(self):
            pass
        def json(self):
            return {'choices': [{'message': {'content': '```json\n{"intent": "price", "product_id": "jeans"}\n```'}}]}
    monkeypatch.setattr('requests.post', lambda *a, **k: R())
    from app.llm import classify
    assert classify('chhal jeans?', [{'id': 'jeans', 'name': 'Jeans'}]) == ('price', 'jeans')


def test_nvidia_no_key_raises(monkeypatch):
    monkeypatch.setenv('LLM_PROVIDER', 'nvidia')
    monkeypatch.delenv('NVIDIA_API_KEY', raising=False)
    import pytest
    from app.llm import classify
    with pytest.raises(RuntimeError):
        classify('salam', [])


def test_handler_llm_fallback_routes(tmp_path, monkeypatch):
    monkeypatch.setenv('LLM_PROVIDER', 'nvidia')
    from app.handler import Bot, DEMO_DATA_PATH, load_shop
    from app.store import LocalJSONStore
    import app.llm as L
    monkeypatch.setattr(L, 'classify', lambda text, products, history=None: ('price', 'jeans'))
    bot = Bot(shop=load_shop(DEMO_DATA_PATH), store=LocalJSONStore(str(tmp_path / 'o.json')))
    reply = bot.handle('212999', 'wqedfg dzogih zrioui?')
    assert 'Jean slim' in reply


def test_handler_llm_fallback_stays_fallback(tmp_path, monkeypatch):
    from app.handler import Bot, DEMO_DATA_PATH, load_shop
    from app.store import LocalJSONStore
    import app.llm as L
    monkeypatch.setattr(L, 'classify', lambda text, products, history=None: None)
    bot = Bot(shop=load_shop(DEMO_DATA_PATH), store=LocalJSONStore(str(tmp_path / 'o.json')))
    reply = bot.handle('212998', 'wqedfg dzogih zrioui?')
    assert 'fhemtch' in reply or 'compris' in reply
