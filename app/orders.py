from app.router import detect_intent, AR_RE

CITY_ALIASES = {
    'casa': 'Casablanca', 'casablanca': 'Casablanca', 'كازا': 'Casablanca', 'الدار البيضاء': 'Casablanca',
    'rabat': 'Rabat', 'الرباط': 'Rabat',
    'marrakech': 'Marrakech', 'مراكش': 'Marrakech',
    'tanger': 'Tanger', 'طنجة': 'Tanger',
    'agadir': 'Agadir', 'اكادير': 'Agadir', 'أكادير': 'Agadir',
    'fes': 'Fes', 'fès': 'Fes', 'فاس': 'Fes',
}

PROMPTS = {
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
        'en': 'Your order:\n- {qty} x {product} ({size})\n- Name: {name}\n- Phone: {phone}\n- City: {city}\n- Total: {total} DH (delivery {fee} DH included)\n- Cash on delivery\nDo you confirm? (yes / cancel)',
        'ar': 'الطلبية ديالك:\n- {qty} x {product} ({size})\n- السمية: {name}\n- التيليفون: {phone}\n- المدينة: {city}\n- المجموع: {total} درهم (منها التوصيل {fee} درهم)\n- الأداء عند الاستلام\nواش تأكد؟ (نعم / إلغاء)',
        'fr': 'Votre commande :\n- {qty} x {product} ({size})\n- Nom : {name}\n- Tel : {phone}\n- Ville : {city}\n- Total : {total} DH (livraison {fee} DH incluse)\n- Paiement a la livraison\nVous confirmez ? (oui / annuler)',
        'dz': 'Commande dyalek:\n- {qty} x {product} ({size})\n- Smiya: {name}\n- Nmero: {phone}\n- Mdina: {city}\n- Total: {total} DH (fih livraison {fee} DH)\n- Khalas m3a livraison (COD)\nWach confirmi? (oui / annuler)',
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
    STEPS = ['size', 'qty', 'name', 'phone', 'city', 'confirm']

    def __init__(self, product, lang, shop, next_id, size=None):
        self.product = product
        self.lang = lang
        self.shop = shop
        self.next_id = next_id
        self.data = {'product': product['name'], 'product_id': product['id']}
        # Size the customer already named in the order message is kept:
        # no point asking again.
        if size:
            self.data['size'] = size
            self.step_idx = 1
        else:
            self.step_idx = 0 if product['sizes'] else 1

    def t(self, key, **kw):
        return PROMPTS[key][self.lang].format(**kw)

    def fee_for(self, city):
        return self.shop['delivery'].get(city, self.shop['delivery']['autre'])

    def start(self):
        if self.data.get('size'):
            return self.t('qty')
        if self.product['sizes']:
            return self.t('size', sizes=' / '.join(self.product['sizes']))
        self.data['size'] = '-'
        return self.t('qty')

    def handle(self, text):
        t = text.strip()
        if AR_RE.search(t):
            self.lang = 'ar'  # customer switched to Arabic script mid-order
        if detect_intent(t) == 'cancel':
            return self.t('cancelled'), 'cancelled'
        cur = self.STEPS[self.step_idx]

        if cur == 'size':
            size = t.upper()
            if size not in self.product['sizes']:
                return self.t('bad_size', sizes=' / '.join(self.product['sizes'])), False
            self.data['size'] = size
            self.step_idx = 1
            return self.t('qty'), False

        if cur == 'qty':
            digits = ''.join(ch for ch in t if ch.isdigit())
            self.data['qty'] = int(digits) if digits and int(digits) > 0 else 1
            self.step_idx = 2
            return self.t('name'), False

        if cur == 'name':
            if len(t) < 2:
                return self.t('name'), False
            self.data['name'] = t
            self.step_idx = 3
            return self.t('phone'), False

        if cur == 'phone':
            digits = ''.join(ch for ch in t if ch.isdigit())
            if len(digits) < 9:
                return self.t('bad_phone'), False
            self.data['phone'] = digits
            self.step_idx = 4
            return self.t('city'), False

        if cur == 'city':
            city = CITY_ALIASES.get(t.lower(), t.title())
            self.data['city'] = city
            self.data['delivery_fee'] = self.fee_for(city)
            self.data['total'] = self.data['qty'] * self.product['price'] + self.data['delivery_fee']
            self.step_idx = 5
            return self.t('summary', qty=self.data['qty'], product=self.product['name'],
                          size=self.data.get('size', '-'), name=self.data['name'],
                          phone=self.data['phone'], city=city,
                          total=self.data['total'], fee=self.data['delivery_fee']), False

        if cur == 'confirm':
            # Only an explicit yes confirms; anything else re-asks instead of
            # silently placing (or losing) the order.
            if detect_intent(t) != 'confirm':
                return self.t('reask'), False
            self.data['order_id'] = self.next_id
            self.data['status'] = 'NEW'
            return self.t('done', order_id=self.next_id), 'done'

        return self.t('cancelled'), 'cancelled'
