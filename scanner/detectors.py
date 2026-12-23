"""Decide what each value is, from three signals:

1. the field name (header hint), checked against the shape of the value
2. the value itself (pattern + validator, e.g. the Luhn checksum for cards)
3. the rest of the column, for fields with an uninformative name
"""
import re
from collections import defaultdict
from dataclasses import dataclass
from functools import lru_cache

from .normalize import snake

# type: (label, category, sensitivity)
TYPES = {
    "patient_id": ("Patient ID / MRN", "PHI", "High"),
    "diagnosis": ("Diagnosis", "PHI", "High"),
    "icd_code": ("ICD-10 code", "PHI", "High"),
    "medication": ("Medication", "PHI", "High"),
    "insurance_id": ("Health insurance ID", "PHI", "High"),
    "clinical_value": ("Clinical value", "PHI", "High"),
    "person_name": ("Person name", "PII", "Medium"),
    "email": ("Email address", "PII", "Medium"),
    "phone": ("Phone number", "PII", "Medium"),
    "address": ("Postal address", "PII", "Medium"),
    "dob": ("Date of birth", "PII", "High"),
    "ssn": ("Social Security Number", "PII", "Critical"),
    "ip_address": ("IP address", "PII", "Low"),
    "gps_location": ("GPS location", "PII", "Medium"),
    "card_number": ("Card number", "PCI", "Critical"),
    "cvv": ("CVV", "PCI", "Critical"),
    "card_expiry": ("Card expiry", "PCI", "High"),
    "cardholder_name": ("Cardholder name", "PCI", "High"),
    "passport_number": ("Passport number", "Identity", "High"),
    "driver_license": ("Driver's license", "Identity", "High"),
    "employee_id": ("Employee ID", "Identity", "Medium"),
    "username": ("Username", "Identity", "Low"),
}
LEVELS = ["Low", "Medium", "High", "Critical"]
CATEGORIES = ["PHI", "PII", "PCI", "Identity"]


@dataclass(slots=True)
class Finding:
    item: object
    type: str
    value: str
    how: str          # which signal fired
    confidence: str   # High / Medium / Low


# ---------------------------------------------------------------- signal 1: field names (first match wins)
HINTS = [(t, re.compile(p)) for t, p in [
    (None, r"file_|product|hospital|company|system|sheet|event|insurer|plan_name|status|title|(saved|masked)_card|card_type|brand|amt|amount|date_(sent|time)"),
    ("notes", r"note|remark|comment|memo|message|description|loose_text|subject|keywords"),
    ("cardholder_name", r"card_?holder|name_on_card|cc_name"),
    ("cvv", r"cvv|cvc|cv2|security_code|csc"),
    (None, r"(passport|licen[cs]e|contract|policy).*exp"),
    ("card_expiry", r"exp(iry|iration)|(^|_)exp($|_)|valid_(thru|until)"),
    ("email", r"e_?mail|(^|_)mail($|_)|reply_to|^(from|to|cc|bcc)$"),
    ("ip_address", r"(^|_)ip($|_)"),
    ("gps_location", r"gps|geo_?loc|lat_?l(on|ng)"),
    ("ssn", r"ssn|social_sec|(^|_)ss_no"),
    ("card_number", r"(^|_)(pan|cc)($|_)|card(_?(no|num|number))?$"),
    ("address", r"addr|street|residence"),
    ("patient_id", r"mrn|(patient|pt)_?(id|no|num|ref)|med(ical)?_rec|chart_no"),
    ("icd_code", r"(^|_)icd"),
    ("diagnosis", r"diag|(^|_)dx($|_)|condition|disease"),
    ("medication", r"medic(ation|ine)|(^|_)(meds?|rx|drug)($|_)|prescri"),
    ("insurance_id", r"insur\w*(id|no|num)|(member|policy)_?(id|no|num)|health_plan"),
    ("clinical_value", r"blood|(^|_)lab($|_)|vitals|hba1c"),
    ("passport_number", r"passport"),
    ("driver_license", r"driv\w*_lic|(^|_)dl($|_)|licen[cs]e_(no|num)"),
    ("employee_id", r"(emp\w*|staff|badge)_?(id|no|num|code)"),
    ("username", r"user_?name|login|user_id"),
    ("dob", r"(^|_)dob($|_)|d_o_b|birth"),
    ("phone", r"phone|mobile|(^|_)(cell|tel|fax|contact)($|_)|call_?back"),
    ("person_name", r"name|(^|_)(patient|pt|customer|employee|author|creator|artist|owner|holder|travell?er|subscriber|modified_by|raised_by|physician|doctor)$"),
]]


@lru_cache(maxsize=None)
def header_hint(field):
    """Return the expected type for a snake_case field name, 'notes', or None."""
    for t, rx in HINTS:
        if rx.search(field):
            return t
    return None


# ---------------------------------------------------------------- signal 2: values
def digits(s):
    return re.sub(r"\D", "", s)


def fix_ocr(s):
    return s.translate(str.maketrans("OoIl", "0011"))


def luhn(number):
    total = 0
    for i, c in enumerate(reversed(number)):
        n = int(c) * (2 if i % 2 else 1)
        total += n - 9 if n > 9 else n
    return total % 10 == 0


def valid_card(s):
    n = digits(fix_ocr(s))
    return 13 <= len(n) <= 19 and bool(re.match(r"4|5[1-5]|2[2-7]|3[47]|6(011|5)", n)) and luhn(n)


NAME = re.compile(r"(?:(?:Dr|Mr|Mrs|Ms)\.? )?[^\W\d_][^\W\d_.'’-]*(?:['’-][^\W\d_]+)*,?(?: [^\W\d_][^\W\d_'’-]*(?:['’-][^\W\d_]+)*\.?){1,3}", re.I)
DATE = r"(?:\d{4}-\d{1,2}-\d{1,2}|\d{1,2}[/.\-]\d{1,2}[/.\-]\d{2,4}|\d{1,2} [A-Z][a-z]{2,8} \d{4}|[A-Z][a-z]{2,8} \d{1,2}, \d{4})"
EXPIRY = r"(?:\d{1,2}[/-](?:20)?\d{2}|20\d{2}-\d{2})"
full = lambda p: lambda s: re.fullmatch(p, s) is not None

# Does a value fit the type its header promises? Loose, because the header is already evidence.
FITS = {
    "patient_id": full(r"(?i)(MRN|PT?)?[-:# ]?\d{5,10}"),
    "icd_code": full(r"[A-TV-Z]\d[\dA-Z](\.\w{1,4})?"),
    "diagnosis": lambda s: re.match(r"[A-Za-z]", s) and "@" not in s and not re.search(r"\d{4}", s),
    "medication": lambda s: re.match(r"[A-Za-z]", s) and "@" not in s and not re.search(r"\d{5}", s),
    "insurance_id": full(r"(?i)[A-Z]{0,4}-?\d[\d-]{6,14}"),
    "clinical_value": full(r"(?i)(hba1c.*|bp .*|(a|b|ab|o)[+-]|\d+/\d+)"),
    "person_name": lambda s: NAME.fullmatch(s) is not None,
    "cardholder_name": lambda s: NAME.fullmatch(s) is not None,
    "phone": lambda s: re.fullmatch(r"[\d()+.\- x]+", s) is not None and 10 <= len(digits(s.split("x")[0])) <= 12,
    "address": lambda s: re.match(r"\d+ .*[A-Za-z]{3}", s) is not None and len(s) > 10,
    "dob": full(DATE),
    "ssn": lambda s: re.fullmatch(r"[\d\- ]+", s) is not None and len(digits(s)) == 9,
    "card_number": lambda s: re.fullmatch(r"[\dOoIl\- ]+", s) is not None and 13 <= len(digits(fix_ocr(s))) <= 19,
    "cvv": full(r"\d{2,4}"),                     # 2 digits: a spreadsheet dropped the leading zero
    "card_expiry": full(EXPIRY),
    "passport_number": full(r"[A-Z]\d{7,8}|\d{9}"),
    "driver_license": full(r"[A-Z]\d{3}-?\d{4}(-?\d{4})?"),
    "employee_id": full(r"(?i)E(MP)?[-_]?\d{4,6}"),
    "username": full(r"[a-z][\w.-]{2,20}"),
    "gps_location": full(r"-?\d+\.\d+, -?\d+\.\d+"),
    "email": lambda s: False,                    # always found by the pattern below
    "ip_address": lambda s: False,
}

# Distinctive enough to trust anywhere, whatever the column is called.
STRONG = [
    ("email", re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"), None),
    ("ip_address", re.compile(r"(?<![\d.])(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)(?![\d.])"), None),
    ("card_number", re.compile(r"(?<![\w-])\d(?:[ -]?[\dOo]){12,18}(?![\w-])"), valid_card),
    ("ssn", re.compile(r"(?<![\w-])\d{3}([- ])\d{2}\1\d{4}(?![\w-])"), None),
    ("phone", re.compile(r"(?<![\w-])(?:\+?1[ .-]?)?(?:\(\d{3}\) ?|\d{3}[ .-])\d{3}[ .-]\d{4}(?: ?x\d{1,5})?(?![\w-])"), None),
    ("patient_id", re.compile(r"(?<!\w)MRN[-:# ]?\d{5,10}(?!\w)", re.I), None),
    ("employee_id", re.compile(r"(?<!\w)EMP[-_]?\d{4,6}(?!\w)", re.I), None),
    ("address", re.compile(r"(?<!\w)\d{1,5} [A-Z][a-z]+ (?:St|Street|Ave|Avenue|Rd|Road|Blvd|Lane|Dr)\b\.?(?:, [A-Z][a-z]+(?:, [A-Z]{2} \d{5})?)?"), None),
]
# Ambiguous alone; need a cue word just before them. Group 1 is the value.
_W = r"[^\W\d_][\w'’-]+"
CUED = [
    ("cvv", re.compile(r"(?i:cvv|cvc|security code)\D{0,4}(\d{3,4})\b")),
    ("card_expiry", re.compile(rf"(?i:exp(?:iry|ires)?)\D{{0,4}}({EXPIRY})\b")),
    ("ssn", re.compile(r"(?i:ssn|social security)[^\d]{0,24}(\d{9})\b")),
    ("phone", re.compile(r"(?i:phone|call|called from|tel|mobile)[:\s]+(?:from )?(\+?1?\d{10})\b")),
    ("dob", re.compile(rf"(?i:dob|born|birth date)[:\s]+({DATE})")),
    ("passport_number", re.compile(r"(?i:passport)(?: no\.?| number| #)?[:\s]+([A-Z]?\d{7,9})\b")),
    ("driver_license", re.compile(r"(?i:\bDL#?|driver'?s? licen[cs]e)(?: no\.?)?[:\s]+([A-Z]\d{3}-?\d{4}(?:-?\d{4})?)\b")),
    ("diagnosis", re.compile(r"(?i:diagnosed with|diagnosis|dx)[:\s]+([A-Za-z][\w ]*?(?:, unspecified)?)(?=[,.;]|$)")),
    ("patient_id", re.compile(r"(?i:see|patient id|chart)[:\s]+(P\d{6}|\d{8})\b")),
    ("cardholder_name", re.compile(rf"(?i:cardholder|name on card)[:\s]+({_W} {_W})")),
    ("person_name", re.compile(rf"(?i:patient|customer|caller|contact|ask|spoke (?:to|with)|attn)[:\s]+((?-i:[^\W\d_a-z])[\w'’-]+ (?-i:[^\W\d_a-z])[\w'’-]+)")),
]
MASKED = re.compile(r"(?:[X*x•]{2,}[ -]?){2,}\d{0,4}")


def scan_text(s, cued=True):
    """Find every sensitive value inside a longer string. Returns (type, value, confidence)."""
    found, taken = [], []
    def add(t, m, g, conf):
        a, b = m.span(g)
        if all(b <= x or a >= y for x, y in taken):
            taken.append((a, b)); found.append((t, m.group(g), conf))
    for t, rx, ok in STRONG:
        for m in rx.finditer(s):
            if ok is None or ok(m.group()):
                add(t, m, 0, "High")
    if cued:
        for t, rx in CUED:
            for m in rx.finditer(s):
                add(t, m, 1, "Medium")
    return found


def detect(items):
    """Classify every item. Returns a list of Findings."""
    unnamed = defaultdict(list)
    findings = []
    for it in items:
        s, field = it.value, snake(it.field)
        if MASKED.fullmatch(s):                                    # already masked at source
            continue
        hint = header_hint(field)
        if hint and hint != "notes" and FITS[hint](s):
            checked = hint != "card_number" or valid_card(s)
            findings.append(Finding(it, hint, s, "field name + value", "High" if checked else "Medium"))
            continue
        hits = scan_text(s, cued=hint is None or hint == "notes")
        findings += [Finding(it, t, v, "value pattern" if hint in (None, "notes") else "value pattern (wrong column)" if t != hint else "field name + value", c) for t, v, c in hits]
        rest = s
        for _, v, _ in hits:
            rest = rest.replace(v, "")
        rest = rest.strip(" <>\"'")
        if hits:                                                   # "Jane Doe <jane@example.com>"
            if hint in ("person_name", "email") and "mailto" not in rest and NAME.fullmatch(rest):
                findings.append(Finding(it, "person_name", rest, "value pattern", "Medium"))
        elif hint not in (None, "notes"):
            t = misplaced(s)                                       # the header is wrong for this value
            if t:
                findings.append(Finding(it, t, s, "value pattern (wrong column)", "Low"))
        elif hint is None:
            unnamed[it.file, it.container, it.field].append(it)

    # ---- signal 3: a column with an uninformative name whose values nearly all look alike
    for column in unnamed.values():
        distinct = {i.value for i in column}
        if len(column) < 10 or len(distinct) < len(column) * .4:   # few repeated values = a status or department
            continue
        for t in ("person_name", "phone", "ssn", "card_number"):
            # 16 digits is not enough for a card: order numbers look the same until the checksum is tested
            hits = [i for i in column if (valid_card if t == "card_number" else FITS[t])(i.value)]
            if len(hits) >= len(column) * .7:
                findings += [Finding(i, t, i.value, "column profile", "Low") for i in hits]
                break
    return findings


def misplaced(s):
    """Best guess for a value sitting under the wrong header."""
    if re.fullmatch(DATE, s):
        return None                                                # cannot tell a birth date from any other date
    if s.lower() in {"human resources", "open", "closed"}:
        return None
    for t in ("card_number", "phone"):
        if FITS[t](s) and (t != "card_number" or valid_card(s)):
            return t
    return "person_name" if NAME.fullmatch(s) and s.count(" ") <= 2 and s.istitle() else None
