"""Order storage. LocalJSONStore is the offline backend used in tests and dev.
GSheetsStore (Step 3 live part) implements the same interface over one Google
Sheet per shop; it stays inactive until GOOGLE_CREDS_JSON + SHEET_ID are set."""
import json, logging, os, threading
from datetime import datetime, date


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
    """Real backend, Step 3 live part. One Google Sheet per shop, tabs
    Shop / Products / Delivery / Orders, service account, 60s cache.
    Inactive until credentials are configured; interface mirrors LocalJSONStore."""
    def __init__(self, creds_json, sheet_id, cache_ttl=60):
        if not creds_json or not sheet_id:
            raise ValueError('GSheetsStore needs GOOGLE_CREDS_JSON and SHEET_ID')
        import gspread  # lazy: offline tests never need it
        self._gc = gspread.service_account_from_dict(json.loads(creds_json))
        self._sheet_id = sheet_id
        self._cache_ttl = cache_ttl
        raise NotImplementedError('wire worksheets + 60s cache when the Google account is decided')
