"""Extracts that cannot be trusted must stop the run, and say where."""

import pytest

from recon import load, synth
from recon.__main__ import main


@pytest.mark.parametrize("text, cents", [("1.234,56", 123456), ("1.234,56-", -123456), ("0,05", 5),
                                         ("1234,56", 123456), ("12.345.678,90-", -1234567890)])
def test_legacy_amounts(text, cents):
    assert load.legacy_amount(text) == cents


@pytest.mark.parametrize("text", ["1,234.56", "1234.56", "-1.234,56", "1.23,45", "", "abc", "1.234,5"])
def test_amounts_in_another_format_are_refused(text):
    with pytest.raises(ValueError):
        load.legacy_amount(text)


@pytest.mark.parametrize("text", ["1.234,56", "1234,56", "1234.5", "1,234.56", "+1.00", ""])
def test_target_amounts_in_another_format_are_refused(text):
    with pytest.raises(ValueError):
        load.target_amount(text)


@pytest.mark.parametrize("cents", [0, 1, -1, 99, -100, 123456789, -123456789])
def test_amounts_survive_a_round_trip(cents):
    assert load.legacy_amount(synth.fmt_legacy(cents, minus=True)) == cents
    assert load.target_amount(synth.fmt_target(cents)) == cents


def test_iban_check():
    assert load.iban_ok("BE68539007547034")          # the example from the public IBAN documentation
    assert not load.iban_ok("BE68539007547035")
    assert not load.iban_ok("") and not load.iban_ok(None)
    assert all(load.iban_ok(synth.iban(c, n)) for c in ("BE", "DE", "NL") for n in (1, 10007, 987654321))


def broken(tmp_path, change):
    files, truth = synth.build(n_vendors=140, n_items=700)
    legacy, target = synth.write(tmp_path, files, truth)
    change(legacy, target)
    return legacy, target


def edit(path, old, new, line=1):
    rows = path.read_text(encoding="utf-8").splitlines()
    assert old in rows[line]
    rows[line] = rows[line].replace(old, new, 1)
    path.write_text("\n".join(rows) + "\n", encoding="utf-8")


CASES = {
    "missing file": (lambda leg, tgt: (tgt / "ACDOCA_AP.csv").unlink(), "missing file"),
    "missing column": (lambda leg, tgt: edit(leg / "BSIK.csv", "SHKZG", "SIGN", 0), "missing columns SHKZG"),
    "wrong date": (lambda leg, tgt: edit(leg / "BSIK.csv", ".2026;", ".26;"), "line 2"),
    "extra field": (lambda leg, tgt: edit(leg / "BSIK.csv", "2026;", "2026;x;"), "line 2"),
    "same vendor twice": (lambda leg, tgt: edit(leg / "LFA1_LFBK.csv", "0000100002", "0000100001", 2), "line 3"),
    "unknown sign": (lambda leg, tgt: edit(leg / "BSIK.csv", ";H;", ";X;",
                     next(i for i, x in enumerate((leg / "BSIK.csv").read_text().splitlines()) if ";H;" in x)), "SHKZG"),
}


@pytest.mark.parametrize("case", CASES)
def test_bad_extracts_stop_the_run(tmp_path, settings, case):
    change, message = CASES[case]
    legacy, target = broken(tmp_path, change)
    with pytest.raises(load.LoadError, match=message):
        load.open_run(legacy, target, settings)


def test_exit_codes(tmp_path, capsys):
    """0 go, 1 no-go, 2 cannot read: a scheduler or a pipeline can act on it."""
    for breaks, code in (({}, 0), ({"I04": 1}, 1)):
        legacy, target = synth.write(tmp_path / str(code), *synth.build(n_vendors=140, n_items=700, breaks=breaks))
        assert main(["run", str(legacy), str(target), "--out", str(tmp_path / "out")]) == code
    assert main(["run", str(tmp_path / "nowhere"), str(target)]) == 2
    assert "missing file" in capsys.readouterr().err


def test_bad_settings_are_refused(tmp_path):
    p = tmp_path / "s.toml"
    p.write_text("[tolerance]\namount_cents = 0.05\n[signoff]\n")
    with pytest.raises(load.LoadError, match="amount_cents"):
        load.read_settings(p)
