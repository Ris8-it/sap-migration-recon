-- id: I05
-- area: Open items
-- severity: critical
-- title: Wrong vendor
-- why: Totals agree, so only an item-level check finds it. The wrong company gets paid.
-- fix: Check the link between old vendor and new partner, then reload. In production, reverse and repost.

SELECT i.bukrs, i.key, 'vendor ' || i.lifnr AS legacy,
       coalesce('vendor ' || p.bpext, 'unknown partner ' || i.partner) AS target,
       0 AS impact, money(i.leg_amount) || ' at stake' AS cause
FROM item_pair i
LEFT JOIN tgt_partner p ON p.partner = i.partner
WHERE p.bpext IS NOT i.lifnr
