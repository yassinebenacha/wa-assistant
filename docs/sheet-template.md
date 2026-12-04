# Google Sheet template (one sheet per shop)

The bot reads `Shop` / `Products` / `Delivery` in one `values_batch_get` call cached for 60s (owner can force refresh with `reload`), writes `Orders`, and persists active drafts/context in `Sessions`.

## Tab: Shop (one row, column per field)
| name | whatsapp | hours | payment | returns | delay |
|------|----------|-------|---------|---------|-------|
| Style Casa | +2126XXXXXXXX | 9h-20h lun-sam | COD | Echange sous 7 jours | 24-72h |

## Tab: Products (one row per product)
| id | name | brand | price | sizes | keywords | active |
|----|------|-------|-------|-------|----------|--------|
| jeans | Jean slim | | 199 | 28/30/32/34/36 | jean,jeans,جينز | yes |

- `brand`: optional (leave blank if unbranded; never invented by the bot)
- `price`: in MAD, no currency symbol
- `sizes`: separated by `/` ; empty = no size question
- `keywords`: French, Arabizi and Arabic script, comma-separated (this is what customers type)
- `active`: `no` = hidden from the catalogue

## Tab: Delivery (one row per city + one "autre" row)
| city | fee |
|------|-----|
| Casablanca | 20 |
| autre | 40 |

`delay` can live on the `Shop` tab or as a `delay` row in `Delivery`.

## Tab: Orders (written by the bot, one row per order)
| order_id | created_at | product_id | product | brand | qty | size | name | phone | city | delivery_fee | total | status | lang | updated_at |
|----------|------------|------------|---------|-------|-----|------|------|-------|------|--------------|-------|--------|------|------------|

Statuses: `NEW -> CONFIRMED -> SHIPPED -> DELIVERED`, or `CANCELLED`.

## Tab: Sessions (managed automatically by the bot)
| wa_id | updated_at | flow_type | step | data_json | last_pid | last_pid_turn | turn | expecting | history_json |
|-------|------------|-----------|------|-----------|----------|---------------|------|-----------|--------------|

- Created automatically if absent.
- Active order/tracking drafts expire after 30 minutes of inactivity; conversation context expires after 2 hours.
- Rows are cleared when a flow finishes/cancels (and reused) and expired rows are pruned lazily.
