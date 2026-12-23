# sap-migration-recon

A company moves from its old SAP system to S/4HANA. On Monday morning someone has to sign that every vendor, every unpaid invoice and every balance arrived. This repository is that proof, worked out on an invented company with mistakes planted in it.

**[Open the demo report](https://ris8-it.github.io/sap-migration-recon/)**

![The differences step of the report: four panels, for items that did not arrive, should not be there, have the wrong money or the wrong details](docs/report.png)

## The idea

Comparing totals is not enough. If one invoice is 50.00 too high and another 50.00 too low, the total agrees and two vendors get the wrong money. Comparing records is not enough either, because a check nobody thought of finds nothing and stays quiet.

So this does both, and holds one against the other:

1. **Record by record.** 18 checks compare the old extract with the new one. Each finding carries its effect on the books in cents.
2. **Totals.** Control totals are compared per company code.
3. **The findings must explain the whole difference.** Whatever they leave unexplained means a check is missing, and that alone blocks the go-live.

The tests prove the third point by deleting, one at a time, each of the eight checks that carry money: the totals stop adding up and the verdict turns to no-go. The other ten, such as a changed bank account or an invoice posted to the wrong vendor, move no total. Nothing but the check itself can catch those, which is why they are worth writing.

## Run it

Python 3.11 or newer. Nothing to install.

```bash
python -m recon demo                      # invent the company, migrate it three times, write build/report.html
python -m recon run LEGACY_DIR TARGET_DIR # your own extracts; exit code 0 go, 1 no-go, 2 unreadable
python -m recon bench                     # 100,000 open items; a few seconds on my laptop
python -m pytest                          # needs pytest
```

## What the report shows

Six steps for each practice load: the old system, the move, the differences, the money, the verdict and the records. The records open with a one-page sign-off sheet that prints on A4: the decision, the open findings with an example owner, and a list of what was not checked.

## One check, one SQL file

A check is a file in [`recon/rules`](recon/rules). The header says why it matters and what to do about it, and the report shows both next to the query. This is the one for reversed signs:

```sql
-- id: I04
-- area: Open items
-- severity: critical
-- title: Sign reversed
-- why: An invoice became a credit note. The error counts double.
-- fix: Correct how the load turns the S/H flag into a sign, then reload. In production, reverse and repost.

SELECT bukrs, key, money(leg_amount) AS legacy, money(tgt_amount) AS target,
       tgt_amount - leg_amount AS impact, 'sign reversed' AS cause
FROM item_pair
WHERE tgt_amount = -leg_amount AND leg_amount <> 0
```

To add a check, add a file. What counts as rounding and what blocks the go-live is in [`settings.toml`](settings.toml), where a business owner can read it.

| Area | Checks |
|---|---|
| Legacy quality, before the load | shared tax numbers, IBANs that fail their check digits |
| Vendor master | not loaded, loaded twice, no known origin, bank account changed, name cut, tax number or country changed |
| Open items | missing, not open in ECC, wrong amount, sign reversed, wrong vendor, wrong document date, loaded twice, rounding |
| General ledger | account without a mapping, balance differs (old accounts may merge into a new one) |

## Details that matter with SAP data

- **Signs.** ECC keeps the amount positive and the direction in a separate field (`SHKZG`, S or H). The Universal Journal (`ACDOCA`) keeps a signed amount. Get the conversion wrong and an invoice becomes a credit note.
- **Dates.** A load normally posts on the key date, so the new posting date differs from the old one on purpose. The check compares the document date, which should survive.
- **Formats.** Legacy downloads say `1.234,56-` and `31.12.2026`. A value that does not fit the expected format stops the run with its file and line. It is never guessed.
- **Clearing accounts.** SAP does not accept an unbalanced posting, so the new trial balance is always zero, even when the load is wrong. The error sits on the migration offset accounts, which should net to zero once everything is loaded.
- **Cents are integers.** No floating point in the reconciliation.

## How it is tested

The generator plants mistakes and writes an answer key that the engine never reads. The tests compare the two, in both directions: nothing missed, nothing invented. They run every check alone, all three demo loads, and 25 random companies with random mistakes. Other tests tamper with the files by hand: two errors that cancel out, an item loaded twice with a wrong amount, a ledger that disagrees with its own open items.

I use AI to write code faster. The tests decide whether it is right.

## What it does not do

- It is a worked example on synthetic data. It has not been used on a real migration, and I have not worked on a live one.
- It covers vendors, their open items and account balances, in one currency. Customers, assets, stock and history are not in it, nor are payment terms, due dates, payment blocks and special G/L items such as down payments.
- It assumes the extracts hold the leading ledger only, with the items not cleared at the key date.
- It assumes the load writes the old vendor number to `BPEXT` and the old document key to `ZUONR`. A real project may keep them elsewhere, or in a mapping table, and the loader has one place to change.
- The files are simplified. Some columns come from other tables than the file name suggests: tax numbers live in `DFKKBPTAXNUM`, IBANs in `TIBAN`, countries in the address tables.

Not affiliated with SAP. Company names, tax numbers and bank codes are made up.

[Riccardo Cammarata](https://ris8-it.github.io/RC_Portfolio/) · MIT licence, embedded fonts under the [SIL Open Font License](recon/fonts/LICENSE.txt)
