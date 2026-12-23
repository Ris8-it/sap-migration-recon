-- id: I02
-- area: Open items
-- severity: critical
-- title: Not open in ECC
-- why: Often an invoice paid between extract and load. It would be paid again.
-- fix: Check when the extract was taken against the last payment run, then reload. In production, reverse it.

SELECT t.bukrs, t.id AS key, NULL AS legacy, money(t.amount) AS target,
       t.amount AS impact, 'legacy reference ' || t.key AS cause
FROM tgt_item t
LEFT JOIN leg_item l ON l.key = t.key
WHERE l.key IS NULL
