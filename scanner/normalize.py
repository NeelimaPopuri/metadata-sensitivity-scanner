"""Undo character-level mess so the detectors see plain text."""
import re
import unicodedata

NULLS = {"", "n/a", "na", "n.a.", "null", "none", "nan", "-", "--", "tbd", "unknown", "???", "#ref!", "#n/a"}
_INVISIBLE = re.compile("[\u200b-\u200f\u2060\ufeff\u00ad]")


def _repair(m):
    try:
        return m.group().encode("cp1252").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return m.group()


def fix_mojibake(s):
    """'JosÃ©' -> 'José': UTF-8 bytes that were once read as cp1252."""
    return re.sub(r"[ÂÃÄÅ][^\x00-\x7f]", _repair, s)


def clean(value):
    # Repair first: half of a broken "í" is a soft hyphen, which the next step would delete.
    s = _INVISIBLE.sub("", fix_mojibake("" if value is None else str(value)))
    s = unicodedata.normalize("NFKC", s)              # full-width digits, non-breaking spaces
    return re.sub(r"\s+", " ", s).strip()


def is_null(s):
    return s.lower() in NULLS


def snake(header):
    """'patientId', 'PATIENT ID', 'Patient-ID' -> 'patient_id'."""
    s = clean(header).replace("#", " no ")
    s = re.sub(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", "_", s)
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")
