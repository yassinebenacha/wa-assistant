# Google Sheet template (one sheet per shop)

The bot reads `Shop` / `Products` / `Delivery` in one `values_batch_get` call cached for 60s (owner can force refresh with `reload`), writes `Orders`, and persists active drafts/context in `Sessions`. Default currency is `USD` (legacy shops may explicitly set `currency = MAD`).

## Tab: Shop (one row, column per field)
| name | tagline | whatsapp | hours | payment | returns | delay | currency |
|------|---------|----------|-------|---------|---------|-------|----------|
| NEXORA Market | Everyday. Better. | +212642873685 | | | | | USD |

- `currency`: ISO currency code (`USD` by default; set `MAD` for Moroccan Dirham shops).
- Leave `hours`, `payment`, `returns`, and `delay` blank until configured with real store policies.

## Tab: Products (one row per product)
| id | name | brand | category | model | price | variants | sizes | keywords | active | source_url | price_verified_at |
|----|------|-------|----------|-------|-------|----------|-------|----------|--------|------------|-------------------|
| sony-wf-c510 | Sony WF-C510 Truly Wireless Earbuds | Sony | Electronics | WF-C510 | 69.99 | Black \| White \| Blue \| Yellow | | sony,wf-c510,earbuds | yes | https://electronics.sony.com/... | 2026-12-05 |

- `price`: numeric amount in the shop's currency (e.g. `69.99` in USD, no currency symbol). Retail reference prices should be reviewed before setting final selling prices.
- `variants`: separated by `|` (preserves colorways with `/` such as `White/White`).
- `sizes`: separated by `/` ; empty = no size question.
- `keywords`: English, French, Arabizi and Arabic script, comma-separated.
- `active`: `no` = hidden from the catalogue.

## Tab: Delivery (one row per configurable shipping zone/city)
| city | fee |
|------|-----|
| Domestic | |
| International | |
| other | |

- `fee`: numeric fee in the shop's currency, or **leave blank** until actual carrier rates are configured. Blank fees are treated as **TBD (to be confirmed)** — never as free shipping.
- `delay` can live on the `Shop` tab or as a `delay` row in `Delivery`.

## Tab: Orders (written by the bot, one row per order)
| order_id | created_at | product_id | product | brand | variant | qty | size | name | phone | city | delivery_fee | total | currency | status | lang | updated_at |
|----------|------------|------------|---------|-------|---------|-----|------|------|-------|------|--------------|-------|----------|--------|------|------------|

- `delivery_fee` is left blank when the zone's shipping fee is unconfigured (`TBD`).
- Statuses: `NEW -> CONFIRMED -> SHIPPED -> DELIVERED`, or `CANCELLED`.

## Tab: Sessions (managed automatically by the bot)
| wa_id | updated_at | flow_type | step | data_json | last_pid | last_pid_turn | turn | expecting | history_json |
|-------|------------|-----------|------|-----------|----------|---------------|------|-----------|--------------|

- Created automatically if absent.
- Active order/tracking drafts expire after 30 minutes of inactivity; conversation context expires after 2 hours.
- Rows are cleared when a flow finishes/cancels (and reused) and expired rows are pruned lazily.
