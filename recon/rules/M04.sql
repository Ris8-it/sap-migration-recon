-- id: M04
-- area: Vendor master
-- severity: critical
-- title: Bank account changed in the load
-- why: Money would go to an account nobody approved.
-- fix: Stop payments to this vendor, restore the approved IBAN, find the step that changed it.

SELECT DISTINCT '' AS bukrs, v.lifnr AS key, v.iban AS legacy, p.iban AS target,
       0 AS impact, '' AS cause
FROM leg_vendor v
JOIN tgt_partner p ON p.bpext = v.lifnr
WHERE p.iban IS NOT v.iban
