"""Offline tests for GSheetsStore: catalogue caching + fallback, order IDs
across restarts, owner status guards, session hydration + TTL expiration +
lazy pruning, and Bot integration. Zero network calls."""
import re
import pytest
from app.handler import Bot
from app.store import (
    DuplicateOrderError,
    GSheetsStore,
    LocalJSONStore,
    ORDER_COLS,
    SESSION_COLS,
    StoreError,
    store_from_env,
)

OWNER = '212696545641'


class WorksheetNotFound(Exception):
    pass


def _a1_to_rc(cell):
    m = re.fullmatch(r'([A-Z]+)(\d+)', cell.strip())
    assert m, 'bad A1 cell: ' + cell
    col = 0
    for ch in m.group(1):
        col = col * 26 + (ord(ch) - ord('A') + 1)
    return int(m.group(2)), col


class FakeWorksheet:
    def __init__(self, title, rows=None):
        self.title = title
        self.rows = [list(r) for r in (rows or [])]
        self.calls = []
        self.fail_on = set()

    def _check(self, op):
        self.calls.append(op)
        if op in self.fail_on:
            raise RuntimeError('simulated Google API failure on ' + op)

    def get_all_values(self):
        self._check('get_all_values')
        return [[str(c) for c in r] for r in self.rows]

    def row_values(self, row_num):
        self._check('row_values')
        if 1 <= row_num <= len(self.rows):
            return [str(c) for c in self.rows[row_num - 1]]
        return []

    def col_values(self, col_num):
        self._check('col_values')
        out = [str(r[col_num - 1]) if len(r) >= col_num else '' for r in self.rows]
        while out and out[-1] == '':
            out.pop()
        return out

    def append_row(self, values, value_input_option='RAW'):
        self._check('append_row')
        self.rows.append([str(v) for v in values])
        row_num = len(self.rows)
        return {'updates': {'updatedRange': '%s!A%d:Z%d' % (self.title, row_num, row_num)}}

    def update(self, rng, values, value_input_option='RAW'):
        self._check('update')
        start = rng.split(':', 1)[0]
        r0, c0 = _a1_to_rc(start)
        for dr, row in enumerate(values):
            r = r0 + dr
            while len(self.rows) < r:
                self.rows.append([])
            for dc, val in enumerate(row):
                c = c0 + dc
                while len(self.rows[r - 1]) < c:
                    self.rows[r - 1].append('')
                self.rows[r - 1][c - 1] = str(val)

    def batch_update(self, data, value_input_option='RAW'):
        self._check('batch_update')
        for item in data:
            self.update(item['range'], item['values'], value_input_option=value_input_option)

    def delete_rows(self, row_num):
        self._check('delete_rows')
        del self.rows[row_num - 1]


class FakeSpreadsheet:
    def __init__(self, include_sessions=True):
        self.tabs = {
            'Shop': FakeWorksheet('Shop', [
                ['name', 'whatsapp', 'hours', 'payment', 'returns', 'delay', 'currency'],
                ['Bot Shop', '+212642873685', '9h-20h', 'COD', 'Echange 7j', '24-72h', 'MAD'],
            ]),
            'Products': FakeWorksheet('Products', [
                ['id', 'name', 'brand', 'price', 'sizes', 'keywords', 'active'],
                ['tshirt', 'T-shirt basique', '', '79', 'S/M/L/XL', 'tshirt,t-shirt,تيشيرت', 'yes'],
                ['casquette', 'Casquette', 'ShopBrand', '69', '', 'casquette,cap,كاسكيطة', 'yes'],
                ['hidden', 'Old Item', '', '99', 'M', 'old', 'no'],
            ]),
            'Delivery': FakeWorksheet('Delivery', [
                ['city', 'fee'],
                ['Casablanca', '20'],
                ['Rabat', '25'],
                ['autre', '40'],
            ]),
            'Orders': FakeWorksheet('Orders', [ORDER_COLS]),
        }
        if include_sessions:
            self.tabs['Sessions'] = FakeWorksheet('Sessions', [SESSION_COLS])
        self.batch_get_calls = 0
        self.fail_batch_get = False

    def worksheet(self, name):
        if name not in self.tabs:
            raise WorksheetNotFound(name)
        return self.tabs[name]

    def add_worksheet(self, title, rows=100, cols=10):
        ws = FakeWorksheet(title)
        self.tabs[title] = ws
        return ws

    def values_batch_get(self, ranges):
        self.batch_get_calls += 1
        if self.fail_batch_get:
            raise RuntimeError('simulated Sheets outage')
        out = []
        for rng in ranges:
            tab = rng.split('!', 1)[0]
            ws = self.worksheet(tab)
            out.append({'values': ws.get_all_values()})
        return {'valueRanges': out}


class FakeClock:
    def __init__(self, t=1_700_000_000.0):
        self.t = float(t)

    def __call__(self):
        return self.t

    def advance(self, seconds):
        self.t += seconds


# --- configuration & factory ---

def test_gsheets_requires_creds_and_sheet_id():
    with pytest.raises(ValueError):
        GSheetsStore('', '')
    with pytest.raises(ValueError):
        GSheetsStore('{}', '')


def test_store_from_env_defaults_to_local_json(tmp_path, monkeypatch):
    monkeypatch.delenv('GOOGLE_CREDS_JSON', raising=False)
    monkeypatch.delenv('SHEET_ID', raising=False)
    store = store_from_env(str(tmp_path / 'orders.json'))
    assert isinstance(store, LocalJSONStore)


# --- catalogue caching & reload ---

def test_catalogue_cached_for_60s_and_fallback_on_api_error():
    ss = FakeSpreadsheet()
    clock = FakeClock()
    store = GSheetsStore(spreadsheet=ss, cache_ttl=60, clock=clock)

    shop1 = store.load_shop()
    assert shop1['shop']['name'] == 'Bot Shop'
    assert shop1['delivery']['Casablanca'] == 20 and shop1['delivery']['delay'] == '24-72h'
    ids = [p['id'] for p in shop1['products']]
    assert ids == ['tshirt', 'casquette']       # inactive product skipped
    assert shop1['products'][1]['brand'] == 'ShopBrand'
    assert ss.batch_get_calls == 1

    # Within 60s -> served from cache (no extra API read)
    clock.advance(30)
    assert store.load_shop() is shop1
    assert ss.batch_get_calls == 1

    # Past 60s, but Google API fails -> serves last good cache instead of crashing
    clock.advance(40)
    ss.fail_batch_get = True
    assert store.load_shop() is shop1
    assert ss.batch_get_calls == 2

    # API recovers -> refreshed price visible
    ss.fail_batch_get = False
    ss.tabs['Products'].rows[1][3] = '89'       # tshirt price 79 -> 89
    shop2 = store.load_shop()
    assert shop2['products'][0]['price'] == 89


def test_owner_reload_forces_catalogue_refresh():
    ss = FakeSpreadsheet()
    clock = FakeClock()
    store = GSheetsStore(spreadsheet=ss, cache_ttl=60, clock=clock)
    bot = Bot(store=store, owner_phone=OWNER)

    assert '79 DH' in bot.handle('c1', 'chhal tshirt?')
    ss.tabs['Products'].rows[1][3] = '95'       # owner edited price in Sheet

    # Still cached until owner sends reload
    assert '79 DH' in bot.handle('c1', 'chhal tshirt?')
    r = bot.handle(OWNER, 'reload')
    assert '2 produits' in r
    assert '95 DH' in bot.handle('c1', 'chhal tshirt?')


# --- orders & restart survival ---

def _order_casquette(bot, wa, name='Karim Test', phone='0612345678'):
    bot.handle(wa, 'bghit nchri casquette')
    bot.handle(wa, '1')
    bot.handle(wa, name)
    bot.handle(wa, phone)
    bot.handle(wa, 'casa')
    return bot.handle(wa, 'wakha')


def test_orders_survive_restart_and_never_fallback_on_error():
    ss = FakeSpreadsheet()
    clock = FakeClock()

    bot1 = Bot(store=GSheetsStore(spreadsheet=ss, clock=clock), owner_phone=OWNER)
    r1 = _order_casquette(bot1, '2126001', name='Ali One', phone='0611111111')
    assert '#1' in r1

    # Fresh Bot + fresh GSheetsStore on the same spreadsheet (simulated Render restart)
    bot2 = Bot(store=GSheetsStore(spreadsheet=ss, clock=clock), owner_phone=OWNER)
    r2 = _order_casquette(bot2, '2126002', name='Ali Two', phone='0622222222')
    assert '#2' in r2
    assert [o['order_id'] for o in bot2.store.today()] == [1, 2]
    assert bot2.store.get(2)['brand'] == 'ShopBrand'
    assert bot2.store.get(2)['lang'] == 'dz'

    # Corrupt order_id or API failure must raise StoreError, never fall back to #1
    ss.tabs['Orders'].rows.append(['not-a-number'] + [''] * (len(ORDER_COLS) - 1))
    with pytest.raises(StoreError):
        bot2.store.next_order_id()

    ss.tabs['Orders'].rows.pop()
    ss.tabs['Orders'].fail_on.add('col_values')
    with pytest.raises(StoreError):
        bot2.store.create({'product': 'Casquette', 'status': 'NEW'})


def test_gsheets_owner_status_guards_missing_and_duplicate():
    ss = FakeSpreadsheet()
    store = GSheetsStore(spreadsheet=ss)
    bot = Bot(store=store, owner_phone=OWNER)
    _order_casquette(bot, '2126001', phone='0611111111')
    bot.outbox.messages.clear()

    # Valid update notifies customer
    r = bot.handle(OWNER, 'status #1 SHIPPED')
    assert 'SHIPPED' in r
    assert store.get(1)['status'] == 'SHIPPED'
    assert len(bot.outbox.messages) == 1
    bot.outbox.messages.clear()

    # Missing order -> error, 0 customer messages
    r = bot.handle(OWNER, 'status #99 SHIPPED')
    assert 'Erreur' in r and '#99' in r
    assert bot.outbox.messages == []

    # Duplicate #1 in Sheet -> DuplicateOrderError guarded, 0 customer messages
    ss.tabs['Orders'].rows.append(list(ss.tabs['Orders'].rows[1]))
    with pytest.raises(DuplicateOrderError):
        store.update_status(1, 'DELIVERED')
    r = bot.handle(OWNER, 'status #1 DELIVERED')
    assert 'Erreur' in r and '2' in r and bot.outbox.messages == []


# --- sessions: cold restart, TTL expiration, row reuse & lazy prune ---

def test_midorder_survives_cold_restart_via_sessions_tab():
    ss = FakeSpreadsheet(include_sessions=False)  # auto-creates Sessions tab
    clock = FakeClock()

    bot1 = Bot(store=GSheetsStore(spreadsheet=ss, clock=clock), owner_phone=OWNER)
    bot1.handle('212655', 'bghit nchri tshirt taille XL')
    r = bot1.handle('212655', '2')
    assert 'smitek' in r

    # Process restarts mid-order (brand new Bot + GSheetsStore)
    clock.advance(600)                            # 10 min (< 30 min flow TTL)
    bot2 = Bot(store=GSheetsStore(spreadsheet=ss, clock=clock), owner_phone=OWNER)
    assert 'nmero' in bot2.handle('212655', 'Yassine Test').lower()
    assert 'mdina' in bot2.handle('212655', '0612345678').lower()
    summary = bot2.handle('212655', 'casa')
    assert '2 x T-shirt basique (XL)' in summary and '178' in summary  # 2*79 + 20
    done = bot2.handle('212655', 'wakha')
    assert '#1' in done

    # Session row was cleared on completion and reused by next customer
    assert ss.tabs['Sessions'].rows[1][0] == ''
    bot2.handle('212666', 'bghit nchri casquette')
    assert ss.tabs['Sessions'].rows[1][0] == '212666'
    assert len(ss.tabs['Sessions'].rows) == 2     # reused row 2, no bloat


def test_session_flow_expires_after_30m_and_context_after_2h():
    ss = FakeSpreadsheet()
    clock = FakeClock()

    bot1 = Bot(store=GSheetsStore(spreadsheet=ss, clock=clock))
    bot1.handle('212677', 'chhal casquette?')
    bot1.handle('212677', 'bghit nchri hada')     # active order flow + last_pid=casquette

    # 31 minutes later: flow expired (> 30m), but context (< 2h) still remembers casquette
    clock.advance(31 * 60)
    bot2 = Bot(store=GSheetsStore(spreadsheet=ss, clock=clock))
    assert '212677' not in bot2.sessions
    r = bot2.handle('212677', 'bghit nchri hada')
    assert 'wa7ed' in r                           # restarted order using remembered casquette

    # 2h + 1m later: context also expired
    clock.advance(121 * 60)
    bot3 = Bot(store=GSheetsStore(spreadsheet=ss, clock=clock))
    r = bot3.handle('212677', 'bghit nchri')
    assert 'smiya dyal produit' in r              # asks which product again


def test_lazy_session_pruning_removes_expired_rows():
    ss = FakeSpreadsheet()
    clock = FakeClock()
    store = GSheetsStore(spreadsheet=ss, clock=clock, prune_interval=3600, prune_threshold=200)

    store.save_session('old_user', {'flow': None, 'ctx': {'last_pid': 'tshirt', 'turn': 1}})
    assert len(ss.tabs['Sessions'].rows) == 2

    # Advance past both ctx_ttl (2h) and prune_interval (1h); next save triggers lazy prune
    clock.advance(3 * 3600)
    store.save_session('fresh_user', {'flow': None, 'ctx': {'last_pid': 'casquette', 'turn': 1}})

    remaining_wa = [r[0] for r in ss.tabs['Sessions'].rows[1:]]
    assert remaining_wa == ['fresh_user']


def test_greetings_do_not_write_to_sessions_tab():
    ss = FakeSpreadsheet()
    store = GSheetsStore(spreadsheet=ss)
    bot = Bot(store=store)
    bot.handle('212688', 'salam')
    bot.handle('212688', 'chokran')
    writes = [c for c in ss.tabs['Sessions'].calls if c in ('append_row', 'update')]
    assert writes == []


def test_tracking_flow_survives_cold_restart():
    ss = FakeSpreadsheet()
    clock = FakeClock()
    bot1 = Bot(store=GSheetsStore(spreadsheet=ss, clock=clock))
    _order_casquette(bot1, '2126001', name='Karim Test', phone='0612345678')

    bot1.handle('212699', 'track my order')
    bot1.handle('212699', 'Karim Test')

    # Cold restart between name and phone
    clock.advance(120)
    bot2 = Bot(store=GSheetsStore(spreadsheet=ss, clock=clock))
    reply = bot2.handle('212699', '0612345678')
    assert '#1' in reply and 'Casquette' in reply
    assert ss.tabs['Sessions'].rows[1][0] == ''   # cleared after completion

