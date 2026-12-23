-- id: I04
-- area: Open items
-- severity: critical
-- title: Sign reversed
-- why: An invoice became a credit note. The error counts double.
-- fix: Correct how the load turns the S/H flag into a sign, then reload. In production, reverse and repost.

SELECT bukrs, key, money(leg_amount) AS legacy, money(tgt_amount) AS target,
       tgt_amount - leg_amount AS impact, 'sign reversed' AS cause
FROM item_pair
WHERE tgt_amount = -leg_amount AND leg_amount <> 0
