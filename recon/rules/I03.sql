-- id: I03
-- area: Open items
-- severity: high
-- title: Wrong amount
-- why: The vendor would be paid the wrong amount.
-- fix: Compare the load file with the extract for this item, correct the mapping and reload. In production, reverse and repost.

SELECT bukrs, key, money(leg_amount) AS legacy, money(tgt_amount) AS target,
       tgt_amount - leg_amount AS impact, '' AS cause
FROM item_pair
WHERE abs(tgt_amount - leg_amount) > (SELECT value FROM settings WHERE name = 'amount_cents')
  AND tgt_amount <> -leg_amount
