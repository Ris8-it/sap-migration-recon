-- id: G01
-- area: General ledger
-- severity: high
-- title: Account has no mapping
-- why: Its balance was left behind.
-- fix: Agree the new account with the controller and add it to the account map.

SELECT g.bukrs, g.account AS key, money(g.balance) AS legacy, NULL AS target,
       -g.balance AS impact, '' AS cause
FROM leg_gl g
LEFT JOIN account_map m ON m.old = g.account
WHERE m.new IS NULL AND g.balance <> 0
