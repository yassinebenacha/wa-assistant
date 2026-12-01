"""Voice note transcription.
Groq Whisper API (free tier) by default; Google AI Studio Gemini as an option.
Returns the transcript text, or None when the provider failed / returned nothing.
Raises RuntimeError when no API key is configured, so the caller can answer
with the 'voice_off' reply instead of 'voice_fail'."""
import os


def transcribe(audio_bytes, mime='audio/ogg'):
    provider = os.environ.get('TRANSCRIBE_PROVIDER', 'groq')
    if provider == 'groq':
        key = os.environ.get('GROQ_API_KEY', '')
        if not key:
            raise RuntimeError('GROQ_API_KEY not set')
        return _groq(audio_bytes, mime, key)
    if provider == 'nvidia':
        key = os.environ.get('NVIDIA_WHISPER_API_KEY', '') or os.environ.get('NVIDIA_API_KEY', '')
        if not key:
            raise RuntimeError('NVIDIA_WHISPER_API_KEY / NVIDIA_API_KEY not set')
        return _nvidia(audio_bytes, mime, key)
    if provider == 'gemini':
        key = os.environ.get('LLM_API_KEY', '')
        if not key:
            raise RuntimeError('LLM_API_KEY not set')
        return _gemini(audio_bytes, mime, key)
    raise RuntimeError('unknown TRANSCRIBE_PROVIDER %r' % provider)


def _ext(mime):
    return {'audio/ogg': '.ogg', 'audio/opus': '.ogg', 'audio/mpeg': '.mp3',
            'audio/mp4': '.m4a', 'audio/aac': '.aac', 'audio/wav': '.wav',
            'audio/webm': '.webm'}.get(mime.split(';')[0].strip().lower(), '.ogg')


def _groq(audio_bytes, mime, key):
    import requests  # lazy
    try:
        resp = requests.post(
            'https://api.groq.com/openai/v1/audio/transcriptions',
            headers={'Authorization': 'Bearer ' + key},
            files={'file': ('voice' + _ext(mime), audio_bytes, mime)},
            data={'model': 'whisper-large-v3',
                  'prompt': 'Moroccan Darija, Arabic or French WhatsApp voice message to a clothes shop.'},
            timeout=30)
    except requests.RequestException:
        return None
    if resp.status_code != 200:
        return None
    try:
        text = (resp.json().get('text') or '').strip()
    except ValueError:
        return None
    return text or None


def _nvidia(audio_bytes, mime, key):
    """NVIDIA NIM hosted Whisper (OpenAI-compatible audio endpoint)."""
    import requests  # lazy
    url = os.environ.get('NVIDIA_ASR_URL', 'https://integrate.api.nvidia.com/v1/audio/transcriptions')
    model = os.environ.get('NVIDIA_ASR_MODEL', 'openai/whisper-large-v3')
    try:
        resp = requests.post(
            url,
            headers={'Authorization': 'Bearer ' + key},
            files={'file': ('voice' + _ext(mime), audio_bytes, mime)},
            data={'model': model, 'response_format': 'json',
                  'prompt': 'Moroccan Darija, Arabic or French WhatsApp voice message to a clothes shop.'},
            timeout=30)
    except requests.RequestException:
        return None
    if resp.status_code != 200:
        return None
    try:
        text = (resp.json().get('text') or '').strip()
    except ValueError:
        return None
    return text or None


def _gemini(audio_bytes, mime, key):
    import base64, requests  # lazy
    try:
        resp = requests.post(
            'https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent',
            params={'key': key},
            json={'contents': [{'parts': [
                {'text': 'Transcribe this WhatsApp voice message. It is Moroccan Darija, '
                         'Arabic or French. Reply with the transcription only, in the same language.'},
                {'inline_data': {'mime_type': mime.split(';')[0],
                                 'data': base64.b64encode(audio_bytes).decode()}}]}],
                  'generationConfig': {'temperature': 0}},
            timeout=30)
    except requests.RequestException:
        return None
    if resp.status_code != 200:
        return None
    try:
        text = resp.json()['candidates'][0]['content']['parts'][0]['text'].strip()
    except (KeyError, IndexError, TypeError, ValueError):
        return None
    return text or None
