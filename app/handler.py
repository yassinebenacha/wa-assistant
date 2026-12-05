import json, os, re, time
from collections import defaultdict, deque
from app.router import (
    DEFAULT_CURRENCY,
    REPLIES,
    detect_intent,
    detect_lang,
    find_product,
    find_size,
    find_variant,
    format_money,
    looks_like_question,
    product_label,
    shop_currency,
)

# "this one" / "hadak": a pointing word re-using the product just discussed.
ANAPHORA_RE = re.compile(r'\b(hada|hadi|hadak|hado|hadhom|hadchi|this|celui|cela)\b')
CONTEXT_TURNS = 3  # how many customer turns a mentioned product stays usable
from app.orders import OrderFlow
from app.tracking import TrackFlow
from app.owner import parse_owner_command
from app.notify import Outbox, owner_notification, status_update
from app.store import DuplicateOrderError, LocalJSONStore, store_from_env

DEMO_DATA_PATH = os.path.join(os.path.dirname(__file__), '..', 'data', 'demo_shop.json')
DATA_PATH = os.path.join(os.path.dirname(__file__), '..', 'data', 'nexora_shop.json')
DEFAULT_STORE = os.path.join(os.path.dirname(__file__), '..', 'data', 'orders.json')

RATE_LIMIT = 20        # messages
RATE_WINDOW = 600      # seconds

def load_shop(path=None):
    target = path or os.environ.get('SHOP_DATA_PATH') or DATA_PATH
    with open(target, encoding='utf-8') as f:
        return json.load(f)

class Bot:
    """Reply loop: sessions + rules router + order/tracking state machines
    + order store + owner commands. LLM fallback plugs in at the router level
    later (validated against the same intents before any reply goes out)."""

    def __init__(self, shop=None, store=None, owner_phone=None, outbox=None):
        self.store = store or store_from_env(DEFAULT_STORE)
        self._fixed_shop = shop
        self._shop = shop if shop is not None else (
            self.store.load_shop() if hasattr(self.store, 'load_shop') else load_shop()
        )
        self.owner_phone = owner_phone or os.environ.get('OWNER_PHONE', '')
        self.outbox = outbox or Outbox()
        self.sessions = {}     # wa_id -> OrderFlow | TrackFlow
        self.ctx = {}          # wa_id -> {'last_pid','last_pid_turn','turn','history','expecting'}
        self._hydrated = set() # wa_ids already checked against persisted Sessions
        self._seen_ids = set()  # idempotency: processed WhatsApp message ids
        self._rate = defaultdict(deque)
        self.last_reaction = None  # emoji to react to the message just handled

    @property
    def shop(self):
        if self._fixed_shop is not None:
            return self._fixed_shop
        if hasattr(self.store, 'load_shop'):
            self._shop = self.store.load_shop()
        return self._shop

    @shop.setter
    def shop(self, value):
        self._fixed_shop = value
        self._shop = value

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

    def catalog_text(self, lang='en'):
        cur = shop_currency(self.shop)
        products = [p for p in self.shop['products'] if p.get('active', True)]
        has_categories = any(p.get('category') for p in products)
        if not has_categories:
            return '\n'.join(
                '- {label}: {price_fmt}'.format(
                    label=product_label(p),
                    price_fmt=format_money(p['price'], cur, lang),
                ) for p in products
            )
        groups = {}
        for p in products:
            cat = p.get('category') or 'Other'
            groups.setdefault(cat, []).append(p)
        lines = []
        for cat, items in groups.items():
            lines.append('[%s]' % cat)
            for p in items:
                lines.append('- {label}: {price_fmt}'.format(
                    label=product_label(p),
                    price_fmt=format_money(p['price'], cur, lang),
                ))
        return '\n'.join(lines)

    def fees_text(self, lang='en'):
        cur = shop_currency(self.shop)
        d = self.shop.get('delivery') or {}
        tbd_label = {
            'en': 'TBD (to be confirmed)',
            'fr': 'a confirmer',
            'dz': 'ghadi ytconfirma',
            'ar': 'سيتم التأكيد',
        }.get(lang, 'TBD (to be confirmed)')
        parts = []
        tail = []
        for k, v in d.items():
            if k == 'delay':
                continue
            fee_str = format_money(v, cur, lang) if v is not None else tbd_label
            if k in ('autre', 'other'):
                label = 'autre ville' if k == 'autre' else 'Other'
                tail.append('- {0}: {1}'.format(label, fee_str))
            else:
                parts.append('- {0}: {1}'.format(k, fee_str))
        return '\n'.join(parts + tail) or ('- ' + tbd_label)

    def daily_summary(self, lang='fr'):
        cur = shop_currency(self.shop)
        orders = self.store.today()
        total = round(sum(float(o.get('total', 0) or 0) for o in orders if o.get('status') != 'CANCELLED'), 2)
        lines = ['Resume du jour: {n} commandes, {t}'.format(n=len(orders), t=format_money(total, cur))]
        for o in orders:
            o_cur = o.get('currency') or cur
            tot = format_money(o.get('total'), o_cur) if o.get('total') is not None else '?'
            lines.append('- #{order_id}: {qty} x {product} - {total} - {status} ({city})'.format(
                order_id=o['order_id'], qty=o.get('qty', 1), product=o['product'],
                total=tot, status=o.get('status', '?'), city=o.get('city', '?')))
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
    def _ctx(self, wa_id):
        return self.ctx.setdefault(wa_id, {
            'last_pid': None, 'last_pid_turn': -CONTEXT_TURNS - 1,
            'turn': 0, 'history': deque(maxlen=8), 'expecting': None})

    def _hydrate_session(self, wa_id):
        if wa_id in self._hydrated or not hasattr(self.store, 'load_session'):
            return
        self._hydrated.add(wa_id)
        if wa_id in self.sessions or wa_id in self.ctx:
            return
        saved = self.store.load_session(wa_id)
        if not saved:
            return
        c_data = saved.get('ctx') or {}
        self.ctx[wa_id] = {
            'last_pid': c_data.get('last_pid'),
            'last_pid_turn': c_data.get('last_pid_turn', -CONTEXT_TURNS - 1),
            'turn': c_data.get('turn', 0),
            'history': deque(c_data.get('history', []), maxlen=8),
            'expecting': c_data.get('expecting'),
        }
        f_data = saved.get('flow')
        if f_data:
            ftype = f_data.get('flow_type')
            if ftype == 'order':
                flow = OrderFlow.from_state(f_data, self.shop)
            elif ftype == 'track':
                flow = TrackFlow.from_state(f_data, self.store)
            else:
                flow = None
            if flow is not None:
                self.sessions[wa_id] = flow

    def _sync_session(self, wa_id, had_flow, prev_pid, prev_expecting):
        if not hasattr(self.store, 'save_session'):
            return
        flow = self.sessions.get(wa_id)
        c = self.ctx.get(wa_id)
        new_pid = c['last_pid'] if c else None
        new_expecting = c['expecting'] if c else None
        if flow is not None:
            self.store.save_session(wa_id, {'flow': flow.to_state(), 'ctx': c or {}})
        elif had_flow:
            # Flow just completed or was cancelled: clear the row.
            self.store.delete_session(wa_id)
        elif (new_pid != prev_pid and new_pid is not None) or (
                new_expecting != prev_expecting and new_expecting is not None):
            self.store.save_session(wa_id, {'flow': None, 'ctx': c or {}})

    def handle(self, wa_id, text, message_id=None):
        if message_id is not None:
            if message_id in self._seen_ids:
                return None  # duplicate delivery from WhatsApp: ignore
            self._seen_ids.add(message_id)
        if self._limited(wa_id):
            return None
        self.last_reaction = None
        self._hydrate_session(wa_id)
        had_flow = wa_id in self.sessions
        prev_pid = self.ctx[wa_id]['last_pid'] if wa_id in self.ctx else None
        prev_expecting = self.ctx[wa_id]['expecting'] if wa_id in self.ctx else None
        reply = self._route(wa_id, text)
        if reply:
            c = self._ctx(wa_id)
            c['history'].append(('customer', text))
            c['history'].append(('bot', reply))
        self._sync_session(wa_id, had_flow, prev_pid, prev_expecting)
        return reply

    def _route(self, wa_id, text):
        # Owner commands are bound to the verified owner number only.
        if self.owner_phone and wa_id == self.owner_phone:
            cmd = parse_owner_command(text)
            if cmd:
                order_id, status = cmd
                try:
                    order = self.store.update_status(order_id, status)
                except DuplicateOrderError as err:
                    return ('Erreur: {} commandes portent le numero #{}. '
                            'Aucune mise a jour effectuee et aucun client notifie.').format(
                                err.count, order_id)
                if not order:
                    return 'Erreur: commande #{} introuvable. Aucun client notifie.'.format(order_id)
                self.outbox.send(order['phone'], status_update(order, 'fr'))
                return 'Commande #{} -> {}. Client notifie.'.format(order_id, status)
            if text.strip().lower() in ('resume', 'résumé', 'summary'):
                return self.daily_summary()
            if text.strip().lower() == 'reload':
                if hasattr(self.store, 'reload_shop'):
                    shop = self.store.reload_shop()
                    self._shop = shop
                    return 'Catalogue recharge ({} produits).'.format(len(shop['products']))
                return 'Catalogue local actif ({} produits).'.format(len(self.shop['products']))

        c = self._ctx(wa_id)
        c['turn'] += 1
        flow = self.sessions.get(wa_id)
        if flow is not None and isinstance(flow, OrderFlow) and looks_like_question(text):
            # A question mid-order is not an answer: pause the flow, answer it
            # with the catalogue + current order as context, then re-ask the
            # pending step. Never store the question as a name/city/etc.
            smart = None
            try:
                from app.llm import answer
                note = '[commande en cours: %s - attente: %s]' % (flow.draft_summary(), flow.current_step())
                hist = list(c['history']) + [('bot', note)]
                smart = answer(text, self.shop, history=hist)
            except Exception:
                import logging
                logging.exception('mid-order answer failed')
                smart = None
            if smart:
                self.last_reaction = '\U0001f440'
                return smart + '\n' + flow.pending_prompt()
            # No LLM answer available: fall through to the normal step logic.
        if flow is not None:
            reply, done = flow.handle(text)
            if done:
                if isinstance(flow, OrderFlow) and done == 'done':
                    order = self.store.create(flow.data)
                    self.sessions.pop(wa_id, None)
                    c['expecting'] = None
                    self.last_reaction = '\u2705'  # order confirmed
                    if self.owner_phone:
                        self.outbox.send(self.owner_phone, owner_notification(order))
                    return flow.done_message(order['order_id'])
                self.sessions.pop(wa_id, None)
                c['expecting'] = None
            return reply

        lang = detect_lang(text)
        intent = detect_intent(text)
        prod = find_product(text, self.shop['products'])
        llm_pid = None
        if prod and intent in ('confirm', 'greeting', 'thanks') \
                and re.search(r'\b(bghit|bghi|nchri|ncommandi|commander|order|buy)\b', text.lower()):
            # "wakha bghit casquette": the verb of buying + a product = an order,
            # whatever the greeting/yes words around it.
            intent = 'order'

        if prod:
            c['last_pid'] = prod['id']
            c['last_pid_turn'] = c['turn']
            if c['expecting'] == 'product':
                # The bot just asked "which product?" and this is the answer.
                intent = 'order'
                c['expecting'] = None
            elif intent == 'fallback':
                # A bare product mention shows ITS price line, never the whole
                # catalogue again.
                intent = 'price'

        if prod is None and c['last_pid'] is not None \
                and c['turn'] - c['last_pid_turn'] <= CONTEXT_TURNS \
                and ANAPHORA_RE.search(text.lower()):
            prod = self._prod_by_id(c['last_pid'])
            if intent == 'fallback':
                intent = 'order' if c['expecting'] == 'product' else 'price'
                c['expecting'] = None

        if intent == 'fallback':
            # Rules missed: the LLM is the primary brain now. First classify -
            # a known intent gets the exact template (prices/stock stay from the
            # catalog); otherwise the LLM writes the sales reply itself.
            hist = list(c['history'])
            try:
                from app.llm import classify
                res = classify(text, self.shop['products'], history=hist)
            except Exception:
                res = None
            if res and res[0] != 'fallback':
                intent, llm_pid = res
            else:
                try:
                    from app.llm import answer
                    smart = answer(text, self.shop, history=hist)
                except Exception:
                    smart = None
                if smart:
                    self.last_reaction = '\U0001f440'
                    return smart

        if intent == 'order':
            if not prod:
                prod = self._prod_by_id(llm_pid)
            if not prod and c['last_pid'] is not None \
                    and c['turn'] - c['last_pid_turn'] <= CONTEXT_TURNS:
                # "bghit nchri taille XL" right after discussing a product:
                # the product is the one from the last turns, never re-ask.
                prod = self._prod_by_id(c['last_pid'])
            if not prod:
                c['expecting'] = 'product'
                return self.reply_for('order_none', lang)
            c['expecting'] = None
            size = find_size(text, prod.get('sizes') or [])
            variant = find_variant(text, prod.get('variants') or [])
            flow = OrderFlow(prod, lang, self.shop, size=size, variant=variant)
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
            prod = prod or self._prod_by_id(llm_pid)
            if not prod:
                return self.reply_for('price_none', lang)
            cur = shop_currency(self.shop)
            variants_list = prod.get('variants') or []
            if variants_list:
                v_prefix = {'ar': ' الألوان: ', 'en': ' Variants: ', 'fr': ' Variantes : ', 'dz': ' Variantes: '}[lang]
                variants = v_prefix + ' / '.join(variants_list) + '.'
            else:
                variants = ''
            sizes_list = prod.get('sizes') or []
            if sizes_list:
                s_prefix = {'ar': ' المقاسات: ', 'en': ' Sizes: ', 'fr': ' Tailles : ', 'dz': ' Tailles: '}[lang]
                sizes = s_prefix + ' / '.join(sizes_list)
            else:
                sizes = ''
            self.last_reaction = '\U0001f440'
            return self.reply_for(
                'price', lang,
                name=prod['name'],
                label=product_label(prod),
                price_fmt=format_money(prod['price'], cur, lang),
                variants=variants,
                sizes=sizes,
            )
        if intent == 'greeting':
            self.last_reaction = '\U0001f44b'  # wave on greeting
            return self.reply_for('greeting', lang, shop=self.shop['shop']['name'])
        if intent == 'catalog':
            self.last_reaction = '\U0001f4cb'  # clipboard on catalog
            return self.reply_for('catalog', lang, catalog=self.catalog_text(lang))
        if intent == 'delivery':
            self.last_reaction = '\U0001f69a'  # truck on delivery question
            delay = (self.shop.get('delivery') or {}).get('delay') or 'TBD'
            pay = (self.shop.get('shop') or {}).get('payment') or ''
            payment = (' ' + pay + '.') if pay else ''
            return self.reply_for('delivery', lang, fees=self.fees_text(lang), delay=delay, payment=payment)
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
