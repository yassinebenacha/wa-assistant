from app.notify import STATUS_LABELS
from app.router import DEFAULT_CURRENCY, format_money

PROMPTS = {
    'ask_name': {
        'en': 'What is the name on the order?',
        'ar': 'شنو السمية اللي طلبتي بيها؟',
        'fr': 'Quel nom avez-vous utilise pour la commande ?',
        'dz': 'Chno smiya li commanditi biha?',
    },
    'ask_phone': {
        'en': 'What phone number did you order with?',
        'ar': 'شنو رقم التيليفون اللي طلبتي بيه؟',
        'fr': 'Et le numero de telephone utilise ?',
        'dz': 'W nmero dyalek li commanditi bih?',
    },
    'none': {
        'en': 'I could not find an order with that info. Check the name and phone number.',
        'ar': 'ما لقينا حتى طلبية بهاد المعلومات. تأكد من السمية والرقم ولا صيفط "بنادم".',
        'fr': 'Aucune commande trouvee avec ces infos. Verifiez le nom et le numero, ou envoyez "humain".',
        'dz': 'Ma l9ina 7ta commande b had les infos. Chek smiya w nmero, wla seft "bnadem".',
    },
    'found': {
        'en': 'Your orders:\n{lines}',
        'ar': 'هادو الطلبيات ديالك:\n{lines}',
        'fr': 'Vos commandes :\n{lines}',
        'dz': 'Hadou les commandes dyalek:\n{lines}',
    },
}

class TrackFlow:
    def __init__(self, lang, store):
        self.lang = lang
        self.store = store
        self.step = 'name'
        self.name = None

    def to_state(self):
        return {
            'flow_type': 'track',
            'step': self.step,
            'data': {'lang': self.lang, 'name': self.name},
        }

    @classmethod
    def from_state(cls, state, store):
        payload = state.get('data') or {}
        flow = cls(payload.get('lang', 'dz'), store)
        step = state.get('step')
        if step in ('name', 'phone'):
            flow.step = step
        flow.name = payload.get('name')
        return flow

    def handle(self, text):
        t = text.strip()
        if self.step == 'name':
            self.name = t
            self.step = 'phone'
            return PROMPTS['ask_phone'][self.lang], False
        digits = ''.join(ch for ch in t if ch.isdigit())
        if len(digits) < 9:
            return PROMPTS['ask_phone'][self.lang], False
        orders = self.store.find_by_phone(digits)
        if self.name:
            orders = [o for o in orders if self.name.lower() in o.get('name', '').lower()] or orders
        if not orders:
            return PROMPTS['none'][self.lang], 'done'
        lines = []
        for o in orders[-5:]:
            label = STATUS_LABELS.get(o['status'], {}).get(self.lang, o['status'])
            total_val = o.get('total')
            total_fmt = format_money(total_val, o.get('currency') or DEFAULT_CURRENCY, self.lang) if total_val is not None else '?'
            if o.get('delivery_fee') is None and total_val is not None:
                total_fmt += ' (+ shipping TBD)'
            lines.append('- #{order_id}: {qty} x {product} - {total_fmt} - {label}'.format(
                order_id=o['order_id'], qty=o.get('qty', 1), product=o['product'],
                total_fmt=total_fmt, label=label))
        return PROMPTS['found'][self.lang].format(lines='\n'.join(lines)), 'done'
