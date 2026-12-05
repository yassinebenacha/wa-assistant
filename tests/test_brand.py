"""Optional product brand: shown in price replies and the order summary when
the catalogue has one, passed to the LLM so brand questions get real answers,
and never invented (no brand -> nothing shown, no empty brackets)."""
import copy
import pytest
from app.handler import Bot, DEMO_DATA_PATH, load_shop
from app.store import LocalJSONStore
from app.router import product_brand, product_label

LANG_MSGS = {  # one price question per supported language
    'dz': 'chhal casquette?',
    'ar': 'شحال ثمن كاسكيطة؟',
    'fr': 'combien la casquette ?',
    'en': 'how much is the cap?',
}


def make_bot(tmp_path, shop=None):
    return Bot(shop=shop or load_shop(DEMO_DATA_PATH), store=LocalJSONStore(str(tmp_path / 'orders.json')))


def shop_with_brand(brand='TestBrand'):
    """Fixture independent of the live catalogue values: only the casquette
    has a brand, every other product has none."""
    shop = copy.deepcopy(load_shop(DEMO_DATA_PATH))
    for p in shop['products']:
        p['brand'] = brand if p['id'] == 'casquette' else ''
    return shop


def assert_clean(text):
    assert '()' not in text and '( )' not in text
    assert '  ' not in text


# --- helpers ---

def test_brand_and_label_with_and_without_brand():
    assert product_label({'name': 'Casquette', 'brand': 'Nike'}) == 'Casquette (Nike)'
    assert product_label({'name': 'Casquette', 'brand': '  New   Era '}) == 'Casquette (New Era)'
    for empty in ({'name': 'Casquette'}, {'name': 'Casquette', 'brand': ''},
                  {'name': 'Casquette', 'brand': '   '}, {'name': 'Casquette', 'brand': None}):
        assert product_brand(empty) == ''
        assert product_label(empty) == 'Casquette'


def test_live_catalogue_brand_field_is_a_string_and_not_invented():
    """The field exists on the legacy catalogue; values come from the owner only."""
    for p in load_shop(DEMO_DATA_PATH)['products']:
        assert isinstance(p.get('brand', ''), str)


# --- price reply ---

@pytest.mark.parametrize('lang,msg', LANG_MSGS.items())
def test_price_reply_with_brand(tmp_path, lang, msg):
    bot = make_bot(tmp_path, shop_with_brand())
    r = bot.handle('2127%s' % lang, msg)
    assert 'Casquette (TestBrand)' in r and '69' in r
    assert_clean(r)


def test_price_reply_keeps_plain_name_in_order_hint(tmp_path):
    bot = make_bot(tmp_path, shop_with_brand())
    r = bot.handle('212700', 'chhal casquette?')
    assert 'bghit nchri Casquette"' in r   # keyword still matches when customer copies it


@pytest.mark.parametrize('lang,msg', LANG_MSGS.items())
def test_price_reply_without_brand(tmp_path, lang, msg):
    bot = make_bot(tmp_path)                # live catalogue: brands empty
    r = bot.handle('2128%s' % lang, msg)
    assert 'Casquette' in r and '69' in r and '(' not in r.split('\n')[0]
    assert_clean(r)


def test_every_live_product_price_reply_is_clean(tmp_path):
    bot = make_bot(tmp_path)
    for i, p in enumerate(bot.shop['products']):
        r = bot.handle('21290%d' % i, 'chhal %s?' % p['keywords'][0])
        assert r.startswith(p['name'] + ':'), r
        assert_clean(r.split('\n')[0])


# --- order summary ---

def _order_casquette(bot, wa):
    bot.handle(wa, 'bghit nchri casquette')
    bot.handle(wa, '1')
    bot.handle(wa, 'Karim Test')
    bot.handle(wa, '0612345678')
    return bot.handle(wa, 'casa')


def test_order_summary_with_brand_and_order_keeps_plain_name(tmp_path):
    bot = make_bot(tmp_path, shop_with_brand())
    summary = _order_casquette(bot, '212702')
    assert '1 x Casquette (TestBrand)' in summary and 'Total' in summary
    bot.handle('212702', 'wakha')
    o = bot.store.today()[0]
    assert o['product'] == 'Casquette'      # tracking + "status #N" unchanged
    assert o['brand'] == 'TestBrand'


def test_order_summary_without_brand(tmp_path):
    bot = make_bot(tmp_path)                # live catalogue: brands empty
    summary = _order_casquette(bot, '212703')
    assert '1 x Casquette (-)' in summary   # '(-)' is the existing no-size marker
    assert '()' not in summary
    bot.handle('212703', 'wakha')
    o = bot.store.today()[0]
    assert o['product'] == 'Casquette' and 'brand' not in o


# --- LLM prompt ---

def _capture_prompt(monkeypatch, reply='ok'):
    import app.llm as L
    monkeypatch.setenv('LLM_PROVIDER', 'groq')
    seen = {}
    def fake_chat(system, text, history=None):
        seen['system'] = system
        seen['history'] = history
        return reply
    monkeypatch.setattr(L, '_groq_chat', fake_chat)
    return L, seen


def test_llm_prompt_with_brand(monkeypatch):
    L, seen = _capture_prompt(monkeypatch)
    L.answer('chno lmarka dyal casquette?', shop_with_brand())
    assert '- Casquette, brand: TestBrand: 69 DH' in seen['system']
    assert '- T-shirt basique: 79 DH' in seen['system']   # no brand -> no brand text
    assert 'never make it up' in seen['system']            # no-invention rule kept


def test_llm_prompt_without_brand(monkeypatch):
    L, seen = _capture_prompt(monkeypatch)
    L.answer('chno lmarka dyal casquette?', load_shop(DEMO_DATA_PATH))   # legacy catalogue
    assert 'brand:' not in seen['system']
    assert 'never make it up' in seen['system']


def test_midorder_brand_question_gets_brand_context(tmp_path, monkeypatch):
    """Brand question at the qty step: the LLM sees the brand in the catalogue
    AND in the current-order note, then the pending step is re-asked."""
    L, seen = _capture_prompt(monkeypatch, reply='Casquette dyalna TestBrand.')
    bot = make_bot(tmp_path, shop_with_brand())
    bot.handle('212704', 'bghit nchri casquette')
    r = bot.handle('212704', 'chno lmarka dyalha?')
    assert 'TestBrand' in r and 'wa7ed' in r              # answered + qty re-asked
    assert 'brand: TestBrand' in seen['system']
    assert any('Casquette (TestBrand)' in str(h) for h in seen['history'])
    assert '212704' in bot.sessions                        # flow still alive
