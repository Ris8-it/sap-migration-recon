-- id: I06
-- area: Open items
-- severity: medium
-- title: Wrong document date
-- why: The load posts on the key date, so the document date is the only original date left. Ageing, and often the due date, count from it.
-- fix: Set the date format explicitly in the load file and reload.

SELECT bukrs, key, leg_dated AS legacy, tgt_dated AS target, 0 AS impact,
       CASE WHEN tgt_dated = substr(leg_dated, 1, 5) || substr(leg_dated, 9, 2) || '-' || substr(leg_dated, 6, 2)
            THEN 'day and month swapped' ELSE '' END AS cause
FROM item_pair
WHERE tgt_dated <> leg_dated
