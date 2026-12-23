"""Read SAP-style extracts into SQLite, strictly.

Legacy files look like an ECC download: German number format, a trailing minus,
an S/H debit-credit flag, dates as DD.MM.YYYY. Target files look like S/4HANA:
signed amounts and dates as YYYYMMDD. Both end up as integer cents and ISO dates.
A value that cannot be read stops the run with its file and line. It is never guessed.
"""

import csv
import re
import sqlite3
import tomllib
from datetime import datetime
from pathlib import Path

LEGACY_AMOUNT = re.compile(r"(\d{1,3}(?:\.\d{3})*|\d+),(\d{2})(-?)")
TARGET_AMOUNT = re.compile(r"(-?)(\d+)\.(\d{2})")


class LoadError(Exception):
    """An extract that cannot be trusted. The message says where."""


def legacy_amount(text):
    """'1.234,56-' -> -123456"""
    m = LEGACY_AMOUNT.fullmatch(text.strip())
    if not m:
        raise ValueError(f"not a legacy amount: {text!r}")
    cents = int(m[1].replace(".", "")) * 100 + int(m[2])
    return -cents if m[3] else cents


def target_amount(text):
    """'-1234.56' -> -123456"""
    m = TARGET_AMOUNT.fullmatch(text.strip())
    if not m:
        raise ValueError(f"not a target amount: {text!r}")
    cents = int(m[2]) * 100 + int(m[3])
    return -cents if m[1] else cents


def date(text, fmt):
    return datetime.strptime(text, fmt).date().isoformat()


def signed(row):
    """ECC keeps the amount positive and the sign in SHKZG: S = debit, H = credit."""
    flag = row["SHKZG"]
    if flag not in ("S", "H"):
        raise ValueError(f"SHKZG must be S or H, got {flag!r}")
    amount = legacy_amount(row["DMBTR"])
    return amount if flag == "S" else -amount


def item_key(bukrs, assignment):
    """Company code plus the old document key, which the load writes into ZUONR."""
    return f"{bukrs}-{assignment}"


# file -> (table, required columns, how one row becomes a record)
LEGACY = {
    "LFA1_LFBK.csv": ("leg_vendor", "LIFNR NAME1 LAND1 STCEG IBAN", lambda r: (
        r["LIFNR"], r["NAME1"], r["LAND1"], r["STCEG"], r["IBAN"])),
    "BSIK.csv": ("leg_item", "BUKRS LIFNR GJAHR BELNR BUZEI BLDAT SHKZG DMBTR", lambda r: (
        item_key(r["BUKRS"], r["GJAHR"] + r["BELNR"] + r["BUZEI"]),
        r["BUKRS"], r["LIFNR"], date(r["BLDAT"], "%d.%m.%Y"), signed(r))),
    "GL_BALANCES.csv": ("leg_gl", "RBUKRS RACCT BALANCE", lambda r: (
        r["RBUKRS"], r["RACCT"], legacy_amount(r["BALANCE"]))),
    "ACCOUNT_MAP.csv": ("account_map", "OLD NEW KIND", lambda r: (
        r["OLD"], r["NEW"], r["KIND"])),
}
TARGET = {
    "BUT000_BUT0BK.csv": ("tgt_partner", "PARTNER BPEXT NAME_ORG1 COUNTRY TAXNUM IBAN", lambda r: (
        r["PARTNER"], r["BPEXT"], r["NAME_ORG1"], r["COUNTRY"], r["TAXNUM"], r["IBAN"])),
    "ACDOCA_AP.csv": ("tgt_item", "RBUKRS BELNR DOCLN LIFNR ZUONR BLDAT BUDAT HSL", lambda r: (
        r["RBUKRS"] + "-" + r["BELNR"] + "-" + r["DOCLN"], item_key(r["RBUKRS"], r["ZUONR"]),
        r["RBUKRS"], r["LIFNR"], date(r["BLDAT"], "%Y%m%d"), date(r["BUDAT"], "%Y%m%d"), target_amount(r["HSL"]))),
    "ACDOCA_GL.csv": ("tgt_gl", "RBUKRS RACCT HSL", lambda r: (
        r["RBUKRS"], r["RACCT"], target_amount(r["HSL"]))),
}

SCHEMA = """
CREATE TABLE leg_vendor  (lifnr PRIMARY KEY, name, country, vat, iban);
CREATE TABLE leg_item    (key PRIMARY KEY, bukrs, lifnr, dated, amount INTEGER);
CREATE TABLE leg_gl      (bukrs, account, balance INTEGER, PRIMARY KEY (bukrs, account));
CREATE TABLE account_map (old PRIMARY KEY, new, kind CHECK (kind IN ('normal','payables','clearing')));
CREATE TABLE tgt_partner (partner PRIMARY KEY, bpext, name, country, vat, iban);
CREATE TABLE tgt_item    (id PRIMARY KEY, key, bukrs, partner, dated, posted, amount INTEGER);
CREATE TABLE tgt_gl      (bukrs, account, balance INTEGER, PRIMARY KEY (bukrs, account));
CREATE TABLE settings    (name PRIMARY KEY, value INTEGER);
CREATE INDEX tgt_item_key ON tgt_item (key);
CREATE INDEX tgt_partner_ext ON tgt_partner (bpext);

-- One legacy item next to the first copy of it in the target.
-- Extra copies are reported by rule I08 and must not be counted twice.
CREATE VIEW item_pair AS
SELECT l.key, l.bukrs, l.lifnr, l.dated AS leg_dated, l.amount AS leg_amount,
       t.partner, t.dated AS tgt_dated, t.amount AS tgt_amount
FROM leg_item l
JOIN tgt_item t ON t.id = (SELECT min(id) FROM tgt_item WHERE key = l.key);
"""


def iban_ok(iban):
    """ISO 7064 mod 97 check: move four characters to the end, letters to numbers."""
    if not re.fullmatch(r"[A-Z]{2}\d{2}[A-Z0-9]{11,30}", iban or ""):
        return 0
    digits = "".join(str(int(c, 36)) for c in iban[4:] + iban[:4])
    return int(int(digits) % 97 == 1)


def money(cents):
    """-123456 -> '-1,234.56'"""
    if cents is None:
        return None
    sign = "-" if cents < 0 else ""
    return f"{sign}{abs(cents) // 100:,}.{abs(cents) % 100:02d}"


def read_settings(path):
    with open(path, "rb") as f:
        s = tomllib.load(f)
    flat = {**s["tolerance"], **s["signoff"]}
    for name, value in flat.items():
        if type(value) is not int or value < 0:
            raise LoadError(f"{path}: {name} must be a whole number, 0 or more, got {value!r}")
    return flat


def _read(con, folder, files):
    for name, (table, columns, record) in files.items():
        path = Path(folder) / name
        if not path.is_file():
            raise LoadError(f"missing file: {path}")
        with open(path, encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f, delimiter=";", restval=None)
            missing = set(columns.split()) - set(reader.fieldnames or [])
            if missing:
                raise LoadError(f"{path}: missing columns {', '.join(sorted(missing))}")
            marks = ",".join("?" * (con.execute(f"SELECT count(*) FROM pragma_table_info('{table}')").fetchone()[0]))
            for row in reader:
                try:
                    if None in row or None in row.values():
                        raise ValueError("wrong number of columns")
                    con.execute(f"INSERT INTO {table} VALUES ({marks})", record(row))
                except (ValueError, sqlite3.IntegrityError) as e:
                    raise LoadError(f"{path}, line {reader.line_num}: {e}") from e


def open_run(legacy, target, settings):
    """Load one migration cycle into an in-memory database, ready for the rules."""
    con = sqlite3.connect(":memory:")
    con.create_function("iban_ok", 1, iban_ok, deterministic=True)
    con.create_function("money", 1, money, deterministic=True)
    con.executescript(SCHEMA)
    con.executemany("INSERT INTO settings VALUES (?, ?)", settings.items())
    _read(con, legacy, LEGACY)
    _read(con, target, TARGET)
    con.commit()
    return con
