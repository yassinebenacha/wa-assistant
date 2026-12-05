"""Conversation memory: the bot keeps per-user context across messages.
Reproduces the real WhatsApp conversation from Dec 3 where the bot lost the
product between turns, answered in the wrong language and re-dumped the
catalogue instead of advancing the order."""
import pytest
from app.handler import Bot, DEMO_DATA_PATH, load_shop
from app.store import LocalJSONStore


def make_bot(tmp_path):
    return Bot(shop=load_shop(DEMO_DATA_PATH), store=LocalJSONStore(str(tmp_path / 'orders.json')))


def test_bare_product_mention_gives_price_not_catalogue(tmp_path):
    bot = make_bot(tmp_path)
    reply = bot.handle('212600', 'tshirt basique')
    assert 'T-shirt basique' in reply and '79' in reply
    assert 'Pull en laine' not in reply  # no catalogue dump


def test_order_with_only_size_keeps_product_from_context(tmp_path):
    bot = make_bot(tmp_path)
    bot.handle('212600', 'tshirt basique')          # establishes the product
    reply = bot.handle('212600', 'bghit nchri taille XL')
    # order started, size XL already kept: bot asks quantity, NOT "which product?"
    assert 'wa7ed' in reply or 'exemplaires' in reply or 'How many' in reply
    assert 'smiya dyal produit' not in reply
    # and it answered in Darija, not French
    assert 'Que voulez-vous' not in reply


def test_full_darija_order_end_to_end(tmp_path):
    bot = make_bot(tmp_path)
    assert 'T-shirt basique' in bot.handle('212600', 'كاطالووغ')          # catalogue
    r = bot.handle('212600', 'T-shirt basique : 79')                     # echoes the product line
    assert 'T-shirt basique' in r and '79' in r
    r = bot.handle('212600', 'bghit nchri taille XL')                    # order, size included
    assert 'wa7ed' in r
    r = bot.handle('212600', '1')                                        # qty
    assert 'smitek' in r
    r = bot.handle('212600', 'Yassine Test')                             # name
    assert 'nmero' in r.lower() or 'Nmero' in r
    r = bot.handle('212600', '0696545641')                               # phone
    assert 'Mdina' in r or 'mdina' in r.lower()
    r = bot.handle('212600', 'casa')                                     # city -> summary
    assert 'XL' in r and 'T-shirt basique' in r and 'Total' in r
    r = bot.handle('212600', 'wakha')                                    # confirm
    assert '#' in r and ('Wslatna' in r or 'reçue' in r or 'received' in r)
    orders = bot.store.today()
    assert len(orders) == 1
    o = orders[0]
    assert o['product'] == 'T-shirt basique' and o['size'] == 'XL'
    assert o['phone'] == '0696545641' and o['city'] == 'Casablanca'


def test_hada_points_at_last_product_after_order_none(tmp_path):
    bot = make_bot(tmp_path)
    r = bot.handle('212601', 'bghit nchri')       # no product, no context: ask which
    assert 'produit' in r or 'smiya' in r
    r = bot.handle('212601', 'tshirt basique')    # the answer -> order starts
    assert 'l9yas' in r or 'size' in r.lower() or 'taille' in r.lower()


def test_hada_after_price_question_starts_from_context(tmp_path):
    bot = make_bot(tmp_path)
    bot.handle('212602', 'chhal taman dial tshirt?')  # product in context
    r = bot.handle('212602', 'bghit nchri hada')      # "I want to buy this one"
    assert 'wa7ed' in r or 'l9yas' in r or 'taille' in r.lower()
    assert 'Que voulez-vous' not in r and 'smiya dyal produit' not in r


def test_context_expires_after_a_few_turns(tmp_path):
    bot = make_bot(tmp_path)
    bot.handle('212603', 'tshirt basique')
    for i in range(5):  # unrelated small talk pushes the product out of context
        bot.handle('212603', 'chokran bzaf')
    r = bot.handle('212603', 'bghit nchri')
    assert 'produit' in r or 'smiya' in r  # now it must ask again


def test_confirm_requires_yes(tmp_path):
    bot = make_bot(tmp_path)
    bot.handle('212604', 'bghit nchri tshirt')
    bot.handle('212604', 'XL')
    bot.handle('212604', '2')
    bot.handle('212604', 'Test Name')
    bot.handle('212604', '0612345678')
    bot.handle('212604', 'Rabat')
    r = bot.handle('212604', 'hmm ma3rftch')  # not a yes
    assert '#' not in r or 'confirm' in r.lower() or 'Confirmi' in r
    assert bot.store.today() == []            # nothing placed
    r = bot.handle('212604', 'wakha')
    assert '#' in r
    assert len(bot.store.today()) == 1


def test_midorder_question_pauses_answers_resumes(tmp_path, monkeypatch):
    """The Dec 3 casquette test: a brand question at the qty step must be
    answered (LLM, catalogue+order context), then the pending step re-asked."""
    import app.llm as L
    seen = {}
    def fake_answer(text, shop, history=None):
        seen['text'] = text
        seen['history'] = history
        return 'Les marques dispo: Adidas, Nike.'  # grounded in real run by catalog
    monkeypatch.setattr(L, 'answer', fake_answer)
    bot = make_bot(tmp_path)
    bot.handle('212605', 'wakha bghit casquette')
    r = bot.handle('212605', 'xnu jesmarque li kaynin')   # question at qty step
    assert 'Les marques dispo' in r                        # question answered
    assert 'wa7ed' in r                                    # pending step re-asked
    assert any('casquette' in str(h).lower() or 'Casquette' in str(h) for h in seen['history'])
    assert '212605' in bot.sessions                        # flow still alive
    r = bot.handle('212605', 'majawbtinix xnu les marque d casqwute li kaynin')
    assert 'Les marques dispo' in r and 'wa7ed' in r       # complaint-question also answered, NOT stored as an answer
    r = bot.handle('212605', '2')                          # order resumes
    assert 'smitek' in r


def test_gibberish_name_rejected(tmp_path):
    bot = make_bot(tmp_path)
    bot.handle('212606', 'bghit nchri casquette')
    bot.handle('212606', '1')
    r = bot.handle('212606', 'xnu les marque')            # question-shaped name
    assert 'smiya' in r.lower() or 'smitek' in r
    r = bot.handle('212606', 'majawbtinix xnu les marque d casqwute li kaynin')
    assert 'smiya' in r.lower()                            # long sentence not stored as name
    r = bot.handle('212606', 'Karim Test')
    assert 'nmero' in r.lower()                            # real name accepted


def test_gibberish_city_rejected(tmp_path):
    bot = make_bot(tmp_path)
    bot.handle('212607', 'bghit nchri casquette')
    bot.handle('212607', '1')
    bot.handle('212607', 'Karim Test')
    bot.handle('212607', '0612345678')
    r = bot.handle('212607', 'bbfjf')                      # no vowels: not a city
    assert 'mdina' in r.lower() or 'city' in r.lower() or 'ville' in r.lower()
    assert bot.store.today() == []
    r = bot.handle('212607', 'casa')
    assert 'Total' in r                                    # real city passes


def test_owner_command_still_works_and_non_owner_ignored(tmp_path):
    bot = make_bot(tmp_path, owner=True) if False else make_bot(tmp_path)
    bot.owner_phone = '212696545641'
    bot.handle('212608', 'bghit nchri casquette')
    bot.handle('212608', '1')
    bot.handle('212608', 'Karim Test')
    bot.handle('212608', '0612345678')
    bot.handle('212608', 'casa')
    bot.handle('212608', 'wakha')
    r = bot.handle('212608', 'status #1 CANCELLED')       # not the owner: ignored
    assert bot.store.today()[0]['status'] == 'NEW'
    r = bot.handle('212696545641', 'status #1 CANCELLED')  # the owner: applied
    assert 'CANCELLED' in r
    assert bot.store.today()[0]['status'] == 'CANCELLED'


def test_arabic_names_cities_and_midorder_questions_work(tmp_path, monkeypatch):
    """Reproduces the Dec 5 live WhatsApp bug: Arabic names like 'ياسين بن عشى'
    were rejected by the Latin-vowel check, and Arabic mid-order complaints like
    'مسولتينيش على طاي لي بغييت' were not recognized as questions."""
    import app.llm as L
    monkeypatch.setattr(L, 'answer', lambda text, shop, history=None: 'هاد المنتج ما فيهش مقاس، غير الألوان.')

    bot = Bot(store=LocalJSONStore(str(tmp_path / 'nexora_ar.json')))
    start = bot.handle('212609', 'بغيت نشري Sony WF-C510')
    assert 'Sony WF-C510' in start                         # echoes product name on start
    assert 'Black' in start

    bot.handle('212609', 'black')
    bot.handle('212609', '2')

    # Mid-order Arabic complaint/question pauses, answers via LLM, and re-asks name
    mid = bot.handle('212609', 'مسولتينيش على طاي لي بغييت')
    assert 'ما فيهش مقاس' in mid and 'سميتك' in mid

    # Arabic full name accepted (no Latin vowels required)
    ask_phone = bot.handle('212609', 'ياسين بن عشى')
    assert 'التيليفون' in ask_phone
    bot.handle('212609', '0612345678')

    # Arabic city not in CITY_ALIASES also accepted
    summary = bot.handle('212609', 'تيزنيت')
    assert 'ياسين بن عشى' in summary and 'تيزنيت' in summary
    done = bot.handle('212609', 'نعم')
    assert '#1' in done
    assert bot.store.get(1)['name'] == 'ياسين بن عشى'
    assert bot.store.get(1)['city'] == 'تيزنيت'

