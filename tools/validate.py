#!/usr/bin/env python3
"""Checks every CSV in this repository and cross-checks labels against measurements.

Usage:
  python3 tools/validate.py            # human-readable report, exit 1 on errors
  python3 tools/validate.py --json     # one JSON object, same exit code

Errors (fail CI):
  E_UTF8      file is not valid UTF-8
  E_HEADER    empty or duplicate column names
  E_COLS      row has a different number of columns than the header
  E_KEY       fg/fn/dp (or value/code) is not an integer in range
              (a single lowercase letter in value/code marks a generic rule row and is allowed)
  E_DUP       the same key appears twice in one file
  E_SOURCE    a source/confidence column exists but is empty in a row
  E_XLSX      an .xlsx file is tracked (Hoval's workbook must never be committed)
  E_EVIDENCE  evidence/observed_values.csv row is malformed

Notices (never fail CI, they are the to-do list):
  N_UNLABELLED  a value measured on a real unit has no label in translations/
  N_NO_DEF      a translations/ key has no row in community_additions/ (may still be in Hoval's list)
"""
import csv
import io
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIRS = ("community_additions", "translations", "evidence")
VALUE_COLS = ("value", "code")
SOURCE_COLS = ("source", "confidence")
EVIDENCE_COLS = ("fg", "fn", "dp", "value", "samples", "first_seen", "period", "unit_model", "method")

errors, notices = [], []


def err(code, path, line, msg):
    errors.append({"code": code, "file": path, "line": line, "msg": msg})


def note(code, path, line, msg):
    notices.append({"code": code, "file": path, "line": line, "msg": msg})


def as_int(s, lo, hi):
    try:
        v = int(str(s).strip())
    except ValueError:
        return None
    return v if lo <= v <= hi else None


def csv_files():
    for d in DIRS:
        base = os.path.join(ROOT, d)
        for dp, _, fs in os.walk(base):
            for f in sorted(fs):
                if f.lower().endswith(".csv"):
                    yield os.path.relpath(os.path.join(dp, f), ROOT).replace(os.sep, "/")


def read_csv(rel):
    raw = open(os.path.join(ROOT, rel), "rb").read()
    try:
        txt = raw.decode("utf-8-sig")
    except UnicodeDecodeError as e:
        err("E_UTF8", rel, 0, str(e))
        return None, []
    rows = list(csv.reader(io.StringIO(txt)))
    if not rows or not any(h.strip() for h in rows[0]):
        err("E_HEADER", rel, 1, "empty header")
        return None, []
    hdr = [h.strip() for h in rows[0]]
    if len(set(hdr)) != len(hdr):
        err("E_HEADER", rel, 1, "duplicate column names: %s" % hdr)
    body = []
    for n, r in enumerate(rows[1:], start=2):
        if not r or not any(c.strip() for c in r):
            continue
        if len(r) != len(hdr):
            err("E_COLS", rel, n, "%d columns, header has %d" % (len(r), len(hdr)))
            continue
        body.append((n, dict(zip(hdr, r))))
    return hdr, body


def main():
    as_json = "--json" in sys.argv
    defined = set()          # (fg, fn, dp) with a row in community_additions/
    labels = {}              # (fg, fn, dp) -> set of labelled values
    label_keys = {}          # (fg, fn, dp) -> first (file, line) in translations/
    observed = []            # (key, value, samples, file, line)

    for rel in csv_files():
        hdr, body = read_csv(rel)
        if hdr is None:
            continue
        has_key = all(k in hdr for k in ("fg", "fn", "dp"))
        vcol = next((c for c in VALUE_COLS if c in hdr), None)
        scol = [c for c in SOURCE_COLS if c in hdr]
        is_evidence = rel.startswith("evidence/")
        if is_evidence:
            missing = [c for c in EVIDENCE_COLS if c not in hdr]
            if missing:
                err("E_EVIDENCE", rel, 1, "missing columns: %s" % missing)
                continue
        seen = {}
        for n, row in body:
            if not has_key:
                continue
            fg, fn, dp = as_int(row["fg"], 0, 255), as_int(row["fn"], 0, 255), as_int(row["dp"], 0, 65535)
            if None in (fg, fn, dp):
                err("E_KEY", rel, n, "fg/fn/dp not integer in range: %s,%s,%s" % (row["fg"], row["fn"], row["dp"]))
                continue
            key = (fg, fn, dp)
            val = None
            if vcol and re.match(r"^[a-z]$", row[vcol].strip()):
                val = row[vcol].strip()  # generic rule row, e.g. code "n" = "packed fault code n"
            elif vcol:
                val = as_int(row[vcol], -2**31, 2**32)
                if val is None:
                    err("E_KEY", rel, n, "%s not an integer: %r" % (vcol, row[vcol]))
                    continue
            # a file may legitimately repeat fg/fn/dp when another column distinguishes the rows
            # (e.g. reg_high in corrections); only exact key+value+all-columns repeats are duplicates
            dkey = key + ((val,) if vcol else tuple(row.values()))
            if dkey in seen:
                err("E_DUP", rel, n, "same key as line %d: %s" % (seen[dkey], ",".join(map(str, dkey[:4]))))
            seen[dkey] = n
            for c in scol:
                if not row[c].strip():
                    err("E_SOURCE", rel, n, "column '%s' is empty" % c)
            if rel.startswith("community_additions/"):
                defined.add(key)
            elif rel.startswith("translations/"):
                label_keys.setdefault(key, (rel, n))
                if vcol:
                    labels.setdefault(key, set()).add(val)
            elif is_evidence:
                smp = as_int(row["samples"], 1, 10**9)
                if smp is None or not re.match(r"^\d{4}-\d{2}-\d{2}$", row["first_seen"].strip()):
                    err("E_EVIDENCE", rel, n, "samples must be > 0 and first_seen YYYY-MM-DD")
                    continue
                observed.append((key, val, smp, rel, n))
                defined.add(key)

    try:
        tracked = subprocess.run(["git", "-C", ROOT, "ls-files"], capture_output=True, text=True).stdout.split()
    except OSError:
        tracked = []
    for t in tracked:
        if t.lower().endswith(".xlsx"):
            err("E_XLSX", t, 0, "Hoval's workbook is copyrighted and must not be committed")

    for key, val, smp, rel, n in observed:
        if key in labels and val not in labels[key]:
            note("N_UNLABELLED", rel, n, "%d-%d-%d value %d measured %d times, no label in translations/"
                 % (key + (val, smp)))
    for key, (rel, n) in sorted(label_keys.items()):
        if key not in defined:
            note("N_NO_DEF", rel, n, "%d-%d-%d has labels but no row in community_additions/ or evidence/" % key)

    if as_json:
        print(json.dumps({"ok": not errors, "errors": errors, "notices": notices}, indent=1, ensure_ascii=False))
    else:
        for e in errors:
            print("ERROR  %(code)-12s %(file)s:%(line)s  %(msg)s" % e)
        for x in notices:
            print("NOTICE %(code)-12s %(file)s:%(line)s  %(msg)s" % x)
        print("%s: %d error(s), %d notice(s)" % ("OK" if not errors else "FAIL", len(errors), len(notices)))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
