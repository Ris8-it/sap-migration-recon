"""Does it find what is wrong, only what is wrong, and notice when it cannot explain something?"""

import random

import pytest

from recon import engine, synth

SMALL = dict(n_vendors=140, n_items=700)


def found(result):
    """Findings in the answer key's format: ledger findings also carry the company code."""
    return sorted((f.rule.id, f.bukrs, f.key) if f.rule.area == "General ledger" else (f.rule.id, f.key)
                  for f in result.findings)


def test_clean_migration_is_go(migrate):
    r, _ = migrate(**SMALL)
    assert r.findings == [] and r.go
    assert {c.status for c in r.controls} == {"ties"}


@pytest.mark.parametrize("load", synth.LOADS)
def test_demo_loads_find_exactly_what_was_planted(migrate, load):
    r, truth = migrate(synth.LOADS[load])
    assert found(r) == sorted(truth)
    assert r.go == (load == "Dress rehearsal")


@pytest.mark.parametrize("rule", [r.id for r in engine.load_rules()])
def test_each_rule_on_its_own(migrate, rule):
    r, truth = migrate({rule: 1}, **SMALL)
    assert truth and found(r) == sorted(truth)
    assert rule in {f.rule.id for f in r.findings}
    assert not [c for c in r.controls if c.unexplained]


@pytest.mark.parametrize("seed", range(25))
def test_random_companies_and_random_mistakes(migrate, seed):
    rnd = random.Random(seed)
    breaks = {r.id: rnd.randrange(4) for r in engine.load_rules()}
    r, truth = migrate(breaks, seed=seed, **SMALL)
    assert found(r) == sorted(truth)
    assert not [c for c in r.controls if c.unexplained]


@pytest.mark.parametrize("rule", ["I01", "I02", "I03", "I04", "I07", "I08", "G01", "G02"])
def test_a_missing_rule_leaves_money_unexplained(migrate, rule):
    """The safety net: take a rule away and the totals must stop adding up."""
    rules = [r for r in engine.load_rules() if r.id != rule]
    r, _ = migrate({rule: 2}, rules=rules, **SMALL)
    assert [c for c in r.controls if c.unexplained]
    assert not r.go and any("unexplained" in x for x in r.reasons)


def test_ledger_and_items_that_disagree_are_caught(migrate):
    """The payables account is changed directly, behind the open items' back."""
    def tamper(files):
        gl = files["target"]["ACDOCA_GL.csv"]
        pay = next(x for x in gl if x["RACCT"] == synth.PAYABLES[1])
        pay["HSL"] = synth.fmt_target(int(pay["HSL"].replace(".", "")) + 100)
    r, _ = migrate(tamper=tamper, **SMALL)
    assert "Target: open items = payables account" in {c.name for c in r.controls if c.unexplained}
    assert not r.go


def test_item_posted_to_a_partner_that_does_not_exist(migrate):
    def tamper(files):
        files["target"]["ACDOCA_AP.csv"][0]["LIFNR"] = "0099999999"
    r, _ = migrate(tamper=tamper, **SMALL)
    assert [f.rule.id for f in r.findings] == ["I05"]
    assert "unknown partner" in r.findings[0].target


def test_two_mistakes_on_one_item_are_both_reported_once(migrate):
    """Loaded twice, and the first copy has the wrong amount too."""
    def tamper(files):
        items = files["target"]["ACDOCA_AP.csv"]
        items.append(dict(items[0], BELNR="5199999999"))
        items[0]["HSL"] = "-999999.99"
    r, _ = migrate(tamper=tamper, **SMALL)
    assert sorted(f.rule.id for f in r.findings if f.rule.area == "Open items") == ["I03", "I08"]
    total = [c for c in r.controls if c.name == "Total of open items"]
    assert not [c for c in total if c.unexplained]


def test_equal_totals_do_not_hide_two_wrong_items(migrate):
    """One item 50.00 too high, another 50.00 too low: the total still agrees."""
    def tamper(files):
        a, b = [x for x in files["target"]["ACDOCA_AP.csv"] if x["RBUKRS"] == "1000"][:2]
        for item, change in ((a, 5000), (b, -5000)):
            cents = int(item["HSL"].replace(".", "")) + change
            item["HSL"] = synth.fmt_target(cents)
    r, _ = migrate(tamper=tamper, **SMALL)
    assert [f.rule.id for f in r.findings] == ["I03", "I03"]
    assert all(c.difference == 0 for c in r.controls)
    assert not r.go


def test_posting_on_the_key_date_is_not_a_difference(migrate):
    """Every item is posted on one day. Only a changed document date is a finding."""
    r, _ = migrate({"I06": 1}, **SMALL)
    assert r.key_date == "2026-12-31"
    assert [f.rule.id for f in r.findings] == ["I06"]


def test_every_finding_has_its_own_mark(migrate, settings):
    """Otherwise "79 - 49 fixed + 4 new = 34" on the page would not add up."""
    for breaks in synth.LOADS.values():
        r, _ = migrate(breaks)
        assert len(r.marks) == len(r.findings)


def test_same_problem_keeps_its_mark_between_loads(migrate, settings):
    first, _ = migrate(synth.LOADS["Mock load 1"])
    last, _ = migrate(synth.LOADS["Dress rehearsal"])
    assert last.marks < first.marks
