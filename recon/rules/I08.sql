-- id: I08
-- area: Open items
-- severity: critical
-- title: Loaded twice
-- why: The same invoice is due twice.
-- fix: Make the load skip keys it has already posted, then reload. In production, reverse the extra copy.

SELECT l.bukrs, l.key, '1 item' AS legacy, count(*) || ' items' AS target,
       sum(t.amount) - (SELECT tgt_amount FROM item_pair WHERE key = l.key) AS impact, '' AS cause
FROM leg_item l
JOIN tgt_item t ON t.key = l.key
GROUP BY l.key
HAVING count(*) > 1
