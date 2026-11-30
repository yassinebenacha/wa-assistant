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
