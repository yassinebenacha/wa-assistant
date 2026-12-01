import json, os, time
from collections import defaultdict, deque
from app.router import detect_intent, detect_lang, find_product, REPLIES
from app.orders import OrderFlow
from app.tracking import TrackFlow
from app.owner import parse_owner_command
from app.notify import Outbox, owner_notification, status_update
from app.store import LocalJSONStore

DATA_PATH = os.path.join(os.path.dirname(__file__), '..', 'data', 'demo_shop.json')
DEFAULT_STORE = os.path.join(os.path.dirname(__file__), '..', 'data', 'orders.json')

RATE_LIMIT = 20        # messages
RATE_WINDOW = 600      # seconds

def load_shop(path=None):
    with open(path or DATA_PATH, encoding='utf-8') as f:
        return json.load(f)

class Bot:
    """Reply loop: sessions + rules router + order/tracking state machines
    + order store + owner commands. LLM fallback plugs in at the router level
    later (validated against the same intents before any reply goes out)."""

    def __init__(self, shop=None, store=None, owner_phone=None, outbox=None):
        self.shop = shop or load_shop()
        self.store = store or LocalJSONStore(DEFAULT_STORE)
        self.owner_phone = owner_phone or os.environ.get('OWNER_PHONE', '')
        self.outbox = outbox or Outbox()
        self.sessions = {}     # wa_id -> OrderFlow | TrackFlow
        self._next_id = 1
        self._seen_ids = set()  # idempotency: processed WhatsApp message ids
        self._rate = defaultdict(deque)
        self.last_reaction = None  # emoji to react to the message just handled

    # --- plumbing ---
    def _limited(self, wa_id):
        now = time.time()
        q = self._rate[wa_id]
        while q and now - q[0] > RATE_WINDOW:
            q.popleft()
        if len(q) >= RATE_LIMIT:
            return True
        q.append(now)
        return False

    def reply_for(self, intent, lang, **kw):
        return REPLIES[intent][lang].format(**kw)

    def catalog_text(self):
        return '\n'.join('- {name}: {price} DH'.format(**p) for p in self.shop['products'])

    def fees_text(self):
        d = self.shop['delivery']
        parts = ['- {0}: {1} DH'.format(k, v) for k, v in d.items() if k not in ('delay', 'autre')]
        parts.append('- autre ville: {0} DH'.format(d['autre']))
        return '\n'.join(parts)

    def daily_summary(self, lang='fr'):
        orders = self.store.today()
        total = sum(o.get('total', 0) for o in orders if o.get('status') != 'CANCELLED')
        lines = ['Resume du jour: {n} commandes, {t} DH'.format(n=len(orders), t=total)]
        for o in orders:
            lines.append('- #{order_id}: {qty} x {product} - {total} DH - {status} ({city})'.format(
                order_id=o['order_id'], qty=o.get('qty', 1), product=o['product'],
                total=o.get('total', '?'), status=o.get('status', '?'), city=o.get('city', '?')))
        return '\n'.join(lines)

    def handle_voice(self, wa_id, audio_bytes, mime='audio/ogg', message_id=None):
        """Transcribe a voice note, then route the text like a typed message."""
        from app.transcribe import transcribe
        if message_id is not None and message_id in self._seen_ids:
            return None  # duplicate delivery from WhatsApp: ignore
        try:
            text = transcribe(audio_bytes, mime)
        except RuntimeError:
            if message_id is not None:
                self._seen_ids.add(message_id)
            return self.reply_for('voice_off', 'ar')
        except Exception:
            text = None
        if not text:
            if message_id is not None:
                self._seen_ids.add(message_id)
            return self.reply_for('voice_fail', 'ar')
        return self.handle(wa_id, text, message_id=message_id)

    def _prod_by_id(self, pid):
        for p in self.shop['products']:
            if p['id'] == pid:
                return p
        return None

    # --- main entry ---
    def handle(self, wa_id, text, message_id=None):
        if message_id is not None:
            if message_id in self._seen_ids:
                return None  # duplicate delivery from WhatsApp: ignore
            self._seen_ids.add(message_id)
        if self._limited(wa_id):
            return None
        self.last_reaction = None

        # Owner commands are bound to the verified owner number only.
        if self.owner_phone and wa_id == self.owner_phone:
            cmd = parse_owner_command(text)
            if cmd:
                order_id, status = cmd
                order = self.store.update_status(order_id, status)
                if not order:
                    return 'Commande #{} introuvable.'.format(order_id)
                self.outbox.send(order['phone'], status_update(order, 'fr'))
                return 'Commande #{} -> {}. Client notifie.'.format(order_id, status)
            if text.strip().lower() in ('resume', 'résumé', 'summary'):
                return self.daily_summary()

        flow = self.sessions.get(wa_id)
        if flow is not None:
            reply, done = flow.handle(text)
            if done:
                self.sessions.pop(wa_id, None)
                if isinstance(flow, OrderFlow) and done == 'done':
                    order = self.store.create(flow.data)
                    self._next_id = max(self._next_id, order['order_id'] + 1)
                    self.last_reaction = '\u2705'  # order confirmed
                    if self.owner_phone:
                        self.outbox.send(self.owner_phone, owner_notification(order))
            return reply

        lang = detect_lang(text)
        intent = detect_intent(text)
        llm_pid = None
        if intent == 'fallback':
            # Rules missed: the LLM is the primary brain now. First classify -
            # a known intent gets the exact template (prices/stock stay from the
            # catalog); otherwise the LLM writes the sales reply itself.
            try:
                from app.llm import classify
                res = classify(text, self.shop['products'])
            except Exception:
                res = None
            if res and res[0] != 'fallback':
                intent, llm_pid = res
            else:
                try:
                    from app.llm import answer
                    smart = answer(text, self.shop)
                except Exception:
                    smart = None
                if smart:
                    self.last_reaction = '\U0001f440'
                    return smart

        if intent == 'order':
            prod = find_product(text, self.shop['products']) or self._prod_by_id(llm_pid)
            if not prod:
                return self.reply_for('order_none', lang)
            flow = OrderFlow(prod, lang, self.shop, self._next_id)
            self.sessions[wa_id] = flow
            self.last_reaction = '\U0001f44d'  # thumbs up on order start
            return flow.start()
        if intent == 'track':
            flow = TrackFlow(lang, self.store)
            self.sessions[wa_id] = flow
            from app.tracking import PROMPTS as TP
            self.last_reaction = '\U0001f440'  # eyes: looking into it
            return TP['ask_name'][lang]
        if intent == 'price':
            prod = find_product(text, self.shop['products']) or self._prod_by_id(llm_pid)
            if not prod:
                return self.reply_for('price_none', lang)
            if lang == 'ar':
                sizes = (' المقاسات: ' + ' / '.join(prod['sizes'])) if prod['sizes'] else ''
            else:
                sizes = (' Tailles: ' + ' / '.join(prod['sizes'])) if prod['sizes'] else ''
            self.last_reaction = '\U0001f440'
            return self.reply_for('price', lang, name=prod['name'], price=prod['price'], sizes=sizes)
        if intent == 'greeting':
            self.last_reaction = '\U0001f44b'  # wave on greeting
            return self.reply_for('greeting', lang, shop=self.shop['shop']['name'])
        if intent == 'catalog':
            self.last_reaction = '\U0001f4cb'  # clipboard on catalog
            return self.reply_for('catalog', lang, catalog=self.catalog_text())
        if intent == 'delivery':
            self.last_reaction = '\U0001f69a'  # truck on delivery question
            return self.reply_for('delivery', lang, fees=self.fees_text(), delay=self.shop['delivery']['delay'])
        if intent == 'human':
            self.last_reaction = '\U0001f440'
            return self.reply_for('human', lang, phone=self.shop['shop']['whatsapp'])
        if intent == 'complaint':
            self.last_reaction = '\U0001f622'  # sad face on complaints
            return self.reply_for('human', lang, phone=self.shop['shop']['whatsapp'])
        if intent == 'thanks':
            self.last_reaction = '\u2764\ufe0f'  # heart on thanks
            return self.reply_for('thanks', lang)
        if intent == 'cancel':
            return self.reply_for('cancel_none', lang)
        return self.reply_for('fallback', lang)
