"""Order storage. LocalJSONStore is the offline backend used in tests and dev.
GSheetsStore (Step 3 live part) implements the same interface over one Google
Sheet per shop; it stays inactive until GOOGLE_CREDS_JSON + SHEET_ID are set."""
import json, os, threading
from datetime import datetime, date

class LocalJSONStore:
    def __init__(self, path):
        self.path = path
        self._lock = threading.Lock()
        if not os.path.exists(path):
            with open(path, 'w', encoding='utf-8') as f:
                json.dump({'orders': []}, f)

    def _read(self):
        with open(self.path, encoding='utf-8') as f:
            return json.load(f)

    def _write(self, data):
        with open(self.path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    def create(self, order):
        with self._lock:
            data = self._read()
            order = dict(order)
            order.setdefault('created_at', datetime.now().isoformat(timespec='seconds'))
            data['orders'].append(order)
            self._write(data)
            return order

    def update_status(self, order_id, status):
        with self._lock:
            data = self._read()
            for o in data['orders']:
                if o.get('order_id') == order_id:
                    o['status'] = status
                    o['updated_at'] = datetime.now().isoformat(timespec='seconds')
                    self._write(data)
                    return o
        return None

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
