# wa-shop-bot

WhatsApp shop assistant for Moroccan online shops. Multi-tenant: one Google
Sheet per shop (tabs Shop / Products / Delivery / Orders), WhatsApp Cloud API,
rules-first replies in Darija (Arabic script + Arabizi) and French, with a
validated LLM fallback. Order flow: catalogue -> size/qty -> name/phone/city ->
confirm, COD only, owner notified on WhatsApp, customer updated at each status.

## Status
- [x] Step 2: rules router + order state machine + 45 offline tests (no LLM needed)
- [x] Step 3 (offline): order store, owner commands, tracking, notifications, idempotency, rate limits
- [ ] Step 3 (live): Google Sheets backend (needs the shop's Google account)
- [ ] Step 4: daily summary scheduler, sheet template, onboarding guide
- [ ] Step 5: deploy + live WhatsApp test (needs the Meta app values)
- [ ] Step 6: sales kit

## Run locally
    pip install -r requirements.txt
    python -m pytest tests/          # offline tests, no keys needed
    uvicorn app.main:app --reload    # webhook at /webhook


## Voice notes
Customers can send voice messages. The bot downloads the audio via the Cloud API,
transcribes it (Groq `whisper-large-v3` free tier by default; set
`TRANSCRIBE_PROVIDER=gemini` to reuse the Google AI Studio key), then routes the
text through the same rules/LLM pipeline as a typed message. If no key is set,
the bot politely asks the customer to type instead (Darija/Arabic/French).

## Config
See .env.example. Secrets go in environment variables, never in git.

<!-- deploy check 2026-12-05: repo private, Render pull OK -->
