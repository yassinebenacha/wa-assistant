"""NEXORA Market business catalogue, USD currency formatting, variants,
configurable (blank/TBD and numeric) delivery fees, and GSheets schema tests."""
import copy, os, sys
import pytest
sys.path.insert(0, os.path.dirname(__file__))
from app.handler import Bot, load_shop
from app.notify import owner_notification
from app.router import find_product, find_size, find_variant, format_money, shop_currency
from app.store import GSheetsStore, LocalJSONStore, ORDER_COLS, SESSION_COLS, store_from_env
from test_gsheets import FakeClock, FakeSpreadsheet, FakeWorksheet

OWNER = '212696545641'
FORBIDDEN_MAD = (' DH', 'MAD', 'درهم')


def make_nexora_bot(tmp_path, shop=None):
    return Bot(shop=shop, store=LocalJSONStore(str(tmp_path / 'orders.json')), owner_phone=OWNER)


def assert_no_mad(text):
    for tok in FORBIDDEN_MAD:
        assert tok not in text, 'Unexpected MAD currency token %r in: %s' % (tok, text)


# --- default catalogue & LocalJSONStore fallback ---

def test_default_bot_loads_nexora_usd_and_local_json_fallback(tmp_path, monkeypatch):
    monkeypatch.delenv('GOOGLE_CREDS_JSON', raising=False)
    monkeypatch.delenv('SHEET_ID', raising=False)
    monkeypatch.delenv('SHOP_DATA_PATH', raising=False)
    store = store_from_env(str(tmp_path / 'orders.json'))
    assert isinstance(store, LocalJSONStore)

    bot = Bot(store=store)
    assert bot.shop['shop']['name'] == 'NEXORA Market'
    assert bot.shop['shop']['tagline'] == 'Everyday. Better.'
    assert shop_currency(bot.shop) == 'USD'
    assert len(bot.shop['products']) >= 15

    cats = {p['category'] for p in bot.shop['products']}
    assert {'Electronics', 'Fashion', 'Sneakers', 'Lifestyle', 'Accessories'} <= cats

    seen_ids = set()
    for p in bot.shop['products']:
        assert p['id'] not in seen_ids
        seen_ids.add(p['id'])
        assert p['brand'] and p['model'] and p['source_url'].startswith('https://')
        assert isinstance(p['price'], (int, float)) and p['price'] > 0
        assert p['price_verified_at'] == '2026-12-05'
        assert p['active'] is True


# --- currency formatting ---

def test_format_money_usd_mad_and_tbd():
    assert format_money(48, 'USD') == '$48.00'
    assert format_money(49.95, 'USD') == '$49.95'
    assert format_money(18.98, 'USD') == '$18.98'
    assert format_money(None, 'USD') == 'TBD'
    assert format_money(79, 'MAD', 'fr') == '79 DH'
    assert format_money(79, 'MAD', 'ar') == '79 درهم'
    assert format_money(79.5, 'MAD', 'fr') == '79.50 DH'


# --- product lookup & catalogue display ---

def test_product_lookup_by_keyword_model_brand_and_name():
    products = load_shop()['products']
    assert find_product('how much is WF-C510?', products)['id'] == 'sony-wf-c510'
    assert find_product('price of JBL Clip 5', products)['id'] == 'jbl-clip-5'
    assert find_product('I want Anker A1259', products)['id'] == 'anker-nano-10k'
    assert find_product('Logitech M350s price', products)['id'] == 'logitech-pebble-m350s'
    assert find_product('do you have Nike Air Force 1?', products)['id'] == 'nike-af1-07'
    assert find_product('adidas samba og', products)['id'] == 'adidas-samba-og'
    assert find_product('casio f-91w-1', products)['id'] == 'casio-f91w-1'


def test_catalogue_display_grouped_in_usd_with_no_mad(tmp_path):
    bot = make_nexora_bot(tmp_path)
    reply = bot.handle('u1', 'catalog')
    assert '[Electronics]' in reply and '[Sneakers]' in reply and '[Accessories]' in reply
    assert '$69.99' in reply and '$79.95' in reply and '$49.99' in reply and '$115.00' in reply
    assert_no_mad(reply)


@pytest.mark.parametrize('lang,msg', [
    ('en', 'how much is Sony WF-C510?'),
    ('fr', 'combien coute le Sony WF-C510 ?'),
    ('dz', 'chhal taman Sony WF-C510?'),
    ('ar', 'شحال ثمن Sony WF-C510؟'),
])
def test_price_reply_usd_multilingual_consistency(tmp_path, lang, msg):
    bot = make_nexora_bot(tmp_path)
    reply = bot.handle('u_' + lang, msg)
    assert '$69.99' in reply
    assert 'Black' in reply  # variants shown
    # Brand not duplicated when already in product name
    assert '(Sony)' not in reply
    assert_no_mad(reply)


# --- variants, sizes, and delivery fee calculations ---

def test_variant_and_sneaker_size_checkout_with_blank_shipping_fee_is_tbd(tmp_path):
    bot = make_nexora_bot(tmp_path)
    r = bot.handle('u2', 'I want to buy Nike Air Force 1')
    assert 'White/White' in r and 'Black/Black' in r  # asks variant

    bad = bot.handle('u2', 'Purple')
    assert 'not available' in bad.lower()

    ask_size = bot.handle('u2', 'White/White')
    assert 'US 9' in ask_size

    ask_qty = bot.handle('u2', '9')                   # matches US 9
    assert 'How many' in ask_qty

    bot.handle('u2', '1')
    bot.handle('u2', 'Alex Morgan')
    bot.handle('u2', '14155550199')
    summary = bot.handle('u2', 'International')
    assert '$115.00' in summary
    assert 'shipping fee to be confirmed' in summary.lower()
    assert '$0.00' not in summary and 'free' not in summary.lower()
    assert_no_mad(summary)

    done = bot.handle('u2', 'yes')
    assert '#1' in done
    order = bot.store.get(1)
    assert order['currency'] == 'USD'
    assert order['variant'] == 'White/White'
    assert order['size'] == 'US 9'
    assert order['delivery_fee'] is None              # blank fee is NOT 0
    assert order['total'] == 115.0

    # Owner notification, daily summary, and tracking all format in USD + TBD
    notif = owner_notification(order)
    assert '$115.00 (+ shipping TBD)' in notif and 'White/White' in notif
    assert_no_mad(notif)

    summary_day = bot.handle(OWNER, 'resume')
    assert '$115.00' in summary_day
    assert_no_mad(summary_day)

    bot.handle('u_track', 'track my order')
    bot.handle('u_track', 'Alex Morgan')
    track_reply = bot.handle('u_track', '14155550199')
    assert '$115.00' in track_reply and 'TBD' in track_reply
    assert_no_mad(track_reply)


def test_delivery_reply_never_claims_free_for_blank_zones(tmp_path):
    bot = make_nexora_bot(tmp_path)
    reply = bot.handle('u3', 'what are the delivery fees?')
    assert 'Domestic' in reply and 'International' in reply and 'TBD' in reply
    assert '$0.00' not in reply and 'free' not in reply.lower()
    assert_no_mad(reply)


def test_numeric_usd_delivery_fee_and_decimal_total_calculation(tmp_path):
    shop = copy.deepcopy(load_shop())
    shop['delivery']['Domestic'] = 5.99
    shop['delivery']['International'] = 19.50
    shop['delivery']['other'] = 24.00
    bot = make_nexora_bot(tmp_path, shop=shop)

    # Pre-filled variant skips variant prompt
    ask_qty = bot.handle('u4', 'I want to buy Anker Nano Black')
    assert 'How many' in ask_qty
    bot.handle('u4', '2')
    bot.handle('u4', 'Sara Lee')
    bot.handle('u4', '14155550122')
    summary = bot.handle('u4', 'Domestic')
    # 2 * 49.99 + 5.99 = 105.97 (exact to 2 decimals)
    assert '$105.97' in summary and '$5.99' in summary
    assert_no_mad(summary)

    bot.handle('u4', 'yes')
    order = bot.store.get(1)
    assert order['delivery_fee'] == 5.99
    assert order['total'] == 105.97
    assert order['currency'] == 'USD'
    assert order['variant'] == 'Black'


def test_single_variant_product_auto_selects_without_prompting(tmp_path):
    bot = make_nexora_bot(tmp_path)
    r = bot.handle('u5', 'I want to buy Casio F-91W-1')
    assert 'How many' in r                            # skipped variant & size
    bot.handle('u5', '1')
    bot.handle('u5', 'Omar Ali')
    bot.handle('u5', '14155550133')
    bot.handle('u5', 'Domestic')
    bot.handle('u5', 'yes')
    assert bot.store.get(1)['variant'] == 'Black Resin'


# --- Google Sheets NEXORA schema read/write & session persistence ---

def _nexora_spreadsheet():
    ss = FakeSpreadsheet()
    ss.tabs['Shop'] = FakeWorksheet('Shop', [
        ['name', 'tagline', 'whatsapp', 'hours', 'payment', 'returns', 'delay', 'currency'],
        ['NEXORA Market', 'Everyday. Better.', '+212642873685', '', '', '', '', 'USD'],
    ])
    ss.tabs['Products'] = FakeWorksheet('Products', [
        ['id', 'name', 'brand', 'category', 'model', 'price', 'variants', 'sizes', 'keywords', 'active', 'source_url', 'price_verified_at'],
        ['jbl-clip-5', 'JBL Clip 5 Portable Bluetooth Speaker', 'JBL', 'Electronics', 'CLIP-5', '79,95', 'Black | Blue | Red', '', 'jbl,clip 5,speaker', 'yes', 'https://www.jbl.com/CLIP-5.html', '2026-12-05'],
        ['nike-af1-07', "Nike Air Force 1 '07", 'Nike', 'Sneakers', 'CW2288', '115.00', 'White/White | Black/Black', 'US 8/US 9/US 10', 'nike,af1,air force', 'yes', 'https://www.nike.com/t/air-force-1-07-mens-shoes-jBrhbr/CW2288-111', '2026-12-05'],
    ])
    ss.tabs['Delivery'] = FakeWorksheet('Delivery', [
        ['city', 'fee'],
        ['Domestic', ''],
        ['International', ''],
        ['other', ''],
    ])
    ss.tabs['Orders'] = FakeWorksheet('Orders', [ORDER_COLS])
    ss.tabs['Sessions'] = FakeWorksheet('Sessions', [SESSION_COLS])
    return ss


def test_gsheets_reads_nexora_schema_decimal_prices_and_blank_fees():
    ss = _nexora_spreadsheet()
    store = GSheetsStore(spreadsheet=ss)
    shop = store.load_shop()

    assert shop['shop']['name'] == 'NEXORA Market'
    assert shop['shop']['tagline'] == 'Everyday. Better.'
    assert shop['shop']['currency'] == 'USD'
    # French comma decimal '79,95' parsed cleanly to 79.95
    assert shop['products'][0]['price'] == 79.95
    assert shop['products'][0]['category'] == 'Electronics'
    assert shop['products'][0]['model'] == 'CLIP-5'
    assert shop['products'][0]['variants'] == ['Black', 'Blue', 'Red']
    # Pipe delimiter preserves 'White/White' colorway
    assert shop['products'][1]['variants'] == ['White/White', 'Black/Black']
    assert shop['products'][1]['sizes'] == ['US 8', 'US 9', 'US 10']
    # Blank fees stay None (NOT 0, NOT 40)
    assert shop['delivery']['Domestic'] is None
    assert shop['delivery']['International'] is None
    assert shop['delivery']['other'] is None
    assert 'autre' not in shop['delivery']


def test_gsheets_order_and_session_persistence_with_variants_and_usd():
    ss = _nexora_spreadsheet()
    clock = FakeClock()

    bot1 = Bot(store=GSheetsStore(spreadsheet=ss, clock=clock), owner_phone=OWNER)
    bot1.handle('u_gs', 'I want to buy Nike Air Force 1')
    bot1.handle('u_gs', 'White/White')
    bot1.handle('u_gs', 'US 9')
    bot1.handle('u_gs', '1')

    # Simulated cold restart mid-order
    clock.advance(300)
    bot2 = Bot(store=GSheetsStore(spreadsheet=ss, clock=clock), owner_phone=OWNER)
    bot2.handle('u_gs', 'Dana Kim')
    bot2.handle('u_gs', '14155550199')
    summary = bot2.handle('u_gs', 'Domestic')
    assert '$115.00' in summary and 'White/White' in summary and 'US 9' in summary
    assert_no_mad(summary)

    done = bot2.handle('u_gs', 'yes')
    assert '#1' in done

    saved = bot2.store.get(1)
    assert saved['currency'] == 'USD'
    assert saved['variant'] == 'White/White'
    assert saved['size'] == 'US 9'
    assert saved['delivery_fee'] is None
    assert saved['total'] == 115.0
    # Verify raw cell in Orders tab for delivery_fee is blank '' (not 'None' or '0')
    fee_idx = ORDER_COLS.index('delivery_fee')
    assert ss.tabs['Orders'].rows[1][fee_idx] == ''


# --- LLM prompt USD consistency ---

def test_llm_answer_prompt_uses_usd_and_nexora_metadata(monkeypatch):
    import app.llm as L
    monkeypatch.setenv('LLM_PROVIDER', 'groq')
    seen = {}
    def fake_chat(system, text, history=None):
        seen['system'] = system
        return 'Sony WF-C510 is $69.99.'
    monkeypatch.setattr(L, '_groq_chat', fake_chat)

    L.answer('Tell me about Sony earbuds', load_shop())
    prompt = seen['system']
    assert 'NEXORA Market' in prompt and 'Everyday. Better.' in prompt
    assert 'currency: USD' in prompt
    assert '$69.99' in prompt and 'category: Electronics' in prompt and 'model: WF-C510' in prompt
    assert 'TBD (confirm with team)' in prompt
    assert_no_mad(prompt)
