"""A made-up company, its migration, and the mistakes in it.

build() returns the extracts and the answer key: which rule must find which record.
The answer key is written next to the extracts for people to read. The engine never
opens it. Names, tax numbers and bank codes are invented and not valid ones.
"""

import csv
import random
from copy import deepcopy
from datetime import date, timedelta
from pathlib import Path

COMPANIES = ["1000", "2000", "3000"]
KEY_DATE = date(2026, 12, 31)          # the load posts every open item on this day
PAYABLES, CLEARING = ("440000", "21100000"), ("999999", "39999000")

# Three practice loads. The numbers are how many records each rule should find.
LOADS = {
    "Mock load 1": dict(Q01=3, Q02=2, M01=3, M02=2, M03=2, M04=2, M05=6, M06=2, I01=4, I02=3,
                        I03=5, I04=4, I05=2, I06=5, I07=8, I08=2, G01=1, G02=2),
    "Mock load 2": dict(Q01=2, Q02=1, M01=1, M04=1, M05=2, M06=3, I02=1, I03=2, I05=3, I06=1,
                        I07=9, G02=1),
    "Dress rehearsal": dict(Q01=2, M05=1, I07=6),
}

FIRST = ("Alder Birken Cobalt Dunmore Elster Falken Garnet Hollow Ivory Juniper Kestrel Linden Marlow "
         "Norden Osprey Pinewood Quarry Rowan Sable Tarn Umber Vesper Willow Yarrow Zephyr").split()
SECOND = ("Logistics|Industrial Supplies|Packaging|Facility Services|Office Systems|Electrical Components|"
          "Transport|Print Works|Safety Equipment|Cable Works|Laboratory Supplies|Energy Services|Tooling|"
          "Cleaning Services|Data Centres|Forklift Rental|Metal Works|Catering|Staffing|Freight Forwarding").split("|")
FORM = {"BE": "NV", "DE": "GmbH", "NL": "BV"}


def iban(country, number):
    """A well-formed IBAN with correct check digits and a bank code that does not exist."""
    bban = {"BE": f"000{number:09d}", "DE": f"00000000{number:010d}", "NL": f"XXXX{number:010d}"}[country]
    digits = "".join(str(int(c, 36)) for c in bban + country + "00")
    return f"{country}{98 - int(digits) % 97:02d}{bban}"


def base(seed, n_vendors, n_items):
    """A clean migration: everything arrived."""
    rnd = random.Random(seed)
    names = [f"{a} {b}" for a in FIRST for b in SECOND]
    rnd.shuffle(names)
    vendors, partners, items, posted = [], [], [], []
    for i in range(n_vendors):
        country = rnd.choice(["BE", "BE", "DE", "NL"])
        name = f"{names[i % len(names)]}{'' if i < len(names) else ' ' + str(i // len(names) + 1)} {FORM[country]}"
        v = dict(LIFNR=f"{100001 + i:010d}", NAME1=name, LAND1=country,
                 STCEG=f"{country}X{700000000 + i * 37:09d}", IBAN=iban(country, 10000 + i * 7919))
        vendors.append(v)
        partners.append(dict(PARTNER=f"{10000001 + i:010d}", BPEXT=v["LIFNR"], NAME_ORG1=name,
                             COUNTRY=country, TAXNUM=v["STCEG"], IBAN=v["IBAN"]))
    for i in range(n_items):
        who = rnd.randrange(n_vendors)
        day = KEY_DATE - timedelta(days=rnd.randrange(1, 300))
        cents = 10_000 + int(rnd.random() * rnd.random() * rnd.random() * 9_000_000)     # many small, few large
        amount = cents if rnd.random() < 0.08 else -cents      # 8% credit notes, the rest invoices
        bukrs = rnd.choice(COMPANIES)
        doc = f"{1900000001 + i}"
        items.append(dict(bukrs=bukrs, vendor=who, day=day, amount=amount, zuonr=f"2026{doc}001", doc=doc))
        posted.append(dict(bukrs=bukrs, partner=partners[who]["PARTNER"], day=day, amount=amount,
                           zuonr=f"2026{doc}001"))
    olds = [f"{n}" for n in range(100000, 100000 + 28 * 20000, 20000) if f"{n}" != PAYABLES[0]]
    # the last two old accounts merge into the new account of the one before them
    new = [f"{10000000 + i * 1000}" for i in range(len(olds))]
    new[-1] = new[-2] = new[-3]
    mapping = dict(zip(olds, new))
    return vendors, partners, items, posted, mapping, rnd


def build(seed=2027, n_vendors=400, n_items=2400, breaks=None):
    want = dict(breaks or {})
    vendors, partners, items, posted, mapping, rnd = base(seed, n_vendors, n_items)
    truth = set()

    # Each rule draws from its own group of records, so mistakes never overlap by accident
    # and a smaller load repeats the first mistakes of a bigger one.
    v_rules = ["M01", "M02", "M04", "M05", "M06", "Q01", "Q02"]
    i_rules = ["I01", "I03", "I04", "I05", "I06", "I07", "I08"]
    order = list(range(1, n_vendors))
    rnd.shuffle(order)
    v_pool = {r: order[k::len(v_rules)] for k, r in enumerate(v_rules)}
    lost = set(v_pool["M01"])
    order = [i for i, it in enumerate(items) if it["vendor"] not in lost]
    rnd.shuffle(order)
    i_pool = {r: order[k::len(i_rules)] for k, r in enumerate(i_rules)}
    key = lambda it: f"{it['bukrs']}-{it['zuonr']}"  # noqa: E731

    def take(rule, ok=lambda i: True):
        pool = v_pool.get(rule) or i_pool[rule]
        picked = [i for i in pool if ok(i)][:want.get(rule, 0)]
        if len(picked) < want.get(rule, 0):
            raise ValueError(f"not enough records to plant {rule}")
        return picked

    clean = deepcopy(partners)
    gone_partner, gone_item, extra_partners, extra_items = set(), set(), [], []
    for i in take("M01"):
        gone_partner.add(i)
        truth.add(("M01", vendors[i]["LIFNR"]))
        for n, it in enumerate(items):
            if it["vendor"] == i:
                gone_item.add(n)
                truth.add(("I01", key(it)))
    for n, i in enumerate(take("M02")):
        extra_partners.append({**clean[i], "PARTNER": f"{19000001 + n:010d}"})
        truth.add(("M02", vendors[i]["LIFNR"]))
    for n in range(want.get("M03", 0)):
        p = f"{19500001 + n:010d}"
        extra_partners.append(dict(PARTNER=p, BPEXT="", NAME_ORG1=f"Test Vendor {n + 1}", COUNTRY="BE",
                                   TAXNUM="", IBAN=iban("BE", 900000 + n)))
        truth.add(("M03", p))
    for i in take("M04"):
        partners[i]["IBAN"] = iban(vendors[i]["LAND1"], 500_000_000 + i)
        truth.add(("M04", vendors[i]["LIFNR"]))
    for i in take("M05", lambda i: len(vendors[i]["NAME1"]) > 22):
        partners[i]["NAME_ORG1"] = vendors[i]["NAME1"][:20].rstrip()
        truth.add(("M05", vendors[i]["LIFNR"]))
    for i in take("M06"):
        t = vendors[i]["STCEG"]
        partners[i]["TAXNUM"] = t[:3] + "8" + t[4:]
        truth.add(("M06", vendors[i]["LIFNR"]))
    for i in take("Q01"):
        vendors[i]["STCEG"] = partners[i]["TAXNUM"] = vendors[0]["STCEG"]      # vendor 0 is in no pool
        truth.add(("Q01", vendors[i]["LIFNR"]))
    for i in take("Q02"):
        good = vendors[i]["IBAN"]
        vendors[i]["IBAN"] = partners[i]["IBAN"] = good[:-1] + str((int(good[-1]) + 1) % 10)
        truth.add(("Q02", vendors[i]["LIFNR"]))

    for i in take("I01"):
        gone_item.add(i)
        truth.add(("I01", key(items[i])))
    for n in range(want.get("I02", 0)):
        who = v_pool["M06"][-1 - n]
        extra_items.append(dict(bukrs=COMPANIES[n % 3], partner=partners[who]["PARTNER"], day=date(2026, 12, 18),
                                amount=-(184_250 + n * 61_375), zuonr=f"2026{1800000001 + n}001", rule="I02"))
    for i in take("I03"):
        posted[i]["amount"] += rnd.choice([-1, 1]) * rnd.randrange(600, 9_000)
        truth.add(("I03", key(items[i])))
    for i in take("I04"):
        posted[i]["amount"] *= -1
        truth.add(("I04", key(items[i])))
    for i in take("I05"):
        other = next(p for p in v_pool["M05"] if p != items[i]["vendor"])
        posted[i]["partner"] = partners[other]["PARTNER"]
        truth.add(("I05", key(items[i])))
    for i in take("I06", lambda i: items[i]["day"].day <= 12 and items[i]["day"].day != items[i]["day"].month):
        d = items[i]["day"]
        posted[i]["day"] = date(d.year, d.day, d.month)
        truth.add(("I06", key(items[i])))
    for n, i in enumerate(take("I07")):
        posted[i]["amount"] += (-1) ** n * (1 + n % 3)
        truth.add(("I07", key(items[i])))
    for i in take("I08"):
        extra_items.append(dict(posted[i], rule="I08"))
        truth.add(("I08", key(items[i])))

    posted = [p for i, p in enumerate(posted) if i not in gone_item] + extra_items
    target_items = []
    for n, p in enumerate(posted):
        belnr = f"{5100000001 + n}"
        target_items.append(dict(RBUKRS=p["bukrs"], BELNR=belnr, DOCLN="000001", LIFNR=p["partner"], ZUONR=p["zuonr"],
                                 BLDAT=p["day"].strftime("%Y%m%d"),
                                 BUDAT=KEY_DATE.strftime("%Y%m%d"), HSL=fmt_target(p["amount"])))
        if p.get("rule") == "I02":
            truth.add(("I02", f"{p['bukrs']}-{belnr}-000001"))

    # General ledger: random balances, one account closes the books, payables come from the items.
    old = list(mapping)
    unmapped = old[3:3 + want.get("G01", 0)]
    drifted = [(COMPANIES[n % 3], old[8 + n]) for n in range(want.get("G02", 0))]
    leg_gl, tgt_gl = [], []
    for b in COMPANIES:
        bal = {a: rnd.randrange(-40_000_000, 40_000_000) for a in old[1:]}
        bal[PAYABLES[0]] = sum(i["amount"] for i in items if i["bukrs"] == b)
        bal[old[0]] = -sum(bal.values())
        leg_gl += [dict(RBUKRS=b, RACCT=a, BALANCE=fmt_legacy(v, minus=True)) for a, v in sorted(bal.items())]
        new = {}
        for a, v in bal.items():
            if a == PAYABLES[0]:
                continue
            if a in unmapped:
                truth.add(("G01", b, a))
                continue
            if (b, a) in drifted:
                v += 125_000 + 3_340 * int(b[0])
                truth.add(("G02", b, mapping[a]))
            new[mapping[a]] = new.get(mapping[a], 0) + v
        new[PAYABLES[1]] = sum(p["amount"] for p in posted if p["bukrs"] == b)
        # SAP refuses an unbalanced posting, so whatever is wrong ends up here
        new[CLEARING[1]] = -sum(new.values())
        tgt_gl += [dict(RBUKRS=b, RACCT=a, HSL=fmt_target(v)) for a, v in sorted(new.items())]

    account_map = [dict(OLD=a, NEW=n, KIND="normal") for a, n in mapping.items() if a not in unmapped]
    account_map += [dict(OLD=PAYABLES[0], NEW=PAYABLES[1], KIND="payables"),
                    dict(OLD=CLEARING[0], NEW=CLEARING[1], KIND="clearing")]
    files = {
        "legacy": {
            "LFA1_LFBK.csv": vendors,
            "BSIK.csv": [dict(BUKRS=i["bukrs"], LIFNR=vendors[i["vendor"]]["LIFNR"], GJAHR="2026", BELNR=i["doc"],
                              BUZEI="001", BLDAT=i["day"].strftime("%d.%m.%Y"),
                              SHKZG="S" if i["amount"] > 0 else "H", DMBTR=fmt_legacy(abs(i["amount"])))
                         for i in items],
            "GL_BALANCES.csv": leg_gl,
            "ACCOUNT_MAP.csv": account_map,
        },
        "target": {
            "BUT000_BUT0BK.csv": [p for i, p in enumerate(partners) if i not in gone_partner] + extra_partners,
            "ACDOCA_AP.csv": target_items,
            "ACDOCA_GL.csv": tgt_gl,
        },
    }
    # Ledger findings are named by account; the company code is checked separately.
    return files, truth


def fmt_legacy(cents, minus=False):
    text = f"{abs(cents) // 100:,}".replace(",", ".") + f",{abs(cents) % 100:02d}"
    return text + ("-" if minus and cents < 0 else "")


def fmt_target(cents):
    return f"{'-' if cents < 0 else ''}{abs(cents) // 100}.{abs(cents) % 100:02d}"


def write(folder, files, truth):
    folder = Path(folder)
    for side, tables in files.items():
        (folder / side).mkdir(parents=True, exist_ok=True)
        for name, rows in tables.items():
            with open(folder / side / name, "w", encoding="utf-8", newline="") as f:
                w = csv.DictWriter(f, rows[0].keys(), delimiter=";")
                w.writeheader()
                w.writerows(rows)
    with open(folder / "answer_key.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["RULE", "RECORD"])
        w.writerows(sorted((t[0], "-".join(t[1:])) for t in truth))
    return folder / "legacy", folder / "target"
