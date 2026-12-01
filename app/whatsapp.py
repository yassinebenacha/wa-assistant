"""WhatsApp Cloud API sender (Step 5 live part)."""
import os
import requests

API = 'https://graph.facebook.com/v22.0'

def send_text(to, body, phone_id=None, token=None):
    phone_id = phone_id or os.environ.get('WA_PHONE_NUMBER_ID', '')
    token = token or os.environ.get('WA_ACCESS_TOKEN', '')
    if not phone_id or not token:
        raise RuntimeError('WA_PHONE_NUMBER_ID / WA_ACCESS_TOKEN not set')
    if not body or not body.strip():
        return {}
    if len(body) > 3900:  # WhatsApp text limit is 4096; keep margin
        body = body[:3900] + '...'
    resp = requests.post(
        '%s/%s/messages' % (API, phone_id),
        headers={'Authorization': 'Bearer ' + token},
        json={'messaging_product': 'whatsapp', 'to': to,
              'type': 'text', 'text': {'body': body}},
        timeout=15)
    if resp.status_code >= 400:
        raise RuntimeError('send_text %s: %s' % (resp.status_code, resp.text[:500]))
    return resp.json()


def get_media_url(media_id, token=None):
    """Resolve a WhatsApp media id to a temporary download URL."""
    token = token or os.environ.get('WA_ACCESS_TOKEN', '')
    if not token:
        raise RuntimeError('WA_ACCESS_TOKEN not set')
    resp = requests.get('%s/%s' % (API, media_id),
                        headers={'Authorization': 'Bearer ' + token}, timeout=15)
    resp.raise_for_status()
    return resp.json()['url']


def download_media(url, token=None):
    """Download media bytes from a WhatsApp media URL. Returns (bytes, mime)."""
    token = token or os.environ.get('WA_ACCESS_TOKEN', '')
    if not token:
        raise RuntimeError('WA_ACCESS_TOKEN not set')
    resp = requests.get(url, headers={'Authorization': 'Bearer ' + token}, timeout=30)
    resp.raise_for_status()
    return resp.content, resp.headers.get('Content-Type', 'audio/ogg').split(';')[0]


def mark_read(message_id, phone_id=None, token=None, typing=True):
    """Blue ticks; typing=True also shows 'typing...' (up to ~25s)."""
    phone_id = phone_id or os.environ.get('WA_PHONE_NUMBER_ID', '')
    token = token or os.environ.get('WA_ACCESS_TOKEN', '')
    if not phone_id or not token:
        raise RuntimeError('WA_PHONE_NUMBER_ID / WA_ACCESS_TOKEN not set')
    body = {'messaging_product': 'whatsapp', 'status': 'read', 'message_id': message_id}
    if typing:
        body['typing_indicator'] = {'type': 'text'}
    resp = requests.post('%s/%s/messages' % (API, phone_id),
                         headers={'Authorization': 'Bearer ' + token},
                         json=body, timeout=15)
    resp.raise_for_status()
    return resp.json()


def send_reaction(to, message_id, emoji, phone_id=None, token=None):
    """React with an emoji to a customer's message."""
    phone_id = phone_id or os.environ.get('WA_PHONE_NUMBER_ID', '')
    token = token or os.environ.get('WA_ACCESS_TOKEN', '')
    if not phone_id or not token:
        raise RuntimeError('WA_PHONE_NUMBER_ID / WA_ACCESS_TOKEN not set')
    resp = requests.post('%s/%s/messages' % (API, phone_id),
                         headers={'Authorization': 'Bearer ' + token},
                         json={'messaging_product': 'whatsapp', 'to': to,
                               'type': 'reaction',
                               'reaction': {'message_id': message_id, 'emoji': emoji}},
                         timeout=15)
    resp.raise_for_status()
    return resp.json()
