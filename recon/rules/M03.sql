-- id: M03
-- area: Vendor master
-- severity: medium
-- title: Partner with no legacy vendor
-- why: Nobody can say where this record came from.
-- fix: Find who created it. Test data goes, real data gets a source.

SELECT '' AS bukrs, p.partner AS key, NULL AS legacy, p.name AS target,
       0 AS impact, '' AS cause
FROM tgt_partner p
LEFT JOIN leg_vendor v ON v.lifnr = p.bpext
WHERE v.lifnr IS NULL
