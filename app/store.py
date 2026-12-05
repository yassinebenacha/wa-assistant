"""Order storage. LocalJSONStore is the offline backend used in tests and dev.
GSheetsStore (Step 3 live part) implements the same interface over one Google
Sheet per shop; it stays inactive until GOOGLE_CREDS_JSON + SHEET_ID are set."""
import json, logging, os, threading, time
from datetime import datetime, date, timezone

ORDER_COLS = [
    'order_id', 'created_at', 'product_id', 'product', 'brand', 'variant',
    'qty', 'size', 'name', 'phone', 'city', 'delivery_fee', 'total',
    'currency', 'status', 'lang', 'updated_at',
]
SESSION_COLS = [
    'wa_id', 'updated_at', 'flow_type', 'step', 'data_json',
    'last_pid', 'last_pid_turn', 'turn', 'expecting', 'history_json',
]
FLOW_TTL = 1800               # 30 minutes for active order/track drafts
CTX_TTL = 7200                # 2 hours for conversation context
SESSION_PRUNE_INTERVAL = 3600 # 1 hour between lazy prunes
SESSION_PRUNE_THRESHOLD = 200 # also prune when row count reaches this


def _col_letter(n):
    """1-based column index to A1 column letters (1 -> 'A', 27 -> 'AA')."""
    out = []
    while n > 0:
        n, rem = divmod(n - 1, 26)
        out.append(chr(ord('A') + rem))
    return ''.join(reversed(out))


def _iso_utc(ts):
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def _parse_ts(val):
    if not val:
        return None
    s = str(val).strip()
    if not s:
        return None
    try:
        if s.endswith('Z'):
            return datetime.strptime(s, '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=timezone.utc).timestamp()
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.timestamp()
    except ValueError:
        return None


def _parse_int(val, default=None):
    try:
        return int(float(str(val).strip()))
    except (ValueError, TypeError):
        return default


def _parse_money(val, default=None):
    """Parse a numeric money value (preserving cents) or return default when blank.
    Handles '.' or ',' decimal separators (e.g. Google Sheets fr_FR locale)."""
    if val is None or isinstance(val, bool):
        return default
    if isinstance(val, (int, float)):
        return round(float(val), 2)
    s = str(val).strip()
    if not s:
        return default
    # Strip optional currency symbols/spaces; convert comma decimal if no dot
    s = s.replace('$', '').replace('USD', '').replace('DH', '').replace('MAD', '').strip()
    if ',' in s and '.' not in s:
        s = s.replace(',', '.')
    try:
        return round(float(s), 2)
    except ValueError:
        return default


class StoreError(RuntimeError):
    """Raised when the persisted order store is empty, corrupt or unreadable."""


class DuplicateOrderError(ValueError):
    """Raised when an order_id matches more than one persisted order."""

    def __init__(self, order_id, count):
        self.order_id = order_id
        self.count = count
        super().__init__('Duplicate order_id #%s (%d matches)' % (order_id, count))


class LocalJSONStore:
    def __init__(self, path):
        self.path = path
        self._lock = threading.Lock()
        if not os.path.exists(path):
            self._write({'orders': [], 'last_order_id': 0})

    def _read(self):
        try:
            with open(self.path, encoding='utf-8') as f:
                raw = f.read()
        except OSError as exc:
            raise StoreError('Orders store unreadable: %s' % exc) from exc
        if not raw.strip():
            raise StoreError('Orders store file is empty: %s' % self.path)
        try:
            data = json.loads(raw)
        except ValueError as exc:
            raise StoreError('Orders store contains invalid JSON: %s' % exc) from exc
        if not isinstance(data, dict) or not isinstance(data.get('orders'), list):
            raise StoreError('Orders store has invalid schema: missing "orders" list')
        return data

    def _write(self, data):
        tmp_path = self.path + '.tmp'
        with open(tmp_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp_path, self.path)

    def _next_id_from_data(self, data):
        orders = data['orders']
        last_id = data.get('last_order_id', 0)
        if not isinstance(last_id, int) or isinstance(last_id, bool) or last_id < 0:
            raise StoreError('Invalid last_order_id in orders store: %r' % (last_id,))
        max_id = last_id
        for o in orders:
            if not isinstance(o, dict):
                raise StoreError('Corrupt order entry in orders store')
            oid = o.get('order_id')
            if not isinstance(oid, int) or isinstance(oid, bool) or oid < 1:
                raise StoreError('Order missing valid integer order_id: %r' % (oid,))
            if oid > max_id:
                max_id = oid
        if max_id == 0:
            logging.warning('Orders store has no previous orders; starting order numbering at #1')
        return max_id + 1

    def next_order_id(self):
        """Derive the next order number from the persisted store.
        Raises StoreError if the store file is empty, corrupt or unreadable."""
        with self._lock:
            return self._next_id_from_data(self._read())

    def create(self, order):
        with self._lock:
            data = self._read()
            next_id = self._next_id_from_data(data)
            order = dict(order)
            order['order_id'] = next_id
            order.setdefault('created_at', datetime.now().isoformat(timespec='seconds'))
            data['orders'].append(order)
            data['last_order_id'] = next_id
            self._write(data)
            return order

    def update_status(self, order_id, status):
        with self._lock:
            data = self._read()
            matches = [o for o in data['orders'] if o.get('order_id') == order_id]
            if not matches:
                return None
            if len(matches) > 1:
                raise DuplicateOrderError(order_id, len(matches))
            o = matches[0]
            o['status'] = status
            o['updated_at'] = datetime.now().isoformat(timespec='seconds')
            self._write(data)
            return o

    def find_by_phone(self, phone):
        digits = ''.join(ch for ch in phone if ch.isdigit())[-9:]
        return [o for o in self._read()['orders']
                if ''.join(ch for ch in o.get('phone', '') if ch.isdigit()).endswith(digits)]

    def get(self, order_id):
        for o in self._read()['orders']:
            if o.get('order_id') == order_id:
                return o
        return None

    def today(self):
        today = date.today().isoformat()
        return [o for o in self._read()['orders'] if o.get('created_at', '').startswith(today)]

class GSheetsStore:
    """Google Sheets backend: one Sheet per shop with tabs Shop, Products,
    Delivery, Orders, Sessions. Inactive until GOOGLE_CREDS_JSON + SHEET_ID
    are configured; mirrors LocalJSONStore and adds cached catalogue reads
    plus session persistence."""

    def __init__(self, creds_json=None, sheet_id=None, cache_ttl=60,
                 spreadsheet=None, flow_ttl=FLOW_TTL, ctx_ttl=CTX_TTL,
                 prune_interval=SESSION_PRUNE_INTERVAL,
                 prune_threshold=SESSION_PRUNE_THRESHOLD, clock=None):
        if spreadsheet is None:
            if not creds_json or not sheet_id:
                raise ValueError('GSheetsStore needs GOOGLE_CREDS_JSON and SHEET_ID')
            import gspread  # lazy: offline tests never need it
            gc = gspread.service_account_from_dict(json.loads(creds_json))
            spreadsheet = gc.open_by_key(sheet_id)
        self._ss = spreadsheet
        self._sheet_id = sheet_id or ''
        self._cache_ttl = cache_ttl
        self._flow_ttl = flow_ttl
        self._ctx_ttl = ctx_ttl
        self._prune_interval = prune_interval
        self._prune_threshold = prune_threshold
        self._clock = clock or time.time
        self._lock = threading.Lock()
        self._ws_cache = {}
        self._orders_headers = None
        self._shop_cache = None
        self._shop_cache_ts = 0.0
        self._sessions_loaded = False
        self._sessions_cache = {}     # wa_id -> (row_num, row_dict)
        self._free_session_rows = []  # blanked row numbers reusable before appending
        self._sessions_total_rows = 0
        self._last_prune = self._clock()

    def _ws(self, name, create_headers=None):
        ws = self._ws_cache.get(name)
        if ws is not None:
            return ws
        try:
            ws = self._ss.worksheet(name)
        except Exception as exc:
            if create_headers is not None and exc.__class__.__name__ in ('WorksheetNotFound', 'KeyError'):
                try:
                    ws = self._ss.add_worksheet(title=name, rows=100, cols=len(create_headers))
                    ws.append_row(list(create_headers), value_input_option='RAW')
                except Exception as exc2:
                    raise StoreError('Failed to create %s tab: %s' % (name, exc2)) from exc2
            else:
                raise StoreError('Failed to open %s tab: %s' % (name, exc)) from exc
        self._ws_cache[name] = ws
        return ws

    # --- catalogue (60s batch_get cache) ---

    def load_shop(self, force=False):
        with self._lock:
            now = self._clock()
            if not force and self._shop_cache is not None and (now - self._shop_cache_ts) < self._cache_ttl:
                return self._shop_cache
            try:
                shop = self._fetch_shop()
            except Exception as exc:
                if self._shop_cache is not None:
                    logging.warning('GSheets catalogue refresh failed (%s); serving cached catalogue', exc)
                    return self._shop_cache
                raise StoreError('Failed to load catalogue from Google Sheets: %s' % exc) from exc
            self._shop_cache = shop
            self._shop_cache_ts = now
            return shop

    def reload_shop(self):
        return self.load_shop(force=True)

    def _fetch_shop(self):
        resp = self._ss.values_batch_get(['Shop!A:Z', 'Products!A:Z', 'Delivery!A:Z'])
        ranges = resp.get('valueRanges', [])
        if len(ranges) < 3:
            raise StoreError('Incomplete catalogue response from Google Sheets')
        shop_rows = ranges[0].get('values', [])
        prod_rows = ranges[1].get('values', [])
        deliv_rows = ranges[2].get('values', [])

        shop_info = {}
        if len(shop_rows) >= 2:
            headers = [h.strip().lower() for h in shop_rows[0]]
            for h, v in zip(headers, shop_rows[1]):
                if h:
                    shop_info[h] = str(v).strip()
        if not shop_info.get('currency'):
            shop_info['currency'] = 'USD'
        else:
            shop_info['currency'] = shop_info['currency'].upper()

        delivery = {}
        if len(deliv_rows) >= 2:
            headers = [h.strip().lower() for h in deliv_rows[0]]
            c_idx = headers.index('city') if 'city' in headers else 0
            f_idx = headers.index('fee') if 'fee' in headers else 1
            for row in deliv_rows[1:]:
                if len(row) <= c_idx:
                    continue
                city = str(row[c_idx]).strip()
                if not city:
                    continue
                fee_raw = str(row[f_idx]).strip() if len(row) > f_idx else ''
                if city.lower() == 'delay':
                    delivery['delay'] = fee_raw
                else:
                    # Blank fee stays None (TBD), never treated as free (0) or invented
                    delivery[city] = _parse_money(fee_raw) if fee_raw else None
        if 'delay' not in delivery:
            delivery['delay'] = shop_info.pop('delay', '')
        else:
            shop_info.pop('delay', None)

        products = []
        if len(prod_rows) >= 2:
            headers = [h.strip().lower() for h in prod_rows[0]]
            for row in prod_rows[1:]:
                rec = {h: (str(row[i]).strip() if i < len(row) else '')
                       for i, h in enumerate(headers) if h}
                pid = rec.get('id', '')
                name = rec.get('name', '')
                if not pid or not name:
                    continue
                active = rec.get('active', 'yes').lower()
                if active in ('no', 'false', '0', 'non'):
                    continue
                price = _parse_money(rec.get('price'))
                if price is None:
                    continue
                sizes_raw = rec.get('sizes', '')
                sep = '/' if '/' in sizes_raw else ','
                sizes = [s.strip() for s in sizes_raw.split(sep) if s.strip()] if sizes_raw else []
                var_raw = rec.get('variants', '')
                if '|' in var_raw:
                    vsep = '|'
                elif ';' in var_raw:
                    vsep = ';'
                else:
                    vsep = ','
                variants = [v.strip() for v in var_raw.split(vsep) if v.strip()] if var_raw else []
                kw_raw = rec.get('keywords', '')
                keywords = [k.strip() for k in kw_raw.split(',') if k.strip()] if kw_raw else [name.lower()]
                prod = {
                    'id': pid,
                    'name': name,
                    'brand': rec.get('brand', ''),
                    'price': price,
                    'sizes': sizes,
                    'keywords': keywords,
                    'active': True,
                }
                if variants:
                    prod['variants'] = variants
                for opt in ('category', 'model', 'source_url', 'price_verified_at'):
                    if rec.get(opt):
                        prod[opt] = rec[opt]
                products.append(prod)

        return {'shop': shop_info, 'delivery': delivery, 'products': products}

    # --- orders ---

    def _next_id_from_ws(self, ws):
        try:
            col = ws.col_values(1)
        except Exception as exc:
            raise StoreError('Failed to read Orders order_id column: %s' % exc) from exc
        if not col or str(col[0]).strip().lower() != 'order_id':
            raise StoreError('Orders tab is empty or missing "order_id" header')
        max_id = 0
        for raw in col[1:]:
            s = str(raw).strip()
            if not s:
                continue
            try:
                oid = int(s)
            except ValueError as exc:
                raise StoreError('Invalid order_id in Orders tab: %r' % (raw,)) from exc
            if oid < 1:
                raise StoreError('Invalid order_id in Orders tab: %r' % (raw,))
            if oid > max_id:
                max_id = oid
        if max_id == 0:
            logging.warning('Orders sheet has no previous orders; starting order numbering at #1')
        return max_id + 1

    def next_order_id(self):
        """Derive the next order number from the Orders tab.
        Raises StoreError on API failure or missing/corrupt order_id column."""
        with self._lock:
            return self._next_id_from_ws(self._ws('Orders'))

    def _read_orders_rows(self, ws):
        try:
            rows = ws.get_all_values()
        except Exception as exc:
            raise StoreError('Failed to read Orders tab: %s' % exc) from exc
        if not rows or not rows[0]:
            raise StoreError('Orders tab is empty or missing headers')
        headers = [h.strip() for h in rows[0]]
        parsed = []
        for idx, row in enumerate(rows[1:], start=2):
            if not any(str(c).strip() for c in row):
                continue
            rec = {h: (row[i] if i < len(row) else '') for i, h in enumerate(headers) if h}
            for int_col in ('order_id', 'qty'):
                if int_col in rec and str(rec[int_col]).strip() != '':
                    val = _parse_int(rec[int_col])
                    if val is not None:
                        rec[int_col] = val
            for money_col in ('delivery_fee', 'total'):
                if money_col in rec:
                    raw_m = str(rec[money_col]).strip()
                    if raw_m == '':
                        rec[money_col] = None
                    else:
                        val = _parse_money(raw_m)
                        if val is not None:
                            rec[money_col] = val
            for opt_col in ('brand', 'variant'):
                if opt_col in rec and not str(rec[opt_col]).strip():
                    rec.pop(opt_col, None)
            if 'currency' in rec and str(rec['currency']).strip():
                rec['currency'] = str(rec['currency']).strip().upper()
            elif 'currency' in rec:
                rec.pop('currency', None)
            parsed.append((idx, rec))
        return headers, parsed

    def create(self, order):
        with self._lock:
            ws = self._ws('Orders')
            next_id = self._next_id_from_ws(ws)
            if self._orders_headers is None:
                try:
                    self._orders_headers = [h.strip() for h in ws.row_values(1)] if hasattr(ws, 'row_values') else list(ORDER_COLS)
                except Exception as exc:
                    raise StoreError('Failed to read Orders headers: %s' % exc) from exc
                if not self._orders_headers:
                    self._orders_headers = None
                    raise StoreError('Orders tab is missing headers')
            order = dict(order)
            order['order_id'] = next_id
            order.setdefault('created_at', datetime.now().isoformat(timespec='seconds'))
            order.setdefault('updated_at', '')
            row_vals = [
                '' if order.get(col) is None else order.get(col, '')
                for col in self._orders_headers
            ]
            try:
                ws.append_row(row_vals, value_input_option='RAW')
            except Exception as exc:
                raise StoreError('Failed to append order #%s: %s' % (next_id, exc)) from exc
            return order

    def update_status(self, order_id, status):
        with self._lock:
            ws = self._ws('Orders')
            headers, rows = self._read_orders_rows(ws)
            matches = [(row_num, o) for row_num, o in rows if o.get('order_id') == order_id]
            if not matches:
                return None
            if len(matches) > 1:
                raise DuplicateOrderError(order_id, len(matches))
            row_num, o = matches[0]
            now_iso = datetime.now().isoformat(timespec='seconds')
            updates = []
            if 'status' in headers:
                col_a1 = '%s%d' % (_col_letter(headers.index('status') + 1), row_num)
                updates.append({'range': col_a1, 'values': [[status]]})
            if 'updated_at' in headers:
                col_a1 = '%s%d' % (_col_letter(headers.index('updated_at') + 1), row_num)
                updates.append({'range': col_a1, 'values': [[now_iso]]})
            try:
                ws.batch_update(updates, value_input_option='RAW')
            except Exception as exc:
                raise StoreError('Failed to update order #%s: %s' % (order_id, exc)) from exc
            o = dict(o)
            o['status'] = status
            o['updated_at'] = now_iso
            return o

    def find_by_phone(self, phone):
        digits = ''.join(ch for ch in phone if ch.isdigit())[-9:]
        with self._lock:
            _, rows = self._read_orders_rows(self._ws('Orders'))
        return [o for _, o in rows
                if ''.join(ch for ch in str(o.get('phone', '')) if ch.isdigit()).endswith(digits)]

    def get(self, order_id):
        with self._lock:
            _, rows = self._read_orders_rows(self._ws('Orders'))
        for _, o in rows:
            if o.get('order_id') == order_id:
                return o
        return None

    def today(self):
        today_str = date.today().isoformat()
        with self._lock:
            _, rows = self._read_orders_rows(self._ws('Orders'))
        return [o for _, o in rows if str(o.get('created_at', '')).startswith(today_str)]

    # --- sessions (in-memory mirror + cold-boot hydration + TTL + lazy prune) ---

    def _ensure_sessions_loaded(self):
        if self._sessions_loaded:
            return
        ws = self._ws('Sessions', create_headers=SESSION_COLS)
        try:
            rows = ws.get_all_values()
        except Exception as exc:
            raise StoreError('Failed to read Sessions tab: %s' % exc) from exc
        if not rows:
            ws.append_row(list(SESSION_COLS), value_input_option='RAW')
            self._sessions_cache = {}
            self._sessions_total_rows = 1
            self._sessions_loaded = True
            return
        headers = [h.strip() for h in rows[0]]
        cache = {}
        free_rows = []
        for idx, row in enumerate(rows[1:], start=2):
            if not any(str(c).strip() for c in row):
                free_rows.append(idx)
                continue
            rec = {h: (row[i] if i < len(row) else '') for i, h in enumerate(headers) if h}
            wa_id = str(rec.get('wa_id', '')).strip()
            if wa_id:
                cache[wa_id] = (idx, rec)
            else:
                free_rows.append(idx)
        self._sessions_cache = cache
        self._free_session_rows = free_rows
        self._sessions_total_rows = len(rows)
        self._sessions_loaded = True

    def load_session(self, wa_id):
        """Return {'flow': dict|None, 'ctx': dict} for wa_id, or None if absent/expired.
        Active flows expire after flow_ttl (30m); context expires after ctx_ttl (2h)."""
        with self._lock:
            try:
                self._ensure_sessions_loaded()
            except Exception as exc:
                logging.warning('Failed to hydrate Sessions tab: %s', exc)
                return None
            entry = self._sessions_cache.get(str(wa_id))
            if not entry:
                return None
            _, rec = entry
            ts = _parse_ts(rec.get('updated_at'))
            if ts is None:
                return None
            age = self._clock() - ts
            if age > self._ctx_ttl:
                return None

            flow = None
            flow_type = str(rec.get('flow_type', '')).strip()
            if flow_type and age <= self._flow_ttl:
                try:
                    data = json.loads(rec.get('data_json') or '{}')
                except ValueError:
                    data = {}
                flow = {
                    'flow_type': flow_type,
                    'step': rec.get('step', ''),
                    'data': data,
                }

            try:
                history = json.loads(rec.get('history_json') or '[]')
            except ValueError:
                history = []
            ctx = {
                'last_pid': rec.get('last_pid') or None,
                'last_pid_turn': _parse_int(rec.get('last_pid_turn'), -4),
                'turn': _parse_int(rec.get('turn'), 0),
                'expecting': rec.get('expecting') or None,
                'history': [tuple(pair) for pair in history if isinstance(pair, (list, tuple)) and len(pair) == 2],
            }
            return {'flow': flow, 'ctx': ctx}

    def save_session(self, wa_id, state):
        """Upsert a single user's session row in Sessions (1 API write)."""
        wa_key = str(wa_id)
        with self._lock:
            self._ensure_sessions_loaded()
            ws = self._ws('Sessions', create_headers=SESSION_COLS)
            now = self._clock()
            flow = state.get('flow') or {}
            ctx = state.get('ctx') or {}
            rec = {
                'wa_id': wa_key,
                'updated_at': _iso_utc(now),
                'flow_type': flow.get('flow_type', ''),
                'step': str(flow.get('step', '')),
                'data_json': json.dumps(flow.get('data', {}), ensure_ascii=False) if flow else '',
                'last_pid': ctx.get('last_pid') or '',
                'last_pid_turn': str(ctx.get('last_pid_turn', -4)),
                'turn': str(ctx.get('turn', 0)),
                'expecting': ctx.get('expecting') or '',
                'history_json': json.dumps(list(ctx.get('history', [])), ensure_ascii=False),
            }
            row_vals = [rec[c] for c in SESSION_COLS]
            end_col = _col_letter(len(SESSION_COLS))
            existing = self._sessions_cache.get(wa_key)
            try:
                if existing:
                    row_num = existing[0]
                    ws.update('A%d:%s%d' % (row_num, end_col, row_num), [row_vals], value_input_option='RAW')
                    self._sessions_cache[wa_key] = (row_num, rec)
                elif self._free_session_rows:
                    row_num = self._free_session_rows.pop(0)
                    ws.update('A%d:%s%d' % (row_num, end_col, row_num), [row_vals], value_input_option='RAW')
                    self._sessions_cache[wa_key] = (row_num, rec)
                else:
                    res = ws.append_row(row_vals, value_input_option='RAW')
                    row_num = self._row_from_append(res) or (self._sessions_total_rows + 1)
                    self._sessions_total_rows = max(self._sessions_total_rows, row_num)
                    self._sessions_cache[wa_key] = (row_num, rec)
            except Exception as exc:
                logging.warning('Failed to persist session for %s: %s', wa_key, exc)
                return
            self._maybe_prune_sessions(now)

    @staticmethod
    def _row_from_append(res):
        if not isinstance(res, dict):
            return None
        rng = (res.get('updates') or {}).get('updatedRange', '')
        if '!' in rng:
            rng = rng.split('!', 1)[1]
        cell = rng.split(':', 1)[0]
        digits = ''.join(ch for ch in cell if ch.isdigit())
        return int(digits) if digits else None

    def delete_session(self, wa_id):
        """Clear a user's row in Sessions when a flow finishes or cancels."""
        wa_key = str(wa_id)
        with self._lock:
            if not self._sessions_loaded:
                try:
                    self._ensure_sessions_loaded()
                except Exception as exc:
                    logging.warning('Failed to hydrate Sessions before delete: %s', exc)
                    return
            existing = self._sessions_cache.pop(wa_key, None)
            if not existing:
                return
            row_num = existing[0]
            ws = self._ws('Sessions', create_headers=SESSION_COLS)
            end_col = _col_letter(len(SESSION_COLS))
            try:
                ws.update('A%d:%s%d' % (row_num, end_col, row_num),
                          [[''] * len(SESSION_COLS)], value_input_option='RAW')
                if row_num not in self._free_session_rows:
                    self._free_session_rows.append(row_num)
            except Exception as exc:
                logging.warning('Failed to clear session for %s: %s', wa_key, exc)

    def _maybe_prune_sessions(self, now):
        due_time = (now - self._last_prune) >= self._prune_interval
        due_size = self._sessions_total_rows >= self._prune_threshold
        if not (due_time or due_size):
            return
        self._last_prune = now
        ws = self._ws('Sessions', create_headers=SESSION_COLS)
        try:
            rows = ws.get_all_values()
        except Exception as exc:
            logging.warning('Lazy session prune read failed: %s', exc)
            return
        if len(rows) <= 1:
            return
        headers = [h.strip() for h in rows[0]]
        ts_idx = headers.index('updated_at') if 'updated_at' in headers else 1
        to_delete = []
        for idx, row in enumerate(rows[1:], start=2):
            if not any(str(c).strip() for c in row):
                to_delete.append(idx)
                continue
            ts = _parse_ts(row[ts_idx] if ts_idx < len(row) else '')
            if ts is None or (now - ts) > self._ctx_ttl:
                to_delete.append(idx)
        if not to_delete:
            return
        try:
            for row_num in reversed(to_delete):
                ws.delete_rows(row_num)
        except Exception as exc:
            logging.warning('Lazy session prune delete failed: %s', exc)
            return
        # Force a clean re-index on next read/write so row numbers match.
        self._sessions_loaded = False
        self._sessions_cache = {}
        self._free_session_rows = []
        self._sessions_total_rows = 0


def store_from_env(default_path):
    """Select GSheetsStore when GOOGLE_CREDS_JSON + SHEET_ID are configured,
    otherwise fall back to LocalJSONStore."""
    creds = os.environ.get('GOOGLE_CREDS_JSON', '').strip()
    sheet_id = os.environ.get('SHEET_ID', '').strip()
    if creds and sheet_id:
        return GSheetsStore(creds, sheet_id)
    return LocalJSONStore(default_path)
