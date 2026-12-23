-- id: I01
-- area: Open items
-- severity: high
-- title: Item missing
-- why: A bill the company owes is not in the new system, so nobody would pay it.
-- fix: Load the vendor first if it is missing too, then load the item.

SELECT l.bukrs, l.key, money(l.amount) AS legacy, NULL AS target,
       -l.amount AS impact,
       CASE WHEN p.partner IS NULL THEN 'vendor ' || l.lifnr || ' not loaded (M01)' ELSE '' END AS cause
FROM leg_item l
LEFT JOIN tgt_item t ON t.key = l.key
LEFT JOIN tgt_partner p ON p.bpext = l.lifnr
WHERE t.id IS NULL
GROUP BY l.key
