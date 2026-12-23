-- id: Q02
-- area: Legacy quality
-- severity: high
-- title: IBAN fails its check digits
-- why: The first payment run after go-live rejects this vendor.
-- fix: Get the bank details confirmed by the vendor and correct them in the legacy system.

SELECT '' AS bukrs, lifnr AS key, iban AS legacy, 'mod 97 check fails' AS target,
       0 AS impact, '' AS cause
FROM leg_vendor
WHERE NOT iban_ok(iban)
