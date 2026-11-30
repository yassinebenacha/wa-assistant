"""Owner notifications and customer status updates. Messages go to an outbox;
Step 5 wires the outbox to the WhatsApp Graph API."""

STATUS_LABELS = {
    'NEW':        {'ar': 'جديدة', 'fr': 'nouvelle', 'dz': 'jdida'},
    'CONFIRMED':  {'ar': 'تأكدات', 'fr': 'confirmee', 'dz': 'confirmee'},
    'SHIPPED':    {'ar': 'تصيفطات', 'fr': 'expediee', 'dz': 't-seftet'},
    'DELIVERED':  {'ar': 'توصلات', 'fr': 'livree', 'dz': 'wslat'},
    'CANCELLED':  {'ar': 'تإلغات', 'fr': 'annulee', 'dz': 't-salat'},
}

class Outbox:
    def __init__(self):
        self.messages = []  # (to, text)

    def send(self, to, text):
        self.messages.append((to, text))

def owner_notification(order):
    return ('NOUVELLE COMMANDE #{order_id}\n'
            '{qty} x {product} ({size}) - {total} DH\n'
            '{name} - {phone}\n{city} - COD\n'
            'Repondre: "status #{order_id} CONFIRMED"').format(**order)

def status_update(order, lang='fr'):
    label = STATUS_LABELS.get(order['status'], {}).get(lang, order['status'])
    msg = {
        'ar': 'الطلبية #{order_id} ديالك: {label}.',
        'fr': 'Votre commande #{order_id} : {label}.',
        'dz': 'Commande #{order_id} dyalek: {label}.',
    }[lang]
    return msg.format(order_id=order['order_id'], label=label)
