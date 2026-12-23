"""Turn a sensitive value into something safe to show. Nothing unmasked reaches a report."""
import re


def _keep_last(s, n):
    """Hide every letter and digit except the last n; keep separators so the shape stays readable."""
    total, seen, out = sum(c.isalnum() for c in s), 0, []
    for c in s:
        if c.isalnum():
            seen += 1
            c = c if seen > total - n else "*"
        out.append(c)
    return "".join(out)


def mask(kind, value):
    v = value.strip()
    if kind == "card_number" or kind == "ssn":
        return _keep_last(v, 4)
    if kind in ("cvv", "card_expiry", "dob", "gps_location"):
        return re.sub(r"\w", "*", v)
    if kind in ("diagnosis", "medication", "clinical_value", "icd_code"):
        return "[REDACTED]"
    if kind in ("person_name", "cardholder_name"):
        return re.sub(r"[^\W\d_][\w'’.-]*", lambda m: m.group()[0] + "***", v)
    if kind == "email":
        user, _, domain = v.partition("@")
        return f"{user[0]}***@{domain}"
    if kind == "phone":
        return _keep_last(re.sub(r" ?x\d+$", "", v), 2)
    if kind == "address":
        return "*** [address], " + (re.findall(r"\b[A-Z]{2}\b(?= \d{5})", v) or ["**"])[0]
    if kind == "ip_address":
        return ".".join(v.split(".")[:2] + ["***", "***"])
    return _keep_last(v, 2)                                        # IDs: enough to tell two apart
