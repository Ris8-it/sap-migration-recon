import csv
import re

from recon import report, synth


def test_page_is_self_contained_and_complete(migrate):
    r, _ = migrate(synth.LOADS["Mock load 1"])
    page = report.html([r])
    assert not re.search(r'(src|href)="(https?:)?//', page) and "@import" not in page
    for rule in r.rules:
        assert rule.id in page
    for f in r.findings:
        assert f.key in page
    assert "Not ready <em>for sign-off" in page and "class=\"loads\"" not in page       # one load needs no tabs


def test_values_from_the_extract_cannot_inject_html(migrate):
    def tamper(files):
        files["target"]["BUT000_BUT0BK.csv"][3]["NAME_ORG1"] = "<script>alert(1)</script>"
    r, _ = migrate(tamper=tamper, n_vendors=140, n_items=700)
    page = report.html([r])
    assert "<script>alert" not in page and "&lt;script&gt;alert" in page


def test_csv_has_every_finding(migrate, tmp_path):
    r, _ = migrate(synth.LOADS["Mock load 1"])
    report.write_csv(tmp_path / "f.csv", r)
    with open(tmp_path / "f.csv", encoding="utf-8-sig", newline="") as f:
        assert len(list(csv.DictReader(f, delimiter=";"))) == len(r.findings)


def test_published_demo_page_matches_the_code(tmp_path):
    """docs/index.html is the demo report. If the code changes, publish it again."""
    from pathlib import Path

    from recon.__main__ import main
    main(["demo", "--out", str(tmp_path)])
    docs = Path(__file__).resolve().parent.parent / "docs" / "index.html"
    assert docs.read_text(encoding="utf-8") == (tmp_path / "report.html").read_text(encoding="utf-8"), \
        "run: python -m recon demo, then copy build/report.html to docs/index.html"
