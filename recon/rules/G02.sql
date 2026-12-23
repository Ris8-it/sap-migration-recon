-- id: G02
-- area: General ledger
-- severity: high
-- title: Balance differs
-- why: The opening balance of the new system is wrong.
-- fix: List the postings on this account between extract and load, then correct the balance.

SELECT bukrs, account AS key, money(sum(legacy)) AS legacy, money(sum(target)) AS target,
       sum(target) - sum(legacy) AS impact, '' AS cause
FROM (
    -- several old accounts may merge into one new account
    SELECT g.bukrs, m.new AS account, g.balance AS legacy, 0 AS target
    FROM leg_gl g JOIN account_map m ON m.old = g.account
    WHERE m.kind = 'normal'
    UNION ALL
    SELECT bukrs, account, 0, balance
    FROM tgt_gl
    WHERE account NOT IN (SELECT new FROM account_map WHERE kind <> 'normal')
)
GROUP BY bukrs, account
HAVING sum(target) <> sum(legacy)
