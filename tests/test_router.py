"""Step 2 test harness: 20+ Darija / Arabic / French / mixed messages.
Rules router + order state machine over fake clothes-shop data. No LLM, no network."""
import os, sys, tempfile
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from app.handler import Bot, DEMO_DATA_PATH, load_shop
from app.store import LocalJSONStore
from app.router import detect_intent, detect_lang

_orig_bot = Bot

def Bot():  # isolated temp store + legacy MAD demo_shop.json fixture per test
    tmp = tempfile.mkdtemp()
    return _orig_bot(shop=load_shop(DEMO_DATA_PATH), store=LocalJSONStore(os.path.join(tmp, 'orders.json')))

CASES = [
    # (text, expected_intent, expected_lang)
    # --- Arabic script (Darija) ---
    ("السلام عليكم", 'greeting', 'ar'),
    ("شحال ثمن هاد البولو؟", 'price', 'ar'),
    ("واش كاين التوصيل للدار البيضاء؟", 'delivery', 'ar'),
    ("بغيت نشري جينز", 'order', 'ar'),
    ("فين وصلات الطلبية ديالي؟", 'track', 'ar'),
    ("بغيت نهضر مع بنادم", 'human', 'ar'),
    ("شكرا بزاف", 'thanks', 'ar'),
    ("شنو كاين ف الكاطالوغ؟", 'catalog', 'ar'),
    # --- Arabizi (Darija latin) ---
    ("salam, chno kayn f catalogue?", 'catalog', 'dz'),
    ("chhal taman dial pull?", 'price', 'dz'),
    ("bghit nchri had jeans", 'order', 'dz'),
    ("wach katlivrw l marrakech?", 'delivery', 'dz'),
    ("fin wslat commande dyali", 'track', 'dz'),
    ("bghit nhder m3a bnadem", 'human', 'dz'),
    ("chokran bzaf", 'thanks', 'dz'),
    ("mabghitch, saliha", 'cancel', 'dz'),
    # --- French ---
    ("bonjour, c'est combien le jean ?", 'price', 'fr'),
    ("je veux commander un t-shirt", 'order', 'fr'),
    ("vous livrez à Rabat ?", 'delivery', 'fr'),
    ("où est ma commande ?", 'track', 'fr'),
    ("je veux parler à un humain", 'human', 'fr'),
    ("merci beaucoup", 'thanks', 'fr'),
    ("je veux annuler ma commande", 'cancel', 'fr'),
    ("vous avez quoi comme produits ?", 'catalog', 'fr'),
    # --- Mixed ---
    ("salam, combien coûte le pull ?", 'price', 'dz'),  # Darija-first: mixed messages answer in Darija
    ("bghit ncommandi, c'est possible la livraison?", 'delivery', 'dz'),
]

@pytest.mark.parametrize("text,intent,lang", CASES)
def test_intent_and_lang(text, intent, lang):
    assert detect_intent(text) == intent
    assert detect_lang(text) == lang

def test_fallback():
    assert detect_intent("zzz blorp qux") == 'fallback'
    bot = Bot()
    r = bot.handle('wa1', 'zzz blorp qux')
    assert 'fhemtch' in r or 'compris' in r or 'فهمتش' in r

def test_greeting_reply_mentions_shop():
    bot = Bot()
    assert 'Bot Shop' in bot.handle('wa1', 'السلام عليكم')

def test_price_reply_has_price():
    bot = Bot()
    r = bot.handle('wa1', 'chhal taman dial pull?')
    assert '149' in r and 'Pull' in r

def test_catalog_lists_products():
    bot = Bot()
    r = bot.handle('wa1', 'chno kayn f catalogue?')
    assert 'Jean slim' in r and 'Baskets' in r

def test_delivery_lists_fees():
    bot = Bot()
    r = bot.handle('wa1', 'vous livrez à Rabat ?')
    assert 'Rabat' in r and '25' in r

def test_order_flow_arabizi_end_to_end():
    bot = Bot()
    r = bot.handle('c1', 'bghit nchri had jeans')
    assert 'l9yas' in r or 'taille' in r.lower() or 'المقاس' in r
    r = bot.handle('c1', '32')
    r = bot.handle('c1', '2')
    r = bot.handle('c1', 'Yassine Ben Acha')
    r = bot.handle('c1', '0612345678')
    r = bot.handle('c1', 'Casablanca')
    assert 'Total' in r and '418' in r  # 2*199 + 20
    r = bot.handle('c1', 'oui')
    assert '#1' in r
    o = bot.store.get(1)
    assert o is not None
    assert o['product_id'] == 'jeans' and o['qty'] == 2 and o['city'] == 'Casablanca'
    assert o['total'] == 418 and o['status'] == 'NEW'

def test_order_flow_french_end_to_end():
    bot = Bot()
    r = bot.handle('c2', 'je veux commander un t-shirt')
    r = bot.handle('c2', 'M')
    r = bot.handle('c2', '1')
    r = bot.handle('c2', 'Salma')
    r = bot.handle('c2', '0698765432')
    r = bot.handle('c2', 'Rabat')
    assert '104' in r  # 79 + 25
    r = bot.handle('c2', 'oui')
    assert '#1' in r

def test_order_flow_arabic_script_with_cancel():
    bot = Bot()
    r = bot.handle('c3', 'بغيت نشري جينز')
    assert 'المقاس' in r
    r = bot.handle('c3', 'إلغاء')
    assert 'تإلغات' in r or 'إلغا' in r
    assert 'c3' not in bot.sessions and bot.store.get(1) is None

def test_order_flow_bad_size_then_good():
    bot = Bot()
    bot.handle('c4', 'bghit nchri had jeans')
    r = bot.handle('c4', '99')
    assert 'ma kaynch' in r or 'n\'existe pas' in r or 'ما كاينش' in r
    r = bot.handle('c4', '30')
    assert 'wa7ed' in r or 'exemplaires' in r or 'واحد' in r

def test_order_flow_bad_phone():
    bot = Bot()
    bot.handle('c5', 'bghit nchri pull')
    bot.handle('c5', 'L')
    bot.handle('c5', '1')
    bot.handle('c5', 'Omar')
    r = bot.handle('c5', '123')
    assert 'invalide' in r or 's7i7ch' in r or 'صحيح' in r

def test_product_without_size_skips_size_step():
    bot = Bot()
    r = bot.handle('c6', 'bghit nchri hijab')
    assert 'wa7ed' in r or 'exemplaires' in r or 'واحد' in r  # asks qty directly
