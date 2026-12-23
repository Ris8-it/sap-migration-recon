-- id: M02
-- area: Vendor master
-- severity: high
-- title: Vendor loaded twice
-- why: Two business partners for one vendor means the same invoice can be paid twice.
-- fix: Keep the partner that holds the open items, archive the other, make the load restartable.

SELECT '' AS bukrs, v.lifnr AS key, v.name AS legacy,
       group_concat(p.partner, ' + ') AS target, 0 AS impact, '' AS cause
FROM leg_vendor v
JOIN tgt_partner p ON p.bpext = v.lifnr
GROUP BY v.lifnr
HAVING count(*) > 1
