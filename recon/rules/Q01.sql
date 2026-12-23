-- id: Q01
-- area: Legacy quality
-- severity: medium
-- title: Same tax number on two vendors
-- why: Two records for one company split its history and hide duplicate invoices.
-- fix: Agree the surviving vendor with purchasing, block the other before the next extract.

SELECT '' AS bukrs, v.lifnr AS key,
       v.name || ' (' || v.vat || ')' AS legacy,
       'also vendor ' || (SELECT min(lifnr) FROM leg_vendor WHERE vat = v.vat) AS target,
       0 AS impact, '' AS cause
FROM leg_vendor v
WHERE v.vat <> ''
  AND v.lifnr > (SELECT min(lifnr) FROM leg_vendor WHERE vat = v.vat)
