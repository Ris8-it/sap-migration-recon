-- id: M01
-- area: Vendor master
-- severity: high
-- title: Vendor not loaded
-- why: Its open items cannot be posted, so payables are short.
-- fix: Read the load log for this vendor, correct the record, load it before the open items.

SELECT '' AS bukrs, v.lifnr AS key, v.name AS legacy, NULL AS target,
       0 AS impact, '' AS cause
FROM leg_vendor v
LEFT JOIN tgt_partner p ON p.bpext = v.lifnr
WHERE p.partner IS NULL
