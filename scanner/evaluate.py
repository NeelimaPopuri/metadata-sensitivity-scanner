"""Score the findings against the answer key written by generate_data.py.

The unit is a distinct (file, type, value); repeats of one value in one file count once.
"""
import csv

from .normalize import clean


def key(value):
    return "".join(c for c in clean(value).casefold().removeprefix("mailto:") if c.isalnum())


def typed_key(kind, value):
    k = key(value)
    return k.zfill(3) if kind == "cvv" else k          # numeric spreadsheet cells turn 045 into 45


def evaluate(findings, answer_key):
    with open(answer_key, encoding="utf-8", newline="") as f:
        truth = {(r["file"], r["data_type"], typed_key(r["data_type"], r["value"])) for r in csv.DictReader(f)}
    found = {(f.item.file, f.type, typed_key(f.type, f.value)) for f in findings}
    def score(t, p):
        hit = len(t & p)
        return {"planted": len(t), "found": len(p), "correct": hit, "precision": round(hit / len(p), 4) if p else 0, "recall": round(hit / len(t), 4) if t else 0}
    by = lambda i: {k: score({x for x in truth if x[i] == k}, {x for x in found if x[i] == k}) for k in sorted({x[i] for x in truth | found})}
    return {"overall": score(truth, found), "by_type": by(1), "by_file": by(0)}, sorted(truth - found), sorted(found - truth)
