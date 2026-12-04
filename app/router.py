import re

AR_RE = re.compile(r'[\u0600-\u06FF]')

FR_HINTS = set("""
bonjour salut prix combien commander livraison merci vous avec pour des les est
veux quel quelle quels quelles delai taille couleur adresse ville annuler
confirmer oui coute coute possible parler humain avez vendez quoi
comme beaucoup je une bonsoir
""".split())

DZ_HINTS = set("""
bghit bghiti nchri ncommandi chno ch7al chhal fin wach dyal dyalek dyali dyalna
kayn kayna hada hadi hadak bezaf bzaf wakha daba 3la 3and 3ndkom smiya l9yas
taman nmero mdina 3afak ghadi mzyan kifach bslama lia 3liya bik m3a wla wlla
bach seft sefti tcommandi t3ref sat mabghit mabghitch nhder nehder salam slm
""".split())

EN_HINTS = set("""
hello hi hey price much cost buy order want products sell have delivery
shipping deliver time days catalog thanks thank please yes cancel
track status size what how do you the is are can i my your human agent someone
""".split())

RULES = [
    ('cancel', [
        r'\bannul', r'\bcancel\b', r'\bmabghit', r'\bma\s*bghit',
        'سالي', 'بلغي', 'إلغاء',
    ]),
    ('track', [
        r'\bsuivi\b', r'\btrack', r'\bma\s+commande\b', r'\bo[uù]\s+est\b',
        r'\bfin\s+w?s?la?t?\b', r'\bwslat', r'\bwsalat', r'\bwsil\b',
        r'\bcommande\s+dyali\b', 'فين وصلات', 'فين طلبي', 'وصلات', 'طلبيتي',
    ]),
    ('complaint', [
        r'\bmochkil', r'\bmochkel', r'\bmushkil', r'\bproblem', r'\bplainte\b',
        r'\bma3andich\b', r'\bma3ajebtni\b', r'\bghlat\b', r'\bkharaj\b',
        r'\bd[ée][çc]', r'\bmauvais\b', r'\bbad\b', r'\bbroken\b',
        'مشكل', 'مشكلة', 'شكاية', 'معجبتنيش', 'خرج',
    ]),
    ('price', [
        r'\bprix\b', r'\bcombien\b', r'\bco[ûu]te\b', r'\bch7al\b', r'\bchhal\b',
        r'\btaman\b', r'\btarif\b', r'\bprice\b', r'\bhow much\b', r'\bcost\b',
        'شحال', 'ثمن', 'بشحال',
    ]),
    ('delivery', [
        r'\blivraison\b', r'\blivrez\b', r'\blivrer\b', r'\bdelivery\b',
        r'\bd[ée]lai\b', r'\bkatlivr', r'\btwsil\b', 'توصيل', 'توصل',
    ]),
    ('catalog', [
        r'\bcatalog', r'\bproduits?\b', r'\bcollection\b',
        r'\bvous\s+(avez|vendez)\b', r'\bchno\s+kayn\b', r'\bwach\s+kayn\b',
        r'\bchno\s+3and', r'\b3ndkom\b', r'\bwhat do you (have|sell)\b',
        r'\b3tini\b', r'\b3awtani\b',
        'شنو كاين', 'واش كاين', 'كتبيعو', 'شنو عندك', 'كاطالوغ', 'كاطالووغ', 'كتالوغ', 'الكاتالوغ', 'عطيني',
    ]),
    ('human', [
        r'\bhumain\b', r'\bparler\b', r'\bagent\b', r'\bresponsable\b',
        r'\bquelqu', r'\bbnadem\b', r'\bnhder\b', r'\bnehder\b', r'\bmoul\b',
        'بنادم', 'نضر مع', 'مول المحل',
    ]),
    ('order', [
        r'\bbghit\s+n', r'\bnchri\b', r'\bncommand', r'\bcommand(er|e)\b',
        r'\bacheter\b', r'\bj.ach[èe]te\b', r'\bbuy\b', r'\border\b', r'\bi want\b',
        'بغيت نشري', 'نطلب', 'بغيت نطلب',
    ]),
    ('thanks', [
        r'\bmerci\b', r'\bchou?kran\b', r'\bchokran\b', r'\bthanks?\b',
        r'\bbaraka\b', 'شكرا', 'الله يخليك',
    ]),
    ('greeting', [
        r'\bsalam\b', r'\bslm\b', r'\bsalut\b', r'\bbonjour\b', r'\bbonsoir\b',
        r'\bcc\b', r'\bhello\b', r'\bhi\b', r'\blabas', 'السلام', 'سلام', 'مرحبا',
    ]),
    ('confirm', [
        r'\boui\b', r'\bok\b', r'\byes\b', r'\bwak?ha\b', r'\bd.accord\b',
        r'\bconfirm', 'نعم', 'أكد',
    ]),
]

def detect_lang(text):
    if AR_RE.search(text):
        return 'ar'
    toks = set(re.findall(r"[a-zàâäéèêëîïôöùûüç']+", text.lower()))
    # Darija (Arabizi) first: Darija messages borrow French words like "taille"
    # and "commande"; a French reply to a Darija message reads as not listening.
    if toks & DZ_HINTS:
        return 'dz'
    if toks & FR_HINTS:
        return 'fr'
    if toks & EN_HINTS:
        return 'en'
    return 'dz'

def detect_intent(text):
    t = text.lower()
    for intent, patterns in RULES:
        for p in patterns:
            if p.startswith('\\') or '\\b' in p:
                if re.search(p, t):
                    return intent
            else:
                if p in t:
                    return intent
    return 'fallback'

QUESTION_RE = re.compile(
    r"(^\s*(xnu|chno|chnu|ch7al|chhal|fin|wach|wash|3lach|kifach|chno|combien|quel|quels|quelle|quelles|"
    r"pourquoi|comment|what|which|how|why|where|when|who|est-ce)\b)"
    r"|(\?\s*$)"
    r"|(\b(do you|is there|are there|est ce|ma3and|walo|wolan)\b)"
    r"|(\b(ma)?jawbtini)"
    r"|(\bkay(n|na|nin|nna|nou)\b)", re.I)

def looks_like_question(text):
    """Mid-order, a question is not an answer: pause the flow and answer it.
    Trigger words are safe inside order steps because real answers there are
    a size, a number, a name, a phone or a city - none of these patterns."""
    return bool(QUESTION_RE.search(text))

SIZE_RE = re.compile(r'\b(XXXL|XXL|XL|XS|S|M|L)\b', re.I)

def find_size(text, sizes):
    """A size word from the message, validated against the product's sizes."""
    m = SIZE_RE.search(text)
    if not m:
        return None
    s = m.group(1).upper()
    return s if s in sizes else None

def product_brand(prod):
    """The product's brand, whitespace-normalised, or '' when the catalogue
    has none (absent, empty, None). Brand is optional and never guessed."""
    return ' '.join(str(prod.get('brand') or '').split())

def product_label(prod):
    """Display name for customer replies: 'Casquette (Brand)' when the
    catalogue has a brand, the plain name otherwise."""
    brand = product_brand(prod)
    return '%s (%s)' % (prod['name'], brand) if brand else prod['name']

def find_product(text, products):
    t = text.lower()
    for prod in products:
        for kw in prod['keywords']:
            if kw.lower() in t:
                return prod
    return None

REPLIES = {
    'greeting': {
        'en': 'Hello! Welcome to {shop}. Send "catalog" to see our products, or ask for the price of any item.',
        'ar': 'وعليكم السلام! مرحبا بيك ف {shop}. باش نشوفو الكاطالوغ صيفط "كاطالوغ"، ولا سول على ثمن أي منتج.',
        'fr': 'Bonjour ! Bienvenue chez {shop}. Envoyez "catalogue" pour voir nos produits, ou demandez le prix d\'un article.',
        'dz': 'Salam! Merhba bik f {shop}. Seft "catalogue" bach tchof les produits, wla sawel 3la taman dyal ay produit.',
    },
    'catalog': {
        'en': 'Here is our catalog:\n{catalog}\nSend a product name for its price or to order.',
        'ar': 'ها الكاطالوغ ديالنا:\n{catalog}\nصيفط سمية المنتج باش تعرف الثمن ولا تطلب.',
        'fr': 'Voici notre catalogue :\n{catalog}\nEnvoyez le nom d\'un produit pour le prix ou pour commander.',
        'dz': 'Ha catalogue dyalna:\n{catalog}\nSeft smiya dyal produit bach t3ref taman wla tcommandi.',
    },
    'price_none': {
        'en': 'Which product do you want the price of? Example: "how much is the jeans?"',
        'ar': 'شكون المنتج اللي بغيتي تعرف الثمن ديالو؟ مثال: "شحال ثمن الجينز؟"',
        'fr': 'Quel produit voulez-vous ? Exemple : "c\'est combien le jean ?"',
        'dz': 'Chkoun produit li bghiti t3ref taman dyalo? Matilan: "chhal jeans?"',
    },
    'price': {
        'en': '{label}: {price} DH.{sizes}\nTo order send: "I want to buy {name}"',
        'ar': '{label}: {price} درهم.{sizes}\nباش تطلب صيفط: "بغيت نشري {name}"',
        'fr': '{label} : {price} DH.{sizes}\nPour commander envoyez : "je veux commander {name}"',
        'dz': '{label}: {price} DH.{sizes}\nBach tcommandi seft: "bghit nchri {name}"',
    },
    'delivery': {
        'en': 'We deliver everywhere in Morocco:\n{fees}\nDelay: {delay}. Cash on delivery (COD).',
        'ar': 'التوصيل كاين لجميع المدن:\n{fees}\nالمدة: {delay}. الأداء عند الاستلام (COD).',
        'fr': 'Livraison partout au Maroc :\n{fees}\nDelai : {delay}. Paiement a la livraison (COD).',
        'dz': 'Livraison kayna l ga3 les villes:\n{fees}\nModa: {delay}. Khalas m3a livraison (COD).',
    },
    'order_none': {
        'en': 'What would you like to order? Send the product name.',
        'ar': 'شنو بغيتي تطلب؟ شوف الكاطالوغ وصيفط سمية المنتج.',
        'fr': 'Que voulez-vous commander ? Envoyez le nom du produit.',
        'dz': 'Chno bghiti tcommandi? Seft smiya dyal produit.',
    },
    'track': {
        'en': 'To track your order, send the name and phone number you used.',
        'ar': 'باش نتبع الطلبية ديالك، صيفط سميتك ورقم التيليفون اللي طلبتي بيهم.',
        'fr': 'Pour suivre votre commande, envoyez le nom et le numero utilises lors de la commande.',
        'dz': 'Bach ttabe3 commande dyalek, seft smitek w nmero li commanditi bih.',
    },
    'human': {
        'en': 'No problem, the shop owner will reply here as soon as possible. {phone}',
        'ar': 'واخا، غادي يجاوبك مول المحل هنا في أقرب وقت. {phone}',
        'fr': 'Pas de souci, le responsable va vous repondre ici au plus vite. {phone}',
        'dz': 'Wakha, moul lm7al ghadi ijawbek hna fi a9rab wa9t. {phone}',
    },
    'thanks': {
        'en': 'You\'re welcome, anytime!',
        'ar': 'مرحبا بيك في أي وقت!',
        'fr': 'Avec plaisir, a bientot !',
        'dz': 'Merhba bik f ay wa9t!',
    },
    'cancel_none': {
        'en': 'No order in progress. Send "I want to buy" + a product to start.',
        'ar': 'ما كاين حتى طلب جاري دابا. صيفط "بغيت نشري" + المنتج باش تبدا.',
        'fr': 'Aucune commande en cours. Envoyez "je veux commander" + le produit pour commencer.',
        'dz': 'Ma kayn 7ta commande daba. Seft "bghit nchri" + produit bach tbedda.',
    },
    'fallback': {
        'en': 'Sorry, I did not understand. You can ask for: the catalog, a price, delivery, or order a product.',
        'ar': 'سمح ليا، ما فهمتش. تقدر تسول على: الكاطالوغ، الثمن، التوصيل، ولا تطلب منتج.',
        'fr': 'Desole, je n\'ai pas compris. Vous pouvez demander : le catalogue, un prix, la livraison, ou commander un produit.',
        'dz': 'Smeh lia, ma fhemtch. T9der tsawel 3la: catalogue, taman, livraison, wla tcommandi produit.',
    },
    'voice_fail': {
        'en': 'Sorry, I could not understand the voice note. Please send it as text.',
        'ar': 'سمح ليا، ما فهمتش الرسالة الصوتية مزيان. عاود كتبها ليا بالنص.',
        'fr': 'Desole, je n\'ai pas bien compris le message vocal. Envoyez-le en texte.',
        'dz': 'Smeh lia, ma fhemtchch message vocal mzyan. 3awed ktebha lia bennas.',
    },
    'voice_off': {
        'en': 'Voice messages are not enabled yet. Please send your message as text.',
        'ar': 'الرسائل الصوتية ما مفعلينش دابا. صيفط رسالتك بالنص.',
        'fr': 'Les messages vocaux ne sont pas encore actives. Envoyez votre message en texte.',
        'dz': 'Les messages vocaux mazal ma mf3lin. Seft message dyalek bennas.',
    },
}
