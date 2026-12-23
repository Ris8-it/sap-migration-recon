"""Run the rules, tie out the totals, decide.

A rule is one SQL file in rules/. Each row it returns is a finding and carries its
effect on the books in cents. The controls then compare totals and ask one question:
do the findings explain the whole difference? What they do not explain is a gap in
the rules, and it blocks the sign-off by itself.
"""

from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from .load import money

RULES_DIR = Path(__file__).parent / "rules"
SEVERITIES = ["critical", "high", "medium", "low", "info"]


@dataclass(frozen=True)
class Rule:
    id: str
    area: str
    severity: str
    title: str
    why: str
    fix: str
    sql: str


@dataclass(frozen=True)
class Finding:
    rule: Rule
    bukrs: str
    key: str
    legacy: str | None
    target: str | None
    impact: int
    cause: str

    @property
    def mark(self):
        """The same problem has the same mark in every load, so loads can be compared."""
        return self.rule.id, self.bukrs, self.key


@dataclass(frozen=True)
class Control:
    bukrs: str
    name: str
    expected: int
    actual: int
    explained: int = 0
    is_money: bool = True

    @property
    def difference(self):
        return self.actual - self.expected

    @property
    def unexplained(self):
        return self.difference - self.explained

    @property
    def status(self):
        if self.unexplained:
            return "unexplained"
        return "explained" if self.difference else "ties"


@dataclass
class Result:
    name: str
    rules: list
    findings: list
    controls: list
    settings: dict
    reasons: list = field(default_factory=list)
    key_date: str = ""          # the day the load posted on; empty if it used more than one

    @property
    def go(self):
        return not self.reasons

    @property
    def counts(self):
        c = Counter(f.rule.severity for f in self.findings)
        return {s: c[s] for s in SEVERITIES}

    @property
    def marks(self):
        return {f.mark for f in self.findings}


def load_rules(folder=RULES_DIR):
    rules = []
    for path in sorted(Path(folder).glob("*.sql")):
        text = path.read_text(encoding="utf-8")
        head, _, sql = text.partition("\n\n")
        meta = dict(line[3:].split(": ", 1) for line in head.splitlines())
        rule = Rule(sql=sql.strip(), **meta)
        if rule.id != path.stem or rule.severity not in SEVERITIES:
            raise ValueError(f"{path}: id or severity is wrong")
        rules.append(rule)
    order = "QMIG"
    return sorted(rules, key=lambda r: (order.index(r.id[0]), r.id))


def find(con, rules):
    out = []
    for rule in rules:
        for bukrs, key, legacy, target, impact, cause in con.execute(rule.sql + "\nORDER BY 1, 2"):
            out.append(Finding(rule, bukrs, key, legacy, target, impact, cause))
    return out


def tie_out(con, findings):
    """Compare totals per company code and hold them against the findings."""
    def one(sql, *args):
        return con.execute(sql, args).fetchone()[0] or 0

    def effect(area, bukrs):
        return sum(f.impact for f in findings if f.rule.area == area and f.bukrs == bukrs)

    kind = "(SELECT {} FROM account_map WHERE kind = '{}')".format
    controls = []
    for (b,) in con.execute("SELECT bukrs FROM leg_gl UNION SELECT bukrs FROM tgt_gl "
                            "UNION SELECT bukrs FROM leg_item UNION SELECT bukrs FROM tgt_item ORDER BY 1").fetchall():
        leg_ap = one("SELECT sum(amount) FROM leg_item WHERE bukrs = ?", b)
        tgt_ap = one("SELECT sum(amount) FROM tgt_item WHERE bukrs = ?", b)
        leg_recon = one(f"SELECT sum(balance) FROM leg_gl WHERE bukrs = ? AND account IN {kind('old', 'payables')}", b)
        tgt_recon = one(f"SELECT sum(balance) FROM tgt_gl WHERE bukrs = ? AND account IN {kind('new', 'payables')}", b)
        clearing = one(f"SELECT sum(balance) FROM tgt_gl WHERE bukrs = ? AND account IN {kind('new', 'clearing')}", b)
        ap, gl = effect("Open items", b), effect("General ledger", b)
        n = "SELECT count(*) FROM {} WHERE bukrs = ?".format
        items = Counter(f.rule.id for f in findings if f.bukrs == b)
        extra = one("SELECT count(*) - count(DISTINCT key) FROM tgt_item WHERE bukrs = ? "
                    "AND key IN (SELECT key FROM leg_item)", b)
        controls += [
            Control(b, "Legacy: open items = payables account", leg_recon, leg_ap),
            Control(b, "Legacy: trial balance is zero", 0, one("SELECT sum(balance) FROM leg_gl WHERE bukrs = ?", b)),
            Control(b, "Number of open items", one(n("leg_item"), b), one(n("tgt_item"), b),
                    items["I02"] + extra - items["I01"], is_money=False),
            Control(b, "Total of open items", leg_ap, tgt_ap, ap),
            Control(b, "Target: open items = payables account", tgt_recon, tgt_ap),
            Control(b, "Target: trial balance is zero", 0, one("SELECT sum(balance) FROM tgt_gl WHERE bukrs = ?", b)),
            Control(b, "Migration clearing accounts net to zero", 0, clearing, -(ap + gl)),
        ]
    return controls


def decide(findings, controls, settings):
    """The reasons not to go live. An empty list means go."""
    reasons = []
    counts = Counter(f.rule.severity for f in findings)
    for level in ("critical", "high", "medium"):
        if counts[level] > settings[f"max_{level}"]:
            reasons.append(f"{counts[level]} {level} finding{'' if counts[level] == 1 else 's'}, limit {settings[f'max_{level}']}")
    for c in controls:
        if abs(c.unexplained) > (settings["unexplained_cents"] if c.is_money else 0):
            amount = money(c.unexplained) if c.is_money else c.unexplained
            reasons.append(f"company {c.bukrs}: {amount} unexplained in '{c.name}'")
        elif c.name.startswith("Migration clearing") and abs(c.actual) > settings["clearing_cents"]:
            reasons.append(f"company {c.bukrs}: EUR {money(c.actual)} left on the clearing accounts")
    return reasons


def reconcile(con, name, settings, rules=None):
    rules = load_rules() if rules is None else rules
    findings = find(con, rules)
    controls = tie_out(con, findings)
    days = [d for d, in con.execute("SELECT DISTINCT posted FROM tgt_item")]
    return Result(name, rules, findings, controls, settings, decide(findings, controls, settings),
                  days[0] if len(days) == 1 else "")
