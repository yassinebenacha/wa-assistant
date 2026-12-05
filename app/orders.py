import re
from app.router import (
    AR_RE,
    detect_intent,
    find_size,
    find_variant,
    format_money,
    looks_like_question,
    product_brand,
    product_label,
    shop_currency,
)

CITY_ALIASES = {
    'meknes': 'Meknes', 'meknès': 'Meknes', 'مكناس': 'Meknes',
    'kenitra': 'Kenitra', 'القنيطرة': 'Kenitra',
    'tetouan': 'Tetouan', 'تطوان': 'Tetouan',
    'oujda': 'Oujda', 'وجدة': 'Oujda',
    'safi': 'Safi', 'اسفي': 'Safi', 'آسفي': 'Safi',
    'el jadida': 'El Jadida', 'eljadida': 'El Jadida', 'الجديدة': 'El Jadida',
    'nador': 'Nador', 'الناظور': 'Nador',
    'beni mellal': 'Beni Mellal', 'بني ملال': 'Beni Mellal',
    'khemisset': 'Khemisset', 'الخميسات': 'Khemisset',
    'taza': 'Taza', 'تازة': 'Taza',
    'settat': 'Settat', 'سطات': 'Settat',
    'mohammedia': 'Mohammedia', 'المحمدية': 'Mohammedia',
    'essaouira': 'Essaouira', 'الصويرة': 'Essaouira',
    'laayoune': 'Laayoune', 'العيون': 'Laayoune',
    'dakhla': 'Dakhla', 'الداخلة': 'Dakhla',
    'ouarzazate': 'Ouarzazate', 'ورزازات': 'Ouarzazate',
    'sale': 'Sale', 'salé': 'Sale', 'سلا': 'Sale',
    'temara': 'Temara', 'تمارة': 'Temara',
    'berrechid': 'Berrechid', 'برشيد': 'Berrechid',
    'khouribga': 'Khouribga', 'خريبكة': 'Khouribga',
    'al hoceima': 'Al Hoceima', 'الحسيمة': 'Al Hoceima',
    'casa': 'Casablanca', 'casablanca': 'Casablanca', 'كازا': 'Casablanca', 'الدار البيضاء': 'Casablanca',
    'rabat': 'Rabat', 'الرباط': 'Rabat',
    'marrakech': 'Marrakech', 'مراكش': 'Marrakech',
    'tanger': 'Tanger', 'طنجة': 'Tanger',
    'agadir': 'Agadir', 'اكادير': 'Agadir', 'أكادير': 'Agadir',
    'fes': 'Fes', 'fès': 'Fes', 'فاس': 'Fes',
}

PROMPTS = {
    'variant': {
        'en': 'Which variant/color would you like? ({variants})',
        'ar': 'شنو اللون ولا النوع اللي بغيتي؟ ({variants})',
        'fr': 'Quelle variante / couleur souhaitez-vous ? ({variants})',
        'dz': 'Chno loun wla variante li bghiti? ({variants})',
    },
    'bad_variant': {
        'en': 'That variant is not available. Choose: {variants}',
        'ar': 'هاد النوع ما كاينش. المتوفر: {variants}',
        'fr': 'Cette variante n\'est pas disponible. Choix : {variants}',
        'dz': 'Had variante ma kaynach. Li kaynin: {variants}',
    },
    'size': {
        'en': 'Which size? ({sizes})',
        'ar': 'شحال المقاس؟ ({sizes})',
        'fr': 'Quelle taille ? ({sizes})',
        'dz': 'Chhal l9yas? ({sizes})',
    },
    'qty': {
        'en': 'How many would you like?',
        'ar': 'شحال من واحد بغيتي؟',
        'fr': 'Combien d\'exemplaires ?',
        'dz': 'Chhal men wa7ed bghiti?',
    },
    'name': {
        'en': 'What is your full name?',
        'ar': 'شنو سميتك الكاملة؟',
        'fr': 'Quel est votre nom complet ?',
        'dz': 'Chno smitek kamla?',
    },
    'phone': {
        'en': 'What is your phone number?',
        'ar': 'شنو رقم التيليفون ديالك؟',
        'fr': 'Quel est votre numero de telephone ?',
        'dz': 'Chno nmero dyalek?',
    },
    'city': {
        'en': 'Which city for delivery?',
        'ar': 'فين كاينة الليفريزون؟ (المدينة)',
        'fr': 'Dans quelle ville livrer ?',
        'dz': 'Fin livraison? (mdina)',
    },
    'summary': {
        'en': 'Your order:\n- {qty} x {product} ({size})\n- Name: {name}\n- Phone: {phone}\n- City/Zone: {city}\n- Total: {total_fmt} (delivery {fee_fmt} included){payment_line}\nDo you confirm? (yes / cancel)',
        'ar': 'الطلبية ديالك:\n- {qty} x {product} ({size})\n- السمية: {name}\n- التيليفون: {phone}\n- المدينة: {city}\n- المجموع: {total_fmt} (منها التوصيل {fee_fmt}){payment_line}\nواش تأكد؟ (نعم / إلغاء)',
        'fr': 'Votre commande :\n- {qty} x {product} ({size})\n- Nom : {name}\n- Tel : {phone}\n- Ville / Zone : {city}\n- Total : {total_fmt} (livraison {fee_fmt} incluse){payment_line}\nVous confirmez ? (oui / annuler)',
        'dz': 'Commande dyalek:\n- {qty} x {product} ({size})\n- Smiya: {name}\n- Nmero: {phone}\n- Mdina / Zone: {city}\n- Total: {total_fmt} (fih livraison {fee_fmt}){payment_line}\nWach confirmi? (oui / annuler)',
    },
    'summary_tbd': {
        'en': 'Your order:\n- {qty} x {product} ({size})\n- Name: {name}\n- Phone: {phone}\n- City/Zone: {city}\n- Items subtotal: {total_fmt} (+ shipping fee to be confirmed){payment_line}\nDo you confirm? (yes / cancel)',
        'ar': 'الطلبية ديالك:\n- {qty} x {product} ({size})\n- السمية: {name}\n- التيليفون: {phone}\n- المدينة: {city}\n- مجموع المنتجات: {total_fmt} (+ مصاريف التوصيل سيتم تأكيدها){payment_line}\nواش تأكد؟ (نعم / إلغاء)',
        'fr': 'Votre commande :\n- {qty} x {product} ({size})\n- Nom : {name}\n- Tel : {phone}\n- Ville / Zone : {city}\n- Sous-total articles : {total_fmt} (+ frais de livraison a confirmer){payment_line}\nVous confirmez ? (oui / annuler)',
        'dz': 'Commande dyalek:\n- {qty} x {product} ({size})\n- Smiya: {name}\n- Nmero: {phone}\n- Mdina / Zone: {city}\n- Total produits: {total_fmt} (+ frais livraison ghadi ytconfirmaw){payment_line}\nWach confirmi? (oui / annuler)',
    },
    'done': {
        'en': 'Order received! Order number: #{order_id}. We will contact you soon to confirm. Thank you!',
        'ar': 'توصلنا بالطلبية ديالك! رقم الطلب: #{order_id}. غادي نتاصلو بيك قريب للتأكيد. شكرا!',
        'fr': 'Commande recue ! Numero : #{order_id}. On vous contacte vite pour confirmer. Merci !',
        'dz': 'Wslatna commande dyalek! Nmero: #{order_id}. Ghadi ntwaslo bik 9rib bach nconfirmiw. Chokran!',
    },
    'bad_size': {
        'en': 'That size is not available. Choose: {sizes}',
        'ar': 'هاد المقاس ما كاينش. المقاسات المتوفرة: {sizes}',
        'fr': 'Cette taille n\'existe pas. Tailles dispo : {sizes}',
        'dz': 'Had l9yas ma kaynch. L9yasat li kaynin: {sizes}',
    },
    'bad_name': {
        'en': 'That does not look like a name. Send just your name (first and last).',
        'ar': 'هادشي ما بانش سمية. صيفط غير سميتك (السمية واللقب).',
        'fr': 'Cela ne ressemble pas a un nom. Envoyez juste votre nom et prenom.',
        'dz': 'Hadchi ma banch smiya. Seft ghir smitek (smiya w laqab).',
    },
    'bad_city': {
        'en': 'I do not know that city. Send your delivery city (example: Casablanca).',
        'ar': 'ما عرفتش هاد المدينة. صيفط مدينة التوصيل (مثال: الدار البيضاء).',
        'fr': 'Ville inconnue. Envoyez votre ville de livraison (ex : Casablanca).',
        'dz': 'Ma 3reftch had mdina. Seft mdina dyal livraison (matal: Casablanca).',
    },
    'bad_phone': {
        'en': 'That phone number looks wrong. Try again (example: 0612345678)',
        'ar': 'رقم التيليفون ما صحيحش. عاود كتبو (مثال: 0612345678)',
        'fr': 'Numero invalide. Reessayez (ex : 0612345678)',
        'dz': 'Nmero ma s7i7ch. 3awed kteb (matal: 0612345678)',
    },
    'reask': {
        'en': 'Please confirm: reply "yes" to place the order, or "cancel".',
        'ar': 'أكد الطلبية: جاوب "نعم" باش تسالي، ولا "إلغاء".',
        'fr': 'Confirmez la commande : repondez "oui" ou "annuler".',
        'dz': 'Confirmi commande dyalek: jweeb "wakha" wla "annuler".',
    },
    'cancelled': {
        'en': 'Order cancelled. Anything else?',
        'ar': 'تإلغات الطلبية. إلا بغيتي تعاود، صيفط "بغيت نشري" + المنتج.',
        'fr': 'Commande annulee. Pour recommencer : "je veux commander" + le produit.',
        'dz': 'T-salat commande. Ila bghiti t3awed, seft "bghit nchri" + produit.',
    },
}

class OrderFlow:
    STEPS = ['variant', 'size', 'qty', 'name', 'phone', 'city', 'confirm']

    def __init__(self, product, lang, shop, next_id=None, size=None, variant=None):
        self.product = product
        self.lang = lang
        self.shop = shop
        self.next_id = next_id
        self.data = {
            'product': product['name'],
            'product_id': product['id'],
            'lang': lang,
            'currency': shop_currency(shop),
        }
        if product_brand(product):
            self.data['brand'] = product_brand(product)
        self._summary = None
        variants = product.get('variants') or []
        if variant:
            self.data['variant'] = variant
        elif len(variants) == 1:
            self.data['variant'] = variants[0]
        if size:
            self.data['size'] = size
        elif not product.get('sizes'):
            self.data['size'] = '-'

        if len(variants) > 1 and not self.data.get('variant'):
            self.step_idx = 0
        elif product.get('sizes') and not self.data.get('size'):
            self.step_idx = 1
        else:
            self.step_idx = 2

    def t(self, key, **kw):
        return PROMPTS[key][self.lang].format(**kw)

    def _next_step_after_variant(self):
        if self.product.get('sizes') and not self.data.get('size'):
            self.step_idx = 1
            return self.t('size', sizes=' / '.join(self.product['sizes']))
        self.data.setdefault('size', '-')
        self.step_idx = 2
        return self.t('qty')

    def fee_for(self, city):
        """Look up numeric delivery fee for city/zone, falling back to 'other'/'autre'.
        Returns None when the fee is unconfigured/blank (never treated as free)."""
        delivery = self.shop.get('delivery') or {}
        if city in delivery and city != 'delay':
            return delivery[city]
        cl = city.lower()
        for k, v in delivery.items():
            if k != 'delay' and k.lower() == cl:
                return v
        for fallback_key in ('other', 'autre'):
            if fallback_key in delivery:
                return delivery[fallback_key]
        return None

    def current_step(self):
        return self.STEPS[self.step_idx]

    def _display_product(self):
        label = product_label(self.product)
        if self.data.get('variant'):
            return '%s - %s' % (label, self.data['variant'])
        return label

    def draft_summary(self):
        parts = [self._display_product()]
        if self.data.get('size') and self.data['size'] != '-':
            parts.append('taille ' + self.data['size'])
        if self.data.get('qty'):
            parts.append('x%d' % self.data['qty'])
        return ', '.join(parts)

    def pending_prompt(self):
        """The question for the step the flow is waiting on - re-sent after a
        mid-order question has been answered."""
        cur = self.current_step()
        if cur == 'variant':
            return self.t('variant', variants=' / '.join(self.product.get('variants') or []))
        if cur == 'size':
            return self.t('size', sizes=' / '.join(self.product['sizes']))
        if cur == 'qty':
            return self.t('qty')
        if cur == 'name':
            return self.t('name')
        if cur == 'phone':
            return self.t('phone')
        if cur == 'city':
            return self.t('city')
        return self._summary or self.t('reask')

    def done_message(self, order_id):
        return self.t('done', order_id=order_id)

    def to_state(self):
        return {
            'flow_type': 'order',
            'step': self.current_step(),
            'data': {
                'product_id': self.product['id'],
                'lang': self.lang,
                'step_idx': self.step_idx,
                'data': dict(self.data),
                'summary': self._summary,
            },
        }

    @classmethod
    def from_state(cls, state, shop):
        payload = state.get('data') or {}
        pid = payload.get('product_id')
        prod = next((p for p in shop['products'] if p['id'] == pid), None)
        if not prod:
            return None
        lang = payload.get('lang', 'dz')
        flow = cls(prod, lang, shop)
        step_name = state.get('step')
        if step_name in cls.STEPS:
            flow.step_idx = cls.STEPS.index(step_name)
        else:
            step_idx = payload.get('step_idx')
            if isinstance(step_idx, int) and 0 <= step_idx < len(cls.STEPS):
                flow.step_idx = step_idx
        if isinstance(payload.get('data'), dict):
            flow.data = dict(payload['data'])
            flow.data.setdefault('lang', lang)
            flow.data.setdefault('currency', shop_currency(shop))
        flow._summary = payload.get('summary')
        return flow

    def start(self):
        cur = self.current_step()
        header = product_label(self.product) + '\n'
        if cur == 'variant':
            return header + self.t('variant', variants=' / '.join(self.product.get('variants') or []))
        if cur == 'size':
            return header + self.t('size', sizes=' / '.join(self.product['sizes']))
        self.data.setdefault('size', '-')
        return header + self.t('qty')

    def handle(self, text):
        t = text.strip()
        if AR_RE.search(t):
            self.lang = 'ar'  # customer switched to Arabic script mid-order
            self.data['lang'] = 'ar'
        if detect_intent(t) == 'cancel':
            return self.t('cancelled'), 'cancelled'
        cur = self.STEPS[self.step_idx]

        if cur == 'variant':
            variants = self.product.get('variants') or []
            matched = find_variant(t, variants)
            if not matched:
                # Allow exact case-insensitive match too
                for v in variants:
                    if v.lower() == t.lower():
                        matched = v
                        break
            if not matched:
                return self.t('bad_variant', variants=' / '.join(variants)), False
            self.data['variant'] = matched
            return self._next_step_after_variant(), False

        if cur == 'size':
            sizes = self.product.get('sizes') or []
            size = find_size(t, sizes)
            if not size:
                for s in sizes:
                    if s.upper() == t.upper():
                        size = s
                        break
            if not size:
                return self.t('bad_size', sizes=' / '.join(sizes)), False
            self.data['size'] = size
            self.step_idx = 2
            return self.t('qty'), False

        if cur == 'qty':
            digits = ''.join(ch for ch in t if ch.isdigit())
            self.data['qty'] = int(digits) if digits and int(digits) > 0 else 1
            self.step_idx = 3
            return self.t('name'), False

        if cur == 'name':
            has_ar = bool(AR_RE.search(t))
            valid_script = (
                bool(re.fullmatch(r"[\u0600-\u06FF\s'\-]{2,40}", t))
                if has_ar
                else bool(re.search(r'[aeiouyàâäéèêëîïôöùûü]', t, re.I))
            )
            if (len(t) < 2 or len(t) > 40 or len(t.split()) > 4
                    or any(ch.isdigit() for ch in t) or '?' in t or '؟' in t
                    or looks_like_question(t)
                    or not valid_script):
                return self.t('bad_name'), False
            self.data['name'] = t
            self.step_idx = 4
            return self.t('phone'), False

        if cur == 'phone':
            digits = ''.join(ch for ch in t if ch.isdigit())
            if len(digits) < 9:
                return self.t('bad_phone'), False
            self.data['phone'] = digits
            self.step_idx = 5
            return self.t('city'), False

        if cur == 'city':
            # 1. Configured shipping zone / city name in shop delivery table
            delivery = self.shop.get('delivery') or {}
            city = None
            for k in delivery:
                if k != 'delay' and k.lower() == t.lower():
                    city = k
                    break
            # 2. Known Moroccan city aliases
            if not city:
                city = CITY_ALIASES.get(t.lower())
            # 3. Plausible city / country name (Arabic script, or Latin letters with a vowel)
            if not city:
                if AR_RE.search(t) and re.fullmatch(r"[\u0600-\u06FF\s'\-]{2,30}", t):
                    city = t
                elif re.fullmatch(r"[A-Za-zÀ-ÿ' \-]{2,25}", t) and re.search(r'[aeiouyàâäéèêëîïôöùûü]', t, re.I):
                    city = t.title()
                else:
                    return self.t('bad_city'), False
            self.data['city'] = city
            cur_code = shop_currency(self.shop)
            self.data['currency'] = cur_code
            fee = self.fee_for(city)
            subtotal = round(self.data['qty'] * float(self.product['price']), 2)
            payment_info = (self.shop.get('shop', {}).get('payment') or '').strip()
            payment_line = ('\n- ' + payment_info) if payment_info else ''
            self.step_idx = 6
            if fee is None:
                self.data['delivery_fee'] = None
                self.data['total'] = subtotal
                self._summary = self.t(
                    'summary_tbd',
                    qty=self.data['qty'],
                    product=self._display_product(),
                    size=self.data.get('size', '-'),
                    name=self.data['name'],
                    phone=self.data['phone'],
                    city=city,
                    total_fmt=format_money(self.data['total'], cur_code, self.lang),
                    payment_line=payment_line,
                )
            else:
                fee_val = round(float(fee), 2)
                self.data['delivery_fee'] = fee_val
                self.data['total'] = round(subtotal + fee_val, 2)
                self._summary = self.t(
                    'summary',
                    qty=self.data['qty'],
                    product=self._display_product(),
                    size=self.data.get('size', '-'),
                    name=self.data['name'],
                    phone=self.data['phone'],
                    city=city,
                    total_fmt=format_money(self.data['total'], cur_code, self.lang),
                    fee_fmt=format_money(fee_val, cur_code, self.lang),
                    payment_line=payment_line,
                )
            return self._summary, False

        if cur == 'confirm':
            # Only an explicit yes confirms; anything else re-asks instead of
            # silently placing (or losing) the order.
            if detect_intent(t) != 'confirm':
                return self.t('reask'), False
            self.data['status'] = 'NEW'
            if self.next_id is not None:
                self.data['order_id'] = self.next_id
                return self.done_message(self.next_id), 'done'
            return '', 'done'

        return self.t('cancelled'), 'cancelled'
