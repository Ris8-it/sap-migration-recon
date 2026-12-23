-- id: M05
-- area: Vendor master
-- severity: low
-- title: Name differs
-- why: Usually a field cut by the load file. It shows on payment advices and letters.
-- fix: Check the field length in the load template and reload the names.

SELECT DISTINCT '' AS bukrs, v.lifnr AS key, v.name AS legacy, p.name AS target,
       0 AS impact,
       CASE WHEN p.name <> '' AND substr(v.name, 1, length(p.name)) = p.name
            THEN 'cut after ' || length(p.name) || ' characters' ELSE '' END AS cause
FROM leg_vendor v
JOIN tgt_partner p ON p.bpext = v.lifnr
WHERE p.name IS NOT v.name
