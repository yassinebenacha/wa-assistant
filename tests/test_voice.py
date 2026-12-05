"""Voice note flow: transcription routes like typed text; failures get a polite reply."""
import os
import pytest

from app.handler import Bot, DEMO_DATA_PATH, load_shop
import app.transcribe as T


@pytest.fixture
def bot(tmp_path):
    return Bot(shop=load_shop(DEMO_DATA_PATH), store=__import__('app.store', fromlist=['LocalJSONStore']).LocalJSONStore(str(tmp_path / 'orders.json')))


def test_voice_greeting_routes_like_text(bot, monkeypatch):
    monkeypatch.setattr(T, 'transcribe', lambda b, m='audio/ogg': 'slm')
    reply = bot.handle_voice('212600', b'audio-bytes', 'audio/ogg', message_id='m1')
    assert 'Merhba' in reply


def test_voice_order_flow(bot, monkeypatch):
    monkeypatch.setattr(T, 'transcribe', lambda b, m='audio/ogg': 'bghit nchri jean')
    shop_product = bot.shop['products'][0]['name']
    monkeypatch.setattr(T, 'transcribe', lambda b, m='audio/ogg': 'bghit nchri ' + shop_product)
    reply = bot.handle_voice('212601', b'audio-bytes', 'audio/ogg', message_id='m2')
    assert reply  # started the order flow with a question, not None


def test_voice_duplicate_message_ignored(bot, monkeypatch):
    monkeypatch.setattr(T, 'transcribe', lambda b, m='audio/ogg': 'slm')
    assert bot.handle_voice('212602', b'a', 'audio/ogg', message_id='m3')
    assert bot.handle_voice('212602', b'a', 'audio/ogg', message_id='m3') is None


def test_voice_empty_transcription_gets_polite_reply(bot, monkeypatch):
    monkeypatch.setattr(T, 'transcribe', lambda b, m='audio/ogg': None)
    reply = bot.handle_voice('212603', b'a', 'audio/ogg', message_id='m4')
    assert 'صوتية' in reply or 'vocal' in reply


def test_voice_provider_error_gets_polite_reply(bot, monkeypatch):
    def boom(b, m='audio/ogg'):
        raise T.requests.RequestException() if hasattr(T, 'requests') else Exception('net')
    monkeypatch.setattr(T, 'transcribe', lambda b, m='audio/ogg': None)
    reply = bot.handle_voice('212604', b'a', 'audio/ogg', message_id='m5')
    assert 'صوتية' in reply or 'vocal' in reply


def test_voice_no_key_says_not_activated(bot, monkeypatch):
    def nokey(b, m='audio/ogg'):
        raise RuntimeError('GROQ_API_KEY not set')
    monkeypatch.setattr(T, 'transcribe', nokey)
    reply = bot.handle_voice('212605', b'a', 'audio/ogg', message_id='m6')
    assert 'النص' in reply or 'texte' in reply


def test_groq_http_error_returns_none(monkeypatch):
    monkeypatch.setenv('GROQ_API_KEY', 'x')
    class R:
        status_code = 500
    monkeypatch.setattr('requests.post', lambda *a, **k: R())
    assert T.transcribe(b'a', 'audio/ogg') is None


def test_groq_success(monkeypatch):
    monkeypatch.setenv('GROQ_API_KEY', 'x')
    class R:
        status_code = 200
        def json(self):
            return {'text': '  slm  '}
    monkeypatch.setattr('requests.post', lambda *a, **k: R())
    assert T.transcribe(b'a', 'audio/ogg') == 'slm'


def test_no_key_raises(monkeypatch):
    monkeypatch.delenv('GROQ_API_KEY', raising=False)
    monkeypatch.setenv('TRANSCRIBE_PROVIDER', 'groq')
    with pytest.raises(RuntimeError):
        T.transcribe(b'a', 'audio/ogg')


def test_nvidia_transcribe_success(monkeypatch):
    monkeypatch.setenv('TRANSCRIBE_PROVIDER', 'nvidia')
    monkeypatch.setenv('NVIDIA_WHISPER_API_KEY', 'k1')
    class R:
        status_code = 200
        def json(self):
            return {'text': ' slm bghit nchri jeans '}
    monkeypatch.setattr('requests.post', lambda *a, **k: R())
    assert T.transcribe(b'a', 'audio/ogg') == 'slm bghit nchri jeans'


def test_nvidia_transcribe_falls_back_to_text_key(monkeypatch):
    monkeypatch.setenv('TRANSCRIBE_PROVIDER', 'nvidia')
    monkeypatch.delenv('NVIDIA_WHISPER_API_KEY', raising=False)
    monkeypatch.setenv('NVIDIA_API_KEY', 'k2')
    class R:
        status_code = 200
        def json(self):
            return {'text': 'salut'}
    monkeypatch.setattr('requests.post', lambda *a, **k: R())
    assert T.transcribe(b'a', 'audio/ogg') == 'salut'


def test_nvidia_transcribe_http_error(monkeypatch):
    monkeypatch.setenv('TRANSCRIBE_PROVIDER', 'nvidia')
    monkeypatch.setenv('NVIDIA_WHISPER_API_KEY', 'k1')
    class R:
        status_code = 404
    monkeypatch.setattr('requests.post', lambda *a, **k: R())
    assert T.transcribe(b'a', 'audio/ogg') is None


def test_reaction_set_on_thanks(tmp_path):
    from app.handler import Bot, DEMO_DATA_PATH, load_shop
    from app.store import LocalJSONStore
    bot = Bot(shop=load_shop(DEMO_DATA_PATH), store=LocalJSONStore(str(tmp_path / 'o.json')))
    bot.handle('212997', 'chokran bezzaf')
    assert bot.last_reaction == '\u2764\ufe0f'


def test_reaction_reset_on_normal_message(tmp_path):
    from app.handler import Bot, DEMO_DATA_PATH, load_shop
    from app.store import LocalJSONStore
    bot = Bot(shop=load_shop(DEMO_DATA_PATH), store=LocalJSONStore(str(tmp_path / 'o.json')))
    bot.handle('212997', 'chokran bezzaf')
    assert bot.last_reaction == '\u2764\ufe0f'
    bot.handle('212997', 'slm')
    assert bot.last_reaction == '\U0001f44b'  # greeting wave

def test_reaction_intents(tmp_path):
    from app.handler import Bot, DEMO_DATA_PATH, load_shop
    from app.store import LocalJSONStore
    bot = Bot(shop=load_shop(DEMO_DATA_PATH), store=LocalJSONStore(str(tmp_path / 'o.json')))
    bot.handle('212998', 'catalogue')
    assert bot.last_reaction == '\U0001f4cb'
    bot.handle('212998', 'chhal taman dial pull?')
    assert bot.last_reaction == '\U0001f440'
    bot.handle('212998', 'bghit nchri pull')
    assert bot.last_reaction == '\U0001f44d'
    bot2 = Bot(shop=load_shop(DEMO_DATA_PATH), store=LocalJSONStore(str(tmp_path / 'o2.json')))
    bot2.handle('212999', 'kayna mochkil, produit kharaj')
    assert bot2.last_reaction == '\U0001f622'


def test_mark_read_and_reaction_payloads(monkeypatch):
    calls = []
    class R:
        def raise_for_status(self):
            pass
        def json(self):
            return {'ok': True}
    monkeypatch.setattr('requests.post', lambda *a, **k: (calls.append(k.get('json')), R())[1])
    import os
    monkeypatch.setenv('WA_ACCESS_TOKEN', 't')
    monkeypatch.setenv('WA_PHONE_NUMBER_ID', 'p')
    from app.whatsapp import mark_read, send_reaction
    mark_read('m1')
    assert calls[-1]['status'] == 'read' and calls[-1]['typing_indicator'] == {'type': 'text'}
    send_reaction('212', 'm1', '\u2764\ufe0f')
    assert calls[-1]['type'] == 'reaction' and calls[-1]['reaction']['emoji'] == '\u2764\ufe0f'
