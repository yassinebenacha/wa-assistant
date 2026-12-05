"""Step 3 offline tests: store, tracking flow, owner commands, notifications,
daily summary, idempotency, rate limiting."""
import os, sys, tempfile
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from app.handler import Bot, DEMO_DATA_PATH, load_shop
from app.store import LocalJSONStore

def make_bot(owner='212611111111'):
    tmp = tempfile.mkdtemp()
    store = LocalJSONStore(os.path.join(tmp, 'orders.json'))
    return Bot(shop=load_shop(DEMO_DATA_PATH), store=store, owner_phone=owner)

def place_order(bot, wa='c1', name='Yassine', phone='0612345678', city='Casablanca'):
    bot.handle(wa, 'bghit nchri had jeans')
    bot.handle(wa, '32')
    bot.handle(wa, '2')
    bot.handle(wa, name)
    bot.handle(wa, phone)
    bot.handle(wa, city)
    return bot.handle(wa, 'oui')

def test_order_persisted_and_owner_notified():
    bot = make_bot()
    r = place_order(bot)
    assert '#1' in r
    order = bot.store.get(1)
    assert order['status'] == 'NEW' and order['total'] == 418
    assert bot.outbox.messages[0][0] == '212611111111'
    assert 'NOUVELLE COMMANDE #1' in bot.outbox.messages[0][1]

def test_tracking_flow_finds_order():
    bot = make_bot()
    place_order(bot)
    r = bot.handle('c9', 'fin wslat commande dyali')
    r = bot.handle('c9', 'Yassine')
    r = bot.handle('c9', '0612345678')
    assert '#1' in r and 'jdida' in r

def test_tracking_flow_no_match():
    bot = make_bot()
    bot.handle('c9', 'ma commande')
    bot.handle('c9', 'Personne')
    r = bot.handle('c9', '0600000000')
    assert '7ta commande' in r or 'Aucune commande' in r

def test_owner_status_change_notifies_customer():
    bot = make_bot()
    place_order(bot)
    r = bot.handle('212611111111', 'status #1 SHIPPED')
    assert 'SHIPPED' in r
    assert bot.store.get(1)['status'] == 'SHIPPED'
    to, text = bot.outbox.messages[-1]
    assert to == '0612345678' and 'expediee' in text

def test_non_owner_cannot_change_status():
    bot = make_bot()
    place_order(bot)
    bot.handle('c1', 'status #1 SHIPPED')  # same customer number, not owner
    assert bot.store.get(1)['status'] == 'NEW'

def test_daily_summary_for_owner():
    bot = make_bot()
    place_order(bot)
    r = bot.handle('212611111111', 'resume')
    assert '1 commandes' in r and '418' in r

def test_idempotent_message_ids():
    bot = make_bot()
    r1 = bot.handle('c1', 'salam', message_id='wamid.1')
    r2 = bot.handle('c1', 'salam', message_id='wamid.1')
    assert r1 is not None and r2 is None

def test_rate_limit():
    bot = make_bot()
    replies = [bot.handle('spammer', 'salam') for _ in range(25)]
    assert replies[-1] is None and sum(r is not None for r in replies) == 20

def test_send_payload_shape(monkeypatch):
    import app.whatsapp as w
    calls = {}
    class FakeResp:
        status_code = 200
        text = '{}'
        def raise_for_status(self): pass
        def json(self): return {'messages': [{'id': 'wamid.x'}]}
    def fake_post(url, headers=None, json=None, timeout=None):
        calls['url'] = url; calls['headers'] = headers; calls['json'] = json
        return FakeResp()
    monkeypatch.setattr(w.requests, 'post', fake_post)
    w.send_text('212600000000', 'salam', phone_id='123', token='tok')
    assert calls['url'] == 'https://graph.facebook.com/v22.0/123/messages'
    assert calls['headers']['Authorization'] == 'Bearer tok'
    assert calls['json']['to'] == '212600000000'
    assert calls['json']['text']['body'] == 'salam'
