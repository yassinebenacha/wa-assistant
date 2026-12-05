"""Order numbers survive restarts and owner status commands never hit the
wrong customer when an order number is missing or duplicated."""
import json
import pytest
from app.handler import Bot, DEMO_DATA_PATH, load_shop
from app.store import DuplicateOrderError, LocalJSONStore, StoreError

OWNER = '212696545641'


def place_casquette(bot, wa, name='Karim Test', phone='0612345678', city='casa'):
    bot.handle(wa, 'bghit nchri casquette')
    bot.handle(wa, '1')
    bot.handle(wa, name)
    bot.handle(wa, phone)
    bot.handle(wa, city)
    return bot.handle(wa, 'wakha')


def test_order_numbers_survive_restart(tmp_path):
    store_path = str(tmp_path / 'orders.json')

    bot1 = Bot(shop=load_shop(DEMO_DATA_PATH), store=LocalJSONStore(store_path), owner_phone=OWNER)
    r1 = place_casquette(bot1, '212600000001', name='Karim One', phone='0611111111')
    assert '#1' in r1

    # Simulated restart: fresh Bot and fresh LocalJSONStore reading the same file
    bot2 = Bot(shop=load_shop(DEMO_DATA_PATH), store=LocalJSONStore(store_path), owner_phone=OWNER)
    r2 = place_casquette(bot2, '212600000002', name='Karim Two', phone='0622222222')
    assert '#2' in r2

    orders = LocalJSONStore(store_path).today()
    ids = [o['order_id'] for o in orders]
    assert len(ids) == 2 and len(set(ids)) == 2
    assert ids == [1, 2]
    assert 'NOUVELLE COMMANDE #2' in bot2.outbox.messages[-1][1]


def test_concurrent_orders_get_distinct_ids(tmp_path):
    store_path = str(tmp_path / 'orders.json')
    bot = Bot(shop=load_shop(DEMO_DATA_PATH), store=LocalJSONStore(store_path), owner_phone=OWNER)

    # Both customers start before either confirms
    for wa, name, phone in (('c1', 'Ali One', '0611111111'), ('c2', 'Ali Two', '0622222222')):
        bot.handle(wa, 'bghit nchri casquette')
        bot.handle(wa, '1')
        bot.handle(wa, name)
        bot.handle(wa, phone)
        bot.handle(wa, 'casa')

    r1 = bot.handle('c1', 'wakha')
    r2 = bot.handle('c2', 'wakha')
    assert '#1' in r1 and '#2' in r2
    assert [o['order_id'] for o in bot.store.today()] == [1, 2]


def test_legacy_store_without_last_order_id_continues_from_max(tmp_path):
    p = tmp_path / 'orders.json'
    p.write_text(json.dumps({'orders': [{'order_id': 7, 'product': 'Casquette', 'phone': '0612345678', 'status': 'NEW'}]}), encoding='utf-8')
    bot = Bot(shop=load_shop(DEMO_DATA_PATH), store=LocalJSONStore(str(p)), owner_phone=OWNER)
    r = place_casquette(bot, '212600000003')
    assert '#8' in r


@pytest.mark.parametrize('content', [
    '',                                               # empty 0-byte file
    '   \n',                                          # whitespace-only file
    '{not valid json',                                # corrupt JSON
    '{}',                                             # missing orders list
    '{"orders": "oops"}',                             # wrong type
    '{"orders": [{"product": "Casquette"}]}',         # existing order missing order_id
])
def test_empty_or_corrupt_store_never_falls_back_to_1(tmp_path, content):
    p = tmp_path / 'orders.json'
    p.write_text(content, encoding='utf-8')
    store = LocalJSONStore(str(p))
    with pytest.raises(StoreError):
        store.next_order_id()
    bot = Bot(shop=load_shop(DEMO_DATA_PATH), store=store, owner_phone=OWNER)
    bot.handle('c1', 'bghit nchri casquette')
    bot.handle('c1', '1')
    bot.handle('c1', 'Karim Test')
    bot.handle('c1', '0612345678')
    bot.handle('c1', 'casa')
    with pytest.raises(StoreError):
        bot.handle('c1', 'wakha')
    assert bot.outbox.messages == []                  # no fake owner notification


def test_unreadable_store_never_falls_back_to_1(tmp_path):
    p = tmp_path / 'orders.json'
    store = LocalJSONStore(str(p))
    p.unlink()                                        # file disappeared / unreadable
    with pytest.raises(StoreError):
        store.next_order_id()
    with pytest.raises(StoreError):
        store.create({'product': 'Casquette', 'status': 'NEW'})


def test_owner_status_missing_order_never_messages_customer(tmp_path):
    bot = Bot(shop=load_shop(DEMO_DATA_PATH), store=LocalJSONStore(str(tmp_path / 'orders.json')), owner_phone=OWNER)
    place_casquette(bot, 'c1', phone='0611111111')
    bot.outbox.messages.clear()

    reply = bot.handle(OWNER, 'status #99 SHIPPED')
    assert 'Erreur' in reply and '#99' in reply
    assert bot.outbox.messages == []


def test_owner_status_duplicate_order_id_errors_and_never_messages_customer(tmp_path):
    p = tmp_path / 'orders.json'
    p.write_text(json.dumps({'orders': [
        {'order_id': 1, 'product': 'Casquette', 'phone': '0611111111', 'status': 'NEW'},
        {'order_id': 1, 'product': 'Jean slim', 'phone': '0622222222', 'status': 'NEW'},
    ]}), encoding='utf-8')
    store = LocalJSONStore(str(p))
    with pytest.raises(DuplicateOrderError):
        store.update_status(1, 'SHIPPED')

    bot = Bot(shop=load_shop(DEMO_DATA_PATH), store=store, owner_phone=OWNER)
    reply = bot.handle(OWNER, 'status #1 SHIPPED')
    assert 'Erreur' in reply and '2' in reply and '#1' in reply
    assert bot.outbox.messages == []                  # neither customer messaged
    # Neither duplicate order was modified
    reloaded = json.loads(p.read_text(encoding='utf-8'))['orders']
    assert [o['status'] for o in reloaded] == ['NEW', 'NEW']
