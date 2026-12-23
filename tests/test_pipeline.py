import csv
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from run_pipeline import scan                                  # noqa: E402
from scanner.detectors import CATEGORIES, TYPES, scan_text, valid_card  # noqa: E402
from scanner.evaluate import evaluate                          # noqa: E402
from scanner.masking import mask                               # noqa: E402
from scanner.normalize import clean, snake                     # noqa: E402
from scanner.report import write_reports                       # noqa: E402


@pytest.fixture(scope="session")
def result():
    return scan(ROOT / "data" / "input")


def test_reads_ten_formats(result):
    items, _, failed = result
    assert not failed
    assert len({i.fmt for i in items}) == 10
    for name in {i.file for i in items}:                       # every file yields both kinds of metadata
        assert {i.scope for i in items if i.file == name} == {"file", "table"}


def test_every_category_is_detected(result):
    assert {TYPES[f.type][1] for f in result[1]} == set(CATEGORIES)


def test_accuracy_does_not_regress(result):
    score = evaluate(result[1], ROOT / "data" / "answer_key.csv")[0]["overall"]
    assert score["precision"] > .98 and score["recall"] > .98


def test_no_raw_value_reaches_a_report(result, tmp_path):
    items, findings, _ = result
    write_reports(items, findings, None, tmp_path, tmp_path)
    from openpyxl import load_workbook
    cells = {(tmp_path / f).read_text(encoding="utf-8") for f in ("index.html", "summary.json")}
    for name in ("consolidated_metadata.csv", "all_findings.csv"):
        with open(tmp_path / name, encoding="utf-8-sig", newline="") as f:
            cells |= {c for row in csv.reader(f) for c in row}
    for ws in load_workbook(tmp_path / "sensitivity_report.xlsx", read_only=True):
        cells |= {str(c) for row in ws.iter_rows(values_only=True) for c in row if c is not None}
    text = "\n".join(cells)                                    # distinct cells only, so the search stays fast
    skip = {"cvv", "clinical_value", "icd_code", "card_expiry"}     # too short to search for without chance matches
    with open(ROOT / "data" / "answer_key.csv", encoding="utf-8") as f:
        raw = {r["value"] for r in csv.DictReader(f) if r["data_type"] not in skip}
    leaked = set()
    for size in {len(v) for v in raw}:                         # slide a window of each length over the text
        leaked |= {v for v in raw if len(v) == size} & {text[i:i + size] for i in range(len(text) - size + 1)}
    assert not leaked


def test_card_checksum():
    assert valid_card("4111 1111 1111 1111") and valid_card("4111-1111-1111-1I11".replace("I", "l"))
    assert not valid_card("4111111111111112")


def test_free_text():
    hits = {t: v for t, v, _ in scan_text("Patient Jane Doe, DOB 1980-02-03, card 4111111111111111 cvv 123, jane@example.com")}
    assert hits == {"person_name": "Jane Doe", "dob": "1980-02-03", "card_number": "4111111111111111", "cvv": "123", "email": "jane@example.com"}


def test_cleaning():
    assert clean(" JosÃ©\u200b\u00a0１２ ") == "José 12"
    assert clean("MarÃ\u00ada") == "María"
    assert snake("patientId") == snake("PATIENT ID") == "patient_id"


@pytest.mark.parametrize("kind,raw,safe", [
    ("card_number", "4111-1111-1111-1111", "****-****-****-1111"), ("ssn", "901-22-4417", "***-**-4417"), ("cvv", "123", "***"),
    ("email", "jane.doe@example.com", "j***@example.com"), ("diagnosis", "Migraine", "[REDACTED]"), ("person_name", "Jane Doe", "J*** D***")])
def test_masking(kind, raw, safe):
    assert mask(kind, raw) == safe
