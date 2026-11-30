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

## Config
See .env.example. Secrets go in environment variables, never in git.
