-- id: M06
-- area: Vendor master
-- severity: medium
-- title: Tax number or country differs
-- why: VAT returns and EU sales listings use this number.
-- fix: Restore it from the legacy record and check it against the VAT register.

SELECT DISTINCT '' AS bukrs, v.lifnr AS key,
       v.country || ' ' || v.vat AS legacy, p.country || ' ' || p.vat AS target,
       0 AS impact, '' AS cause
FROM leg_vendor v
JOIN tgt_partner p ON p.bpext = v.lifnr
WHERE p.vat IS NOT v.vat OR p.country IS NOT v.country
