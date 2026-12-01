"""WhatsApp Cloud API sender (Step 5 live part)."""
import os
import requests

API = 'https://graph.facebook.com/v22.0'

def send_text(to, body, phone_id=None, token=None):
    phone_id = phone_id or os.environ.get('WA_PHONE_NUMBER_ID', '')
    token = token or os.environ.get('WA_ACCESS_TOKEN', '')
    if not phone_id or not token:
        raise RuntimeError('WA_PHONE_NUMBER_ID / WA_ACCESS_TOKEN not set')
    resp = requests.post(
        '%s/%s/messages' % (API, phone_id),
        headers={'Authorization': 'Bearer ' + token},
        json={'messaging_product': 'whatsapp', 'to': to,
              'type': 'text', 'text': {'body': body}},
        timeout=15)
    resp.raise_for_status()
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
