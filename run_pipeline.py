"""Scan a folder: extract metadata, classify sensitive values, write masked reports.

Usage: python run_pipeline.py [--input data/input] [--output output] [--docs docs]
"""
import argparse
from pathlib import Path

from scanner.detectors import detect
from scanner.evaluate import evaluate
from scanner.extractors import READERS, extract
from scanner.report import write_reports

ROOT = Path(__file__).resolve().parent


def scan(folder):
    items, findings, failed = [], [], []
    for path in sorted(p for p in Path(folder).iterdir() if p.is_file()):
        if path.suffix.lower() not in READERS:
            failed.append((path.name, "unsupported format"))
            continue
        try:
            got = extract(path)
        except Exception as e:                       # one broken file must not stop the scan, but must be reported
            failed.append((path.name, f"{type(e).__name__}: {e}"))
            continue
        items += got
        findings += detect(got)
    return items, findings, failed


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--input", default=ROOT / "data" / "input")
    ap.add_argument("--output", default=ROOT / "output")
    ap.add_argument("--docs", default=ROOT / "docs")
    a = ap.parse_args()
    items, findings, failed = scan(a.input)
    if not items:
        raise SystemExit(f"No readable files in {a.input}")
    key = Path(a.input).parent / "answer_key.csv"    # only the generated sample data has one
    scores = evaluate(findings, key)[0] if key.exists() else None
    rows, summary = write_reports(items, findings, scores, a.output, a.docs)
    print(f"{'File':30}{'Values':>8}{'Sensitive':>11}   Categories")
    for s in summary:
        print(f"{s['file']:30}{s['values']:8,}{s['sensitive']:11,}   {', '.join(c for c, n in s['categories'].items() if n)}  [{s['highest']}]")
    print(f"{'Total':30}{len(items):8,}{len(findings):11,}   {len(rows)} consolidated rows")
    if scores:
        o = scores["overall"]
        print(f"Precision {o['precision']:.1%}  Recall {o['recall']:.1%} on {o['planted']:,} distinct planted values")
    for name, why in failed:
        print(f"NOT SCANNED  {name}: {why}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
