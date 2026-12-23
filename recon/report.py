"""The report: one migration in six steps, then every record.

Each dot is an open item. The steps follow the items from the old system to the new one, name
the mistakes, add up what they did to the total, and decide. The records below hold the detail:
old and new value, why it matters, what to do, and the SQL that found it. One HTML file, no
server, no internet. Without JavaScript the text and all records are still there.
"""

import base64
import csv
import json
import re
import zlib
from html import escape as esc
from itertools import groupby
from pathlib import Path

from .engine import SEVERITIES
from .load import money

HERE = Path(__file__).parent
MAX_ROWS = 200      # per rule on the page; the CSV always has all of them
MAX_DOTS = 2400
STEPS = ["Before", "The move", "The differences", "The money", "The verdict", "The records"]
# what the reader sees: four kinds of mistake, each with its rules and a plain name for them
KINDS = [
    ("Did not arrive", "in the old system only", {"I01v": "Vendor never loaded", "I01": "No known cause"}),
    ("Should not be there", "in the new system only, or twice", {"I02": "Not open in ECC", "I08": "Loaded twice"}),
    ("Wrong money", "arrived with another amount", {"I04": "Sign reversed", "I03": "Wrong amount", "I07": "Rounding"}),
    ("Wrong details", "right amount, wrong data", {"I05": "Wrong vendor", "I06": "Wrong document date"}),
]
KIND = {group: k for k, (_, _, names) in enumerate(KINDS) for group in names}
NAME = {group: name for _, _, names in KINDS for group, name in names.items()}
CAUSE = {**NAME, "I01v": "Missing, vendor never loaded", "I01": "Missing, no known cause"}
OWNER = {"Open items": "Accounts payable lead", "Vendor master": "Master data lead",
         "Legacy quality": "Master data lead", "General ledger": "General ledger lead"}
COUNT, TOTAL = "Number of open items", "Total of open items"


def text(name):
    return (HERE / name).read_text(encoding="utf-8")


def plural(n, word):
    return f"{n:,} {word}{'' if n == 1 else 's'}"


def signed(cents):
    return ("+" if cents > 0 else "\u2212" if cents < 0 else "") + money(abs(cents))


def total(r, name):
    """A control added up over all companies: old, new."""
    hits = [c for c in r.controls if c.name == name]
    return sum(c.expected for c in hits), sum(c.actual for c in hits)


def group(f):
    """The rule, except that items missing with their vendor stand apart: one repair brings them all back."""
    return "I01v" if f.rule.id == "I01" and f.cause else f.rule.id


def hits_of(r, name):
    return [f for f in r.findings if group(f) == name]


def effect(findings):
    """How much more debt the new system shows. Payables are credits, so the sign turns."""
    return -sum(f.impact for f in findings)


def box(title, body):
    return f'<aside><b>{title}</b>{body}</aside>'


# ---- the dots --------------------------------------------------------------

def companies(r):
    """(company, items in the old system, items in the new one). Many companies become one block."""
    rows = [(c.bukrs, c.expected, c.actual) for c in r.controls if c.name == COUNT]
    return rows if len(rows) <= 4 else [("", *total(r, COUNT))]


def dots(results):
    """Seat every item in its company's block. A wrong item keeps its seat in every load."""
    first = companies(results[0])
    old = sum(n for _, n, _ in first)
    scale = min(1, MAX_DOTS / max(1, old))
    sizes = [max(1, round(n * scale)) for _, n, _ in first]
    starts = [sum(sizes[:k]) for k in range(len(sizes))]
    block = {b: k for k, (b, _, _) in enumerate(first)}
    seat, taken, extra = {}, set(), {}
    loads = []
    for r in results:
        rows = []
        for rule_id in KIND:
            mine = {}
            for f in hits_of(r, rule_id)[:120]:
                k = block.get(f.bukrs, 0)
                if rule_id in ("I02", "I08"):               # arrived without having left
                    at = extra.setdefault((rule_id, f.key), (len(extra), k))[0] + sum(sizes)
                elif f.key in seat:
                    at = seat[f.key]
                else:
                    free = [s for s in range(sizes[k]) if starts[k] + s not in taken]
                    if not free:
                        continue
                    at = seat[f.key] = starts[k] + free[zlib.crc32(f.key.encode()) % len(free)]
                    taken.add(at)
                mine[at] = [at, f.key, f.legacy or "nothing", f.target or "nothing"]
            rows.append({"id": rule_id, "kind": KIND[rule_id], "dots": list(mine.values()), "effect": effect(hits_of(r, rule_id))})
        loads.append({"rows": rows, "word": "Go" if r.go else "No-go", "gap": -total(r, TOTAL)[1] + total(r, TOTAL)[0],
                      "arrive": [n for _, _, n in companies(r)]})
    page = {"sizes": sizes, "leave": [n for _, n, _ in first], "extra": [k for _, k in extra.values()], "loads": loads}
    return json.dumps(page, separators=(",", ":")).replace("<", "\\u003c")


# ---- what stands around the dots -------------------------------------------

def systems(r):
    def one(side, name, what, tables, column):
        blocks = "".join(f'''<li><span>{f"<span class=wide>Company code </span>{esc(c[0])}" if c[0] else "All company codes"}</span><span class="n">{c[column]:,}</span><i></i></li>'''
                         for c in companies(r))
        n = total(r, COUNT)[column - 1]
        return f'''<section class="panel {side}"><header><h3>{name} <em>{what}</em></h3><strong class="n">{n:,}</strong></header>
<ul>{blocks}</ul><footer>{tables}</footer></section>'''
    return ('<div class="scene systems">'
            + one("old", "SAP ECC", "the old system", "Open items in table BSIK", 1)
            + one("new", "SAP S/4HANA", "the new system", "Open items in table ACDOCA", 2) + "</div>")


def differences(r, before):
    panels = []
    for k, (title, what, names) in enumerate(KINDS):
        rows, sum_ = [], 0
        for rule_id, name in names.items():
            n = len(hits_of(r, rule_id))
            sum_ += n
            was = len(hits_of(before, rule_id)) if before else n
            why = next((x.why for x in r.rules if x.id == rule_id[:3]), "")
            rows.append(f'''<li><button type="button" data-rule="{rule_id}" data-go="{rule_id[:3]}" data-tip="{esc(why)}"{"" if n else " disabled"}><span>{name}</span><i></i>
<span class="n">{f"<s>{was}</s> " if was != n else ""}{n:,}</span></button></li>''')
        example = next((f for rule_id in names for f in hits_of(r, rule_id)), None)
        if example:
            a, b = (x.replace("-", chr(8722)) if re.fullmatch(r"-?[\d,]+\.\d\d", raw or "") else x
                    for x, raw in zip(compare(example.legacy, example.target), (example.legacy, example.target)))
            shown = f'''<div class="eg"><span>For example</span><b>{esc(example.key)}</b><span>Old</span><b>{a}</b><span>New</span><b>{b}</b></div>'''
        else:
            shown = '<div class="eg none"><em>None in this load</em></div>'
        panels.append(f'''<section class="panel k{k}"><header><h3>{title}</h3><strong class="n">{sum_:,}</strong></header>
<p><em>{what}</em></p>{shown}<ul>{"".join(rows)}</ul></section>''')
    return f'<div class="scene differences">{"".join(panels)}</div>'


def ledger(r):
    """The difference twice: by company code, and by cause. Both end in the same number."""
    parts = [c for c in r.controls if c.name == TOTAL]
    lines = [(c.bukrs, -c.expected, -c.actual, -c.difference, -c.explained, -c.unexplained) for c in parts]
    whole = tuple(sum(x[k] for x in lines) for k in range(1, 6))

    def row(name, old, new, *rest):
        return (f'<td>{name}</td><td class="n">{money(old)}</td><td class="n">{money(new)}</td>'
                + "".join(f'<td class="n{" weak" if k == 1 else ""}">{signed(x)}</td>' for k, x in enumerate(rest)))
    codes = "".join(f"<tr>{row(esc(x[0]), *x[1:])}</tr>" for x in lines) if len(lines) <= 6 else ""
    moved = {g: effect(hits_of(r, g)) for g in KIND}
    top = max([abs(e) for e in moved.values()] + [1])
    causes = []
    for g, e in moved.items():
        n = len(hits_of(r, g))
        wide = max(.6, round(500 * abs(e) / top) / 10) if e else 0
        causes.append(f'''<tr class="k{KIND[g]}{"" if n else " zero"}" data-rule="{g}"><td><i></i></td><td>{CAUSE[g]}</td><td class="n">{n:,}</td>
<td class="bars"><span class="{"minus" if e < 0 else "plus"}"><u style="width:{wide}%"></u></span></td><td class="n">{signed(e)}</td></tr>''')
    return f'''<div class="scene money"><section class="panel"><table class="codes"><thead><tr><th>Company code</th><th class="n">Old system</th>
<th class="n">New system</th><th class="n">Difference</th><th class="n weak">Explained</th><th class="n">Left</th></tr></thead><tbody>{codes}</tbody>
<tfoot><tr>{row("Total", *whole)}</tr></tfoot></table></section>
<section class="panel"><table class="causes"><thead><tr><th></th><th>Cause</th><th class="n">Items</th><th></th><th class="n">Effect on debt</th></tr></thead>
<tbody>{"".join(causes)}</tbody><tfoot><tr><td></td><td>Total</td><td></td><td></td><td class="n">{signed(sum(moved.values()))}</td></tr></tfoot></table></section></div>'''


def at_risk(r):
    """What paying every open item would do. Exposure, not a forecast."""
    again = sum(max(0, -f.impact) for g in ("I02", "I08") for f in hits_of(r, g))
    stake = [int(re.sub(r"[^0-9-]", "", f.cause)) for f in hits_of(r, "I05")]
    credits = sum(-f.impact // 2 for f in hits_of(r, "I04") if f.impact < 0)       # a credit note that now looks like a bill
    return again, sum(-x for x in stake if x < 0), credits, len(hits_of(r, "M04"))


def verdict(i, results):
    """The same five tests as engine.decide, and beside them what the open mistakes would cost."""
    r = results[i]
    s = r.settings
    clearing = max((abs(c.actual) for c in r.controls if c.name.startswith("Migration clearing")), default=0)
    unexplained = max((abs(c.unexplained) for c in r.controls if c.is_money), default=0)
    count_off = any(c.unexplained for c in r.controls if not c.is_money)
    tests = [(f"{level.capitalize()} findings", f"{r.counts[level]:,}", f"{s[f'max_{level}']:,}", r.counts[level] <= s[f"max_{level}"])
             for level in ("critical", "high", "medium")]
    tests.append(("Clearing account", money(clearing), money(s["clearing_cents"]), clearing <= s["clearing_cents"]))
    tests.append(("Unexplained money", money(unexplained), money(s["unexplained_cents"]),
                  unexplained <= s["unexplained_cents"] and not count_off))
    rows = "".join(f'''<tr class="{'pass' if ok else 'fail'}"><td>{name}</td><td class="n">{value}</td><td class="n">{limit}</td><td class="mark">{"Pass" if ok else "Stop"}</td></tr>'''
                   for name, value, limit, ok in tests)
    risks = [at_risk(x) for x in results]

    def risk(name, k, show):
        return f"<tr><td>{name}</td>" + "".join(f'<td class="n{" now" if j == i else ""}">{show(x[k])}</td>' for j, x in enumerate(risks)) + "</tr>"
    heads = "".join(f'<th class="n{" now" if j == i else ""}">{"&nbsp;".join(esc(x.name).rsplit(" ", 1)) if x.name[-1:].isdigit() else esc(x.name)}</th>' for j, x in enumerate(results))
    return f'''<div class="scene verdict"><div class="word"></div><div class="pair">
<section class="panel"><table><thead><tr><th>Test</th><th class="n">Found</th><th class="n">Allowed</th><th></th></tr></thead><tbody>{rows}</tbody></table></section>
<section class="panel"><table><thead><tr><th>If every open item were paid</th>{heads}</tr></thead><tbody>{risk("Paid again", 0, money)}{risk("To the wrong vendor", 1, money)}
{risk("Credits paid as bills", 2, money)}{risk("Changed bank accounts", 3, "{:,}".format)}</tbody></table><p>Euros and accounts. Exposure, not a forecast. Due dates and payment blocks are not checked.</p></section></div></div>'''


def same(r):
    wrong = {f.key for rule_id in KIND if rule_id != "I02" for f in hits_of(r, rule_id)}
    return f'<div class="same"><span><b>{total(r, COUNT)[0] - len(wrong):,}</b> <em>identical</em></span><i></i></div>'


# ---- the text beside them --------------------------------------------------

def story(i, results, note):
    r, before = results[i], results[i - 1] if i else None
    after = results[i + 1] if i + 1 < len(results) else None
    left, arrived = total(r, COUNT)
    old, new = total(r, TOTAL)
    gap = old - new
    wrong = len({f.key for g in KIND for f in hits_of(r, g)})
    others = sum(group(f) not in KIND for f in r.findings)
    explained = not any(c.unexplained for c in r.controls)
    since = box(f"Since {esc(before.name).lower()}", f"{len(before.marks - r.marks)} findings fixed, {len(r.marks - before.marks)} new.") if before else ""
    if arrived == left:
        moved = "The count agrees. That alone proves little: one item lost and one loaded twice would cancel out."
    else:
        moved = f"{abs(left - arrived):,} {'fewer' if arrived < left else 'more'}. A count shows that something is wrong, but not what, and not where."

    # one repair or many?
    lost = hits_of(r, "I01v")
    vendors = len({f.cause for f in lost})
    missing = len(lost) + len(hits_of(r, "I01"))
    if lost:
        which = f"All {missing} missing items belong" if len(lost) == missing and missing > 1 else f"{len(lost)} of the {missing} missing items belong"
        them = "one vendor that was" if vendors == 1 else f"{vendors} vendors that were"
        root = box("One cause, many findings", f"{which} to {them} never loaded. Load {'that vendor' if vendors == 1 else 'those vendors'} first and the items can follow.")
    else:
        root = ""

    rest = gap - sum(effect(hits_of(r, g)) for g in KIND)
    against = [(c.bukrs, -c.difference) for c in r.controls if c.name == TOTAL and -c.difference * gap < 0]
    if gap < 0:
        cash = "Less debt is not good news here. Bills the company owes are missing from the new system, so nobody would pay them."
    elif gap:
        cash = "The new system shows bills the company does not owe, or owes only once."
    else:
        cash = "Both systems show the same debt for every company code." if not any(c.difference for c in r.controls if c.name == TOTAL) else "The company codes differ, but the differences cancel out."
    cancel = [f for f in hits_of(r, "I07") if f.impact]
    if against:
        cash += "".join(f" Company code {esc(b)} goes the other way, with {money(abs(x))} more." if x > 0 else f" Company code {esc(b)} goes the other way, with {money(abs(x))} less." for b, x in against)
    elif cancel and not effect(cancel):
        cash += f" {plural(len(cancel), 'rounding difference')} of a few cents cancel out."

    medium, risk = r.counts["medium"], at_risk(r)
    if r.go:
        head = f"Ready for sign-off, <em>with {plural(medium, 'open point')}.</em>" if medium else "Ready <em>for sign-off.</em>"
        end = "Every difference is known and inside the agreed limits." + (f" The {plural(medium, 'medium finding')} still {'needs an owner' if medium == 1 else 'need an owner'} before cutover." if medium else "")
    else:
        head = "Not ready <em>for sign-off.</em>"
        end = "Every difference is explained, but the mistakes are still in the new system." if explained else "Part of the difference has no explanation yet."
    was = at_risk(before) if before else None
    if was and risk[1] > was[1] and len(r.findings) < len(before.findings):
        end_box = box("Fewer findings, one bigger problem", f"Findings fell from {len(before.findings)} to {len(r.findings)}, but the money going to the wrong vendor rose from {money(was[1])} to {money(risk[1])} euros.")
    else:
        end_box = ""
    key = f"{r.key_date[8:]}.{r.key_date[5:7]}.{r.key_date[:4]}" if r.key_date else "more than one"
    follow = f'<a class="next" href="#load-{i + 1}">Try {esc(after.name).lower()}</a>' if after else ""
    parts = [
        f'''<h1>Did everything <em>arrive?</em></h1><p>A company replaces its old SAP system with a new one, and every unpaid bill has to come along. Lose one and a supplier is not paid. Load one twice and it can be paid twice.</p><p>This report checks all {left:,} open items, one by one.</p>
<dl><div><dt>Key date</dt><dd>{key}</dd></div><div><dt>Company codes</dt><dd>{sum(c.name == TOTAL for c in r.controls)}</dd></div><div><dt>Currency</dt><dd>EUR</dd></div></dl>
{f'<p class="note">{note}</p>' if note else ""}<a class="next" href="#step-1">Start the move</a>''',
        f'<h2>{left:,} leave. <em>{arrived:,} arrive.</em></h2><p>{moved}</p>{since}',
        f'''<h2>{plural(wrong, "item")} <em>{"is" if wrong == 1 else "are"} not the same.</em></h2><p>Every item is compared with its original. Each mistake gets a name, because each needs a different repair.</p>
{root}{box("Also checked", f"Vendors and ledger accounts, with {plural(others, 'more finding')}. They are in the records.") if others else ""}''',
        f'''<h2>{f"{money(abs(gap))} euros <em>{'less' if gap < 0 else 'more'} debt.</em>" if gap else "The debt <em>is the same.</em>"}</h2><p>{cash}</p>
<p class="rest"><span>{signed(rest)}</span> <em>left unexplained</em></p><p class="small">If one cent were left, a check would be missing, and that alone would stop the go-live.</p>''',
        f'<h2>{head}</h2><p>{end}</p>{end_box}<p class="links">{follow}<a class="{"quiet" if follow else "next"}" href="#r{i}-sheet">{"Sign-off sheet" if follow else "Open the sign-off sheet"}</a></p>',
    ]
    return f'<div class="steps" id="load-{i}">' + "".join(f"<section><div>{x}</div></section>" for x in parts) + "</div>"


# ---- the records -----------------------------------------------------------

def compare(old, new):
    """Mark the part that differs, so nobody has to compare two IBANs by eye."""
    if not old or not new:
        return esc(old or "nothing"), esc(new or "nothing")
    if len(old) == len(new):
        runs = [(differ, [i for i, _ in run]) for differ, run in groupby(enumerate(zip(old, new)), lambda x: x[1][0] != x[1][1])]
        return tuple("".join(f"<mark>{esc(x[at[0]:at[-1] + 1])}</mark>" if differ else esc(x[at[0]:at[-1] + 1]) for differ, at in runs)
                     for x in (old, new))
    a = 0
    while a < min(len(old), len(new)) and old[a] == new[a]:
        a += 1
    z = 0
    while z < min(len(old), len(new)) - a and old[-1 - z] == new[-1 - z]:
        z += 1

    def show(x):
        mid = x[a:len(x) - z]
        return esc(x[:a]) + (f"<mark>{esc(mid)}</mark>" if mid else "") + esc(x[len(x) - z:])
    return show(old), show(new)


def tone(rule):
    return f"k{KIND[rule.id]}" if rule.id in KIND else "k9"


def cell(shown, raw, label):
    """Amounts stand right and carry a real minus sign."""
    if re.fullmatch(r"-?[\d,]+\.\d\d", raw or ""):
        return f'<td class="n" data-l="{label}"><span>{shown.replace("-", chr(8722))}</span></td>'
    return f'<td data-l="{label}"><span>{shown}</span></td>'


def article(i, rule, hits, before):
    old_marks = before.marks if before else None
    cash, notes = any(f.impact for f in hits), any(f.cause for f in hits)
    turn = -1 if rule.area == "Open items" else 1
    rows = []
    for f in hits[:MAX_ROWS]:
        a, b = compare(f.legacy, f.target)
        new = "<em>new</em>" if old_marks is not None and f.mark not in old_marks else ""
        rows.append(f'<tr><td data-l="Record">{esc(f.key)}{new}</td>{cell(a, f.legacy, "Old system")}{cell(b, f.target, "New system")}'
                    + (f'<td class="n" data-l="Effect">{signed(turn * f.impact)}</td>' if cash else "") + (f'<td data-l="Note">{esc(f.cause).replace("-", chr(8722), 1) if f.cause.startswith("-") else esc(f.cause)}</td>' if notes else "") + "</tr>")
    amounts = "n" if all(re.fullmatch(r"-?[\d,]+\.\d\d", x) for f in hits for x in (f.legacy, f.target) if x) else ""
    key = '<p class="small">Record: company code, then fiscal year, document and line. A minus is money owed to a vendor.</p>' if rule.area == "Open items" else ""
    more = f"<p>First {MAX_ROWS} of {len(hits):,}. The CSV has them all.</p>" if len(hits) > MAX_ROWS else ""
    money_line = f", <b>{signed(turn * sum(f.impact for f in hits))}</b> euros {'of debt' if turn < 0 else 'on the accounts'}" if cash else ", no effect on any total" if rule.area != "General ledger" else ""
    return f'''<article id="r{i}-{rule.id}" class="{tone(rule)}"><header><h3>{esc(rule.title)}</h3><p><b class="sev {rule.severity}">{rule.severity}</b>
{plural(len(hits), "record")}{money_line}</p></header>
<div class="why"><aside><b>Why it matters</b>{esc(rule.why)}</aside><aside><b>What to do</b>{esc(rule.fix)}</aside></div>
<div class="scroll"><table><thead><tr><th>Record</th><th class="{amounts}">Old system</th><th class="{amounts}">New system</th>{'<th class="n">Effect</th>' if cash else ""}{"<th>Note</th>" if notes else ""}</tr></thead>
<tbody>{"".join(rows)}</tbody></table></div>{more}{key}
<details><summary>Show the check in SQL ({rule.id})</summary><pre>{esc(rule.sql)}</pre></details></article>'''


def controls(i, r):
    blocks = []
    for bukrs in dict.fromkeys(c.bukrs for c in r.controls):
        rows = []
        for c in (c for c in r.controls if c.bukrs == bukrs):
            show = (lambda x: money(x).replace("-", chr(8722))) if c.is_money else (lambda x: f"{x:,}".replace("-", chr(8722)))
            blocked = c.name.startswith("Migration clearing") and abs(c.actual) > r.settings["clearing_cents"]
            state = "must be cleared" if blocked else {"ties": "agrees"}.get(c.status, c.status)
            rows.append(f'''<tr><td data-l="Control">{esc(c.name)}</td><td class="n" data-l="Expected">{show(c.expected)}</td><td class="n" data-l="Found">{show(c.actual)}</td>
<td class="n" data-l="Difference">{show(c.difference)}</td><td data-l="Result"{' class="bad"' if blocked or c.status == "unexplained" else ""}>{state}</td></tr>''')
        blocks.append(f'<tbody><tr class="code"><th colspan="5">Company code {esc(bukrs)}</th></tr>{"".join(rows)}</tbody>')
    agree = sum(c.status == "ties" for c in r.controls)
    return f'''<article id="r{i}-totals" class="k9"><header><h3>Control totals</h3><p>{agree} of {len(r.controls)} agree</p></header>
<div class="why"><aside><b>Signs</b>This table shows ledger signs: payables are credits and carry a minus. The money step shows the same amounts as debt.</aside>
<aside><b>Clearing accounts</b>SAP books every load against them. When everything has arrived they are at zero.</aside></div>
<div class="scroll whole"><table><thead><tr><th>Control</th><th class="n">Expected</th><th class="n">Found</th><th class="n">Difference</th>
<th>Result</th></tr></thead>{"".join(blocks)}</table></div></article>'''


def sheet(i, r, found, note):
    """What a controller would sign: decision, basis, open findings with an owner, and what was not checked."""
    medium = r.counts["medium"]
    decision = "No-go" if not r.go else "Go, with conditions" if medium else "Go"
    key = f"{r.key_date[8:]}.{r.key_date[5:7]}.{r.key_date[:4]}" if r.key_date else "more than one posting date"
    todo = {"critical": "Repair, then reload", "high": "Repair, then reload", "medium": "Repair or accept",
            "low": "For information", "info": "For information"}
    rows = "".join(f'''<tr><td data-l="Finding">{esc(rule.title)}</td><td data-l="Severity"><span class="sev {rule.severity}">{rule.severity}</span></td><td class="n" data-l="Records">{len(hits):,}</td>
<td data-l="Owner (example)">{OWNER.get(rule.area, "To be named")}</td><td data-l="Action">{todo[rule.severity]}</td></tr>''' for rule, hits in found if hits)
    lines = "".join(f"<div><dt>{x}</dt><dd></dd></div>" for x in ("Prepared by, date", "Reviewed by, date", "Decided by, date"))
    return f'''<article id="r{i}-sheet" class="sheet k9"><header><h3>Sign-off sheet</h3><button type="button" class="print">Print</button></header>
<p>Payables and balances, SAP ECC to S/4HANA, {esc(r.name).lower()}{". Example on invented data" if note else ""}</p>
<dl><div><dt>Decision</dt><dd class="{"" if r.go else "bad"}">{decision}</dd></div><div><dt>Key date</dt><dd>{key}</dd></div>
<div><dt>Findings</dt><dd>{len(r.findings):,}</dd></div><div><dt>Unexplained</dt><dd>{money(max((abs(c.unexplained) for c in r.controls if c.is_money), default=0))} EUR</dd></div></dl>
<div class="scroll whole"><table><thead><tr><th>Finding</th><th>Severity</th><th class="n">Records</th><th>Owner (example)</th><th>Action</th></tr></thead><tbody>{rows}</tbody></table></div>
<div class="why"><aside><b>Not checked</b>Customers, assets, stock and history. Payment terms, due dates and payment blocks. Amounts in document currency. Special G/L items such as down payments.</aside>
<aside><b>Taken as given</b>The extract holds the leading ledger only, vendor lines not cleared at the key date. The load posts on the key date and keeps the original document date. Old keys are kept in BPEXT and ZUONR.</aside></div>
<dl class="sign">{lines}</dl></article>'''


def records(i, r, before, note, credit):
    found = [(rule, [f for f in r.findings if f.rule is rule])
             for rule in sorted(r.rules, key=lambda x: SEVERITIES.index(x.severity))]
    index = [f'''<h4>Sign-off</h4><a class="k9 meta" href="#r{i}-sheet"><span>Sign-off sheet</span><small></small><span class="n"></span></a>
<a class="k9 meta" href="#r{i}-totals"><span>Control totals</span><small></small><span class="n">{len(r.controls)}</span></a>''']
    sheets = [sheet(i, r, found, note), controls(i, r)]
    for area in ("Open items", "Vendor master", "Legacy quality", "General ledger"):
        mine = [(rule, hits) for rule, hits in found if rule.area == area and hits]
        links = "".join(f'''<a class="{tone(rule)}" href="#r{i}-{rule.id}"><span>{esc(rule.title)}</span><small>{rule.severity}</small><span class="n">{len(hits):,}</span></a>'''
                        for rule, hits in mine)
        if links:
            index.append(f"<h4>{area}</h4>{links}")
        sheets += [article(i, rule, hits, before) for rule, hits in mine]
    clean = [rule.title if rule.title[:4].isupper() else rule.title[0].lower() + rule.title[1:] for rule, hits in found if not hits]
    passed = f"<p class=\"clean\"><b>Found nothing:</b> {esc(', '.join(clean))}.</p>" if clean else ""
    return f'''<section class="records" data-load="{i}"><header><h2>{plural(len(r.findings), "finding")}, <em>one by one</em></h2>
<label class="find"><span>Find a vendor or document</span><input type="search" placeholder="1900000169"></label></header>
<div class="desk"><nav class="index" aria-label="Checks">{"".join(index)}{passed}</nav><div class="sheets">{"".join(sheets)}</div></div><p class="nothing" hidden></p>{credit}</section>'''


# ---- the page --------------------------------------------------------------

def html(results, note="", credit=""):
    near = [(results[i - 1] if i else None, r, results[i + 1] if i + 1 < len(results) else None) for i, r in enumerate(results)]
    loads = "".join(f'<a href="#load-{i}"><b>{esc(r.name)}</b><span>{plural(len(r.findings), "finding")}</span></a>' for i, r in enumerate(results))
    scenes = "".join(f'<div class="scenes {"go" if r.go else "start" if not i else "mid"}">{systems(r)}{differences(r, b)}{ledger(r)}{verdict(i, results)}{same(r)}</div>'
                     for i, (b, r, _) in enumerate(near))
    stories = "".join(story(i, results, note) for i in range(len(results)))
    sheets = "".join(records(i, r, b, note, credit) for i, (b, r, _) in enumerate(near))
    track = "".join(f'<li><button type="button"><i></i><span>{x}</span></button></li>' for x in STEPS)
    face = "".join(f'@font-face{{font-family:{family};font-weight:{weight};font-style:{style};src:url(data:font/woff2;base64,'
                   f'{base64.b64encode((HERE / "fonts" / name).read_bytes()).decode()}) format("woff2")}}'
                   for family, weight, style, name in (("Hanken", "400 700", "normal", "hanken.woff2"), ("News", "500", "normal", "newsreader.woff2"),
                                                       ("News", "500", "italic", "newsreader-italic.woff2")))
    return f'''<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Did everything arrive? An SAP migration, reconciled</title>
<meta name="description" content="Did every vendor, open item and balance arrive in SAP S/4HANA? A worked example on synthetic data.">
<style>{face}{text("report.css")}</style></head><body>
<header class="bar"><span>SAP ECC to S/4HANA, <em>reconciled</em></span>{f'<nav class="loads" aria-label="Migration loads">{loads}</nav>' if len(results) > 1 else ""}</header>
<main><div class="story"><div class="stage">{scenes}<canvas aria-hidden="true"></canvas></div>{stories}</div>{sheets}</main>
<div class="track"><button type="button" class="back" aria-label="Previous step"></button><ol>{track}</ol><button type="button" class="fore" aria-label="Next step"></button></div>
<p class="tip" role="status"></p>
<script type="application/json" id="dots">{dots(results)}</script><script>{text("report.js")}</script></body></html>'''


def write_csv(path, result):
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow("rule severity title company record legacy target effect note what_to_do".split())
        for x in result.findings:
            w.writerow([x.rule.id, x.rule.severity, x.rule.title, x.bukrs, x.key, x.legacy, x.target,
                        money(x.impact), x.cause, x.rule.fix])
