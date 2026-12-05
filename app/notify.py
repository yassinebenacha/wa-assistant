"""Owner notifications and customer status updates. Messages go to an outbox;
Step 5 wires the outbox to the WhatsApp Graph API."""

from app.router import DEFAULT_CURRENCY, format_money

STATUS_LABELS = {
    'NEW':        {'ar': 'جديدة', 'fr': 'nouvelle', 'dz': 'jdida', 'en': 'new'},
    'CONFIRMED':  {'ar': 'تأكدات', 'fr': 'confirmee', 'dz': 'confirmee', 'en': 'confirmed'},
    'SHIPPED':    {'ar': 'تصيفطات', 'fr': 'expediee', 'dz': 't-seftet', 'en': 'shipped'},
    'DELIVERED':  {'ar': 'توصلات', 'fr': 'livree', 'dz': 'wslat', 'en': 'delivered'},
    'CANCELLED':  {'ar': 'تإلغات', 'fr': 'annulee', 'dz': 't-salat', 'en': 'cancelled'},
}

class Outbox:
    def __init__(self):
        self.messages = []  # (to, text)

    def send(self, to, text):
        self.messages.append((to, text))

def owner_notification(order):
    cur = order.get('currency') or DEFAULT_CURRENCY
    total_fmt = format_money(order.get('total'), cur)
    if order.get('delivery_fee') is None:
        total_fmt += ' (+ shipping TBD)'
    prod = order['product']
    if order.get('variant'):
        prod = '%s - %s' % (prod, order['variant'])
    return ('NOUVELLE COMMANDE #{order_id}\n'
            '{qty} x {prod} ({size}) - {total_fmt}\n'
            '{name} - {phone}\n{city}\n'
            'Repondre: "status #{order_id} CONFIRMED"').format(
                order_id=order['order_id'],
                qty=order.get('qty', 1),
                prod=prod,
                size=order.get('size', '-'),
                total_fmt=total_fmt,
                name=order.get('name', ''),
                phone=order.get('phone', ''),
                city=order.get('city', ''),
            )

def status_update(order, lang='fr'):
    label = STATUS_LABELS.get(order['status'], {}).get(lang, order['status'])
    msg = {
        'en': 'Your order #{order_id}: {label}.',
        'ar': 'الطلبية #{order_id} ديالك: {label}.',
        'fr': 'Votre commande #{order_id} : {label}.',
        'dz': 'Commande #{order_id} dyalek: {label}.',
    }.get(lang, 'Your order #{order_id}: {label}.')
    return msg.format(order_id=order['order_id'], label=label)
