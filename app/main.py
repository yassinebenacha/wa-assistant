"""FastAPI app: WhatsApp Cloud API webhook. Skeleton for Steps 3-5;
the reply loop itself lives in app.handler.Bot and is fully testable offline."""
import hashlib, hmac, os

try:
    from fastapi import FastAPI, Request, HTTPException
except ImportError:  # tests run without fastapi installed
    FastAPI = None

from app.handler import Bot

VERIFY_TOKEN = os.environ.get('WA_VERIFY_TOKEN', 'dev-verify-token')
APP_SECRET = os.environ.get('WA_APP_SECRET', '')

bot = Bot()

if FastAPI is not None:
    app = FastAPI(title='wa-shop-bot')

    @app.get('/webhook')
    async def verify(request: Request):
        q = request.query_params
        if q.get('hub.mode') == 'subscribe' and q.get('hub.verify_token') == VERIFY_TOKEN:
            return int(q.get('hub.challenge', '0'))
        raise HTTPException(status_code=403, detail='bad verify token')

    @app.post('/webhook')
    async def receive(request: Request):
        body = await request.body()
        if APP_SECRET:
            sig = request.headers.get('X-Hub-Signature-256', '')
            expected = 'sha256=' + hmac.new(APP_SECRET.encode(), body, hashlib.sha256).hexdigest()
            if not hmac.compare_digest(sig, expected):
                raise HTTPException(status_code=403, detail='bad signature')
        payload = await request.json()
        replies = []
        for entry in payload.get('entry', []):
            for change in entry.get('changes', []):
                live = bool(os.environ.get('WA_ACCESS_TOKEN') and os.environ.get('WA_PHONE_NUMBER_ID'))
                for msg in change.get('value', {}).get('messages', []):
                    mtype = msg.get('type')
                    if live and msg.get('id'):
                        try:
                            from app.whatsapp import mark_read
                            mark_read(msg['id'])  # blue ticks + typing indicator
                        except Exception:
                            pass
                    reply = None
                    if mtype == 'text':
                        reply = bot.handle(msg['from'], msg['text']['body'], message_id=msg.get('id'))
                    elif mtype == 'audio' and msg.get('audio', {}).get('id'):
                        try:
                            from app.whatsapp import get_media_url, download_media
                            url = get_media_url(msg['audio']['id'])
                            audio, mime = download_media(url)
                            reply = bot.handle_voice(msg['from'], audio, mime, message_id=msg.get('id'))
                        except Exception:
                            reply = None
                    if live and bot.last_reaction and msg.get('id'):
                        try:
                            from app.whatsapp import send_reaction
                            send_reaction(msg['from'], msg['id'], bot.last_reaction)
                        except Exception:
                            pass
                    if reply:
                        replies.append({'to': msg['from'], 'text': reply})
        # Live mode: send replies + drained outbox via Graph API when creds exist.
        sent = 0
        if os.environ.get('WA_ACCESS_TOKEN') and os.environ.get('WA_PHONE_NUMBER_ID'):
            from app.whatsapp import send_text
            for r in replies:
                send_text(r['to'], r['text'])
                sent += 1
            for to, text in bot.outbox.messages:
                send_text(to, text)
                sent += 1
            bot.outbox.messages.clear()
        return {'replies': replies, 'sent': sent}
