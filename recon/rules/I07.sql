-- id: I07
-- area: Open items
-- severity: info
-- title: Rounding
-- why: Inside the agreed tolerance. Listed because it still has to add up.
-- fix: Find the cause. In the same currency, a copied amount should match to the cent.

SELECT bukrs, key, money(leg_amount) AS legacy, money(tgt_amount) AS target,
       tgt_amount - leg_amount AS impact, 'within tolerance' AS cause
FROM item_pair
WHERE tgt_amount <> leg_amount AND tgt_amount <> -leg_amount
  AND abs(tgt_amount - leg_amount) <= (SELECT value FROM settings WHERE name = 'amount_cents')
