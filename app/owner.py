"""Owner commands (owner identified by verified WhatsApp number, never by text).
'status #3 SHIPPED' / 'statut 3 LIVREE' updates the order and notifies the customer."""
import re

STATUSES = {
    'CONFIRMED': 'CONFIRMED', 'CONFIRMEE': 'CONFIRMED', 'تأكد': 'CONFIRMED',
    'SHIPPED': 'SHIPPED', 'EXPEDIEE': 'SHIPPED', 'تصيفط': 'SHIPPED',
    'DELIVERED': 'DELIVERED', 'LIVREE': 'DELIVERED', 'توصل': 'DELIVERED',
    'CANCELLED': 'CANCELLED', 'ANNULEE': 'CANCELLED', 'إلغاء': 'CANCELLED', 'سالي': 'CANCELLED',
}

def parse_owner_command(text):
    m = re.search(r'(?:status|statut)?\s*#?\s*(\d+)\s+([A-Za-z\u0600-\u06FF]+)', text.strip(), re.I)
    if not m:
        return None
    status = STATUSES.get(m.group(2).upper())
    if not status:
        return None
    return int(m.group(1)), status
