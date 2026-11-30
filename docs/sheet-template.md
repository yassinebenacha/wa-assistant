# Google Sheet template (one sheet per shop)

The bot reads Shop / Products / Delivery every 60s (cache) and writes Orders.

## Tab: Shop (one row, column per field)
| name | whatsapp | hours | payment | returns |
|------|----------|-------|---------|---------|
| Style Casa | +2126XXXXXXXX | 9h-20h lun-sam | COD | Echange sous 7 jours |

## Tab: Products (one row per product)
| id | name | price | sizes | keywords | active |
|----|------|-------|-------|----------|--------|
| jeans | Jean slim | 199 | 28/30/32/34/36 | jean,jeans,جينز | yes |

- price in MAD, no currency symbol
- sizes separated by / ; empty = no size question
- keywords: French, Arabizi and Arabic script, comma-separated (this is what customers type)
- active: no = hidden from the catalogue

## Tab: Delivery (one row per city + one "autre" row)
| city | fee |
|------|-----|
| Casablanca | 20 |
| autre | 40 |
Delay is a cell on the Shop tab or a row "delay".

## Tab: Orders (written by the bot, one row per order)
| order_id | created_at | product_id | product | qty | size | name | phone | city | delivery_fee | total | status | updated_at |
Statuses: NEW -> CONFIRMED -> SHIPPED -> DELIVERED, or CANCELLED.
