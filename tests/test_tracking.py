"""Order tracking replies work in every supported language without crashes
or unresolved template placeholders."""
import pytest
from app.handler import Bot, DEMO_DATA_PATH, load_shop
from app.store import LocalJSONStore

TRACK_CASES = [
    ('dz', 'fin wslat commande dyali'),
    ('ar', 'فين وصلات الطلبية ديالي؟'),
    ('fr', 'où est ma commande ?'),
    ('en', 'track my order'),
]


def make_bot_with_order(tmp_path):
    bot = Bot(shop=load_shop(DEMO_DATA_PATH), store=LocalJSONStore(str(tmp_path / 'orders.json')))
    bot.handle('buyer1', 'bghit nchri casquette')
    bot.handle('buyer1', '1')
    bot.handle('buyer1', 'Karim Test')
    bot.handle('buyer1', '0612345678')
    bot.handle('buyer1', 'casa')
    bot.handle('buyer1', 'wakha')
    return bot


@pytest.mark.parametrize('lang,trigger', TRACK_CASES)
def test_tracking_found_in_all_languages(tmp_path, lang, trigger):
    bot = make_bot_with_order(tmp_path)
    wa = 'tracker_' + lang
    ask_name = bot.handle(wa, trigger)
    assert ask_name and '{' not in ask_name and '}' not in ask_name
    ask_phone = bot.handle(wa, 'Karim Test')
    assert ask_phone and '{' not in ask_phone and '}' not in ask_phone
    reply = bot.handle(wa, '0612345678')
    assert isinstance(reply, str) and reply.strip()
    assert '{' not in reply and '}' not in reply
    assert '#1' in reply and 'Casquette' in reply


@pytest.mark.parametrize('lang,trigger', TRACK_CASES)
def test_tracking_not_found_in_all_languages(tmp_path, lang, trigger):
    bot = make_bot_with_order(tmp_path)
    wa = 'missing_' + lang
    bot.handle(wa, trigger)
    bot.handle(wa, 'Nobody Here')
    reply = bot.handle(wa, '0600000000')
    assert isinstance(reply, str) and reply.strip()
    assert '{' not in reply and '}' not in reply
