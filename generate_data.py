"""Create 10 deliberately messy SYNTHETIC files in 10 formats, plus an answer key.

Nothing here is real: names are random pairings, emails use example.* domains,
phones use the reserved 555-01xx block, SSNs use never-issued 9xx-(01-49) ranges
and card numbers are built on public test-card prefixes.

Usage: python generate_data.py [--seed 42]
"""
import argparse, csv, html, io, json, random
from email.message import EmailMessage
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "data" / "input"

FIRST = """Aarav Priya Rohan Ananya Vikram Meera Liam Olivia Noah Emma Ethan Sophia Mason Ava Lucas Mia José María
Renée Björn Zoë Chloé Wei Mei Hiro Yuki Omar Layla Fatima Hassan Kwame Amara Tunde Ngozi Ivan Olga Piotr Agnieszka
Carlos Lucía Diego Elena Grace Henry Isla Jack Kiran Leela Nikhil Pooja Samuel Tara Victor Wendy""".split()
LAST = """Sharma Patel Reddy Iyer Khan Smith Johnson O'Brien García Müller Núñez Nguyen Chen Tanaka Okafor Mensah
Petrov Kowalski Silva Rossi Dubois Larsen Andersson Cohen Murphy Walker Bennett Carter Hughes Morgan Fischer Novak
Haddad Rahman Banerjee Desai Kulkarni Menon Smith-Jones Van-Dyke""".split()
STREET = "Maple Oak Cedar Willow Harbor Sunset Lakeview Church Mill Station Orchard Prospect".split()
SUFFIX = ["St", "Street", "Ave", "Avenue", "Rd", "Blvd", "Lane", "Dr."]
CITY = ["Springfield, IL 62704", "Riverton, NJ 08077", "Fairview, TX 75069", "Georgetown, KY 40324", "Salem, OR 97301"]
DX = [("E11.9", "Type 2 diabetes mellitus"), ("I10", "Essential hypertension"), ("J45.909", "Asthma, unspecified"),
      ("F41.1", "Generalized anxiety disorder"), ("M54.5", "Low back pain"), ("N18.3", "Chronic kidney disease stage 3"),
      ("K21.9", "GERD"), ("C50.911", "Malignant neoplasm of right breast"), ("G43.909", "Migraine"), ("B20", "HIV disease")]
MEDS = ["Metformin 500mg", "Lisinopril 10 mg", "Albuterol inhaler", "Sertraline 50mg", "Atorvastatin 20mg", "Omeprazole 20 mg"]
NULLS = ["", "N/A", "null", "-", "n.a.", "NULL", "???", "#REF!", "TBD", "none"]
CARD_PREFIX = [("41111111", 16), ("42424242", 16), ("55555555", 16), ("51051051", 16), ("37828224", 15), ("60111111", 16)]


class Factory:
    def __init__(self, seed):
        self.r = random.Random(seed)
        self.truth = []
        self.file = None

    # ---------- clean values ----------
    def person(self):
        r = self.r
        f, l = r.choice(FIRST), r.choice(LAST)
        code, dx = r.choice(DX)
        return dict(first=f, last=l, icd=code, dx=dx, y=r.randint(1938, 2006), m=r.randint(1, 12), d=r.randint(1, 28))

    def digits(self, n):
        return "".join(self.r.choice("0123456789") for _ in range(n))

    def card(self):
        prefix, n = self.r.choice(CARD_PREFIX)
        body = prefix + self.digits(n - len(prefix) - 1)
        total = sum(sum(divmod(int(c) * 2, 10)) if i % 2 == 0 else int(c) for i, c in enumerate(reversed(body)))
        return body + str(-total % 10)

    def make(self, kind, p):
        """Return one value in a randomly chosen real-world spelling."""
        r, f, l = self.r, p["first"], p["last"]
        if kind in ("person_name", "cardholder_name"):
            return r.choice([f"{f} {l}"] * 5 + [f"{l}, {f}", f"{f} {l}".upper(), f"{f} {l}".lower(), f"{f} {r.choice('ABCDKMRS')}. {l}", f"Dr. {f} {l}"])
        if kind == "email":
            a = "".join(c for c in f"{f}.{l}".lower() if c.isascii() and (c.isalnum() or c == "."))
            e = f"{a}{r.randint(1, 999)}@{r.choice(['example.com', 'example.org', 'mail.example.net'])}"
            return r.choice([e, e, e, e.upper(), f"mailto:{e}"])
        if kind == "phone":
            a, x = str(r.randint(201, 989)), f"01{r.randint(0, 99):02d}"
            return r.choice([f"({a}) 555-{x}", f"{a}-555-{x}", f"{a}.555.{x}", f"+1 {a} 555 {x}", f"{a}555{x}", f"+1-{a}-555-{x} x{r.randint(10, 99)}"])
        if kind == "address":
            return f"{r.randint(1, 9999)} {r.choice(STREET)} {r.choice(SUFFIX)}, {r.choice(CITY)}"
        if kind == "ssn":
            a, b, c = str(r.randint(900, 999)), f"{r.randint(1, 49):02d}", self.digits(4)
            return r.choice([f"{a}-{b}-{c}"] * 3 + [f"{a} {b} {c}", f"{a}{b}{c}"])
        if kind == "dob":
            y, m, d = p["y"], p["m"], p["d"]
            mon = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()[m - 1]
            return r.choice([f"{y}-{m:02d}-{d:02d}", f"{m:02d}/{d:02d}/{y}", f"{d:02d}.{m:02d}.{y}", f"{d} {mon} {y}", f"{mon} {d}, {y}"])
        if kind == "ip_address":
            return f"203.0.113.{r.randint(1, 254)}"
        if kind == "patient_id":
            return r.choice([f"MRN-{self.digits(7)}", f"MRN{self.digits(7)}", f"P{self.digits(6)}", self.digits(8)])
        if kind == "diagnosis": return p["dx"]
        if kind == "icd_code": return p["icd"]
        if kind == "medication": return r.choice(MEDS)
        if kind == "insurance_id": return r.choice([f"HLX-{self.digits(9)}", f"{self.digits(3)}-{self.digits(6)}-01", f"HLX{self.digits(9)}"])
        if kind == "clinical_value": return r.choice([f"HbA1c {r.uniform(4.8, 11):.1f}%", f"BP {r.randint(95, 180)}/{r.randint(60, 110)}", f"{r.choice(['A', 'B', 'O', 'AB'])}{r.choice('+-')}"])
        if kind == "card_number":
            c = self.card()
            g = [c[i:i + 4] for i in range(0, len(c), 4)]
            bad = c[:9] + c[9:].replace("0", "O", 1)          # OCR confusion: O for 0
            return r.choice([c, c, " ".join(g), "-".join(g), bad])
        if kind == "cvv": return self.digits(3)
        if kind == "card_expiry":
            m, y = r.randint(1, 12), r.randint(27, 32)
            return r.choice([f"{m:02d}/{y}", f"{m}/20{y}", f"{m:02d}-{y}", f"20{y}-{m:02d}"])
        if kind == "passport_number": return r.choice([f"{r.choice('ACEX')}{self.digits(8)}", self.digits(9)])
        if kind == "driver_license": return r.choice([f"{r.choice('DSWK')}{self.digits(7)}", f"{r.choice('DSWK')}{self.digits(3)}-{self.digits(4)}-{self.digits(4)}"])
        if kind == "employee_id": return r.choice([f"EMP-{self.digits(5)}", f"EMP{self.digits(5)}", f"E{self.digits(5)}"])
        if kind == "username": return f"{f[0].lower()}{l.lower().split(chr(39))[0][:7]}{r.randint(1, 99)}".encode("ascii", "ignore").decode()
        # ---------- not sensitive, including look-alikes ----------
        if kind == "order_id": return self.digits(16)
        if kind == "tracking": return f"1Z{self.digits(9)}"
        if kind == "amount": return r.choice([f"${r.uniform(5, 4000):,.2f}", f"{r.uniform(5, 4000):.2f} USD", f"{r.randint(5, 4000)}"])
        if kind == "status": return r.choice(["Open", "CLOSED", "pending ", "In-Progress", "closed", "Escalated"])
        if kind == "date": return f"2026-{r.randint(1, 11):02d}-{r.randint(1, 28):02d}"
        if kind == "dept": return r.choice(["Cardiology", "Finance", "I.T.", "Radiology", "Human Resources", "ops"])
        if kind == "sku": return f"{r.choice('ABCK')}{self.digits(2)}-{self.digits(3)}"
        if kind == "masked_card": return f"XXXX-XXXX-XXXX-{self.digits(4)}"
        raise KeyError(kind)

    # ---------- mess ----------
    def log(self, kind, value):
        from_sensitive = kind not in ("order_id", "tracking", "amount", "status", "date", "dept", "sku", "masked_card")
        if from_sensitive:
            self.truth.append((self.file, kind, value))
        return value

    def dirty(self, kind, value):
        """Damage the characters but not the information."""
        r, x = self.r, self.r.random()
        if x < .06: return f"  {value} "
        if x < .08: return value.replace(" ", "\u00a0")                      # non-breaking spaces
        if x < .10: return value[:2] + "\u200b" + value[2:]                  # zero-width space
        if x < .12 and any(c.isdigit() for c in value) and kind not in ("email", "address"):
            return "".join(chr(ord(c) + 0xFEE0) if c.isdigit() else c for c in value)  # full-width digits
        if x < .15 and not value.isascii():
            try: return value.encode("utf-8").decode("cp1252")               # mojibake
            except UnicodeDecodeError: return value
        return value

    def cell(self, kind, p):
        if kind == "notes": return self.note(p)
        if self.r.random() < .06: return self.r.choice(NULLS)
        value = self.log(kind, self.make(kind, p))
        if kind == "person_name" and self.r.random() < .02:
            return f"{value} <{self.log('email', self.make('email', p))}>"
        return self.dirty(kind, value)

    def note(self, p):
        """Free text with sensitive values buried in it."""
        v = lambda k: self.log(k, self.make(k, p))
        plain = lambda k="person_name": self.log(k, f"{p['first']} {p['last']}")
        t = self.r.randrange(13)
        if t == 0: return f"Customer {plain()} called from {v('phone')}, wants refund asap!!"
        if t == 1: return f"pls charge card {v('card_number')} exp {v('card_expiry')} cvv {v('cvv')} - verbal ok"
        if t == 2: return f"SSN given over phone: {v('ssn')} (delete later)"
        if t == 3: return f"send docs to {v('email')} not the old address"
        if t == 4: return f"Patient {plain()} diagnosed with {self.log('diagnosis', p['dx'])}, follow up in 2 wks"
        if t == 5: return f"passport no. {v('passport_number')} scanned, copy on shared drive"
        if t == 6: return f"as per {plain()}'s mail, shipment {self.make('tracking', p)} is delayed"   # name with no cue word
        if t == 7: return f"DOB {v('dob')} confirmed; DL# {v('driver_license')}"
        if t in (8, 9): return f"order {self.make('order_id', p)} re-shipped, sku {self.make('sku', p)}"  # look-alikes only
        if t == 10: return "left voicemail; no answer / will retry tmrw"
        if t == 11: return f"dup of ticket {self.digits(6)}, see {v('patient_id') if self.r.random() < .5 else 'above'}"
        return ""

    def rows(self, schema, n, swap=.015, dup=.03):
        """schema = [(header, kind)]. Returns a list of rows, some swapped or duplicated."""
        out = []
        for _ in range(n):
            p = self.person()
            row = [self.cell(k, p) for _, k in schema]
            if self.r.random() < swap:
                i, j = self.r.sample(range(len(row)), 2)
                row[i], row[j] = row[j], row[i]
            out.append(row)
            if self.r.random() < dup:
                out.append(list(row))
        return out

    def meta(self, system, n):
        """The document-level metadata table every file carries."""
        p = self.person()
        return [("Data Owner", self.log("person_name", f"{p['first']} {p['last']}")),
                ("Owner Email", self.log("email", self.make("email", p))),
                ("Owner Phone", self.log("phone", self.make("phone", p))),
                ("Source System", system), ("Export Date", self.make("date", p)),
                ("Record Count", str(n)), ("Retention", self.r.choice(["7 yrs", "36 months", "unknown"]))]


# ---------------------------------------------------------------- one writer per format
def clean_xml(s):
    return "".join(c for c in s if c >= " " or c in "\n\t")


def make_pdf(g, path, n=220):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A3, landscape
    from reportlab.platypus import SimpleDocTemplate, Spacer, Table, TableStyle, Paragraph
    from reportlab.lib.styles import getSampleStyleSheet
    schema = [("Pt ID", "patient_id"), ("PATIENT NAME", "person_name"), ("D.O.B", "dob"), ("Dx", "diagnosis"), ("ICD-10", "icd_code"),
              ("Insurance Member No", "insurance_id"), ("Rx", "medication"), ("Tel.", "phone"), ("Ward", "dept"), ("Admit Dt", "date"), ("Remarks", "notes")]
    rows = g.rows(schema, n)
    meta = g.meta("AdmitTrack v2 (legacy)", len(rows))
    # The built-in PDF font only holds Latin-1, so odd characters are simplified as a real export would do.
    lat = lambda s: s.replace("\u200b", "").encode("latin-1", "ignore").decode("latin-1") if not any(0xFF10 <= ord(c) <= 0xFF19 for c in s) else "".join(chr(ord(c) - 0xFEE0) if 0xFF10 <= ord(c) <= 0xFF19 else c for c in s).encode("latin-1", "ignore").decode("latin-1")
    grid = TableStyle([("GRID", (0, 0), (-1, -1), .4, colors.grey), ("FONTSIZE", (0, 0), (-1, -1), 6.5), ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey)])
    author = g.log("person_name", "Meera Kulkarni")
    doc = SimpleDocTemplate(str(path), pagesize=landscape(A3), leftMargin=20, rightMargin=20, topMargin=24, bottomMargin=24,
                            title="Admissions register", author=author, subject="Synthetic sample data", keywords="admissions; ward; DO NOT SHARE", invariant=1)
    story = [Paragraph("Admissions register (synthetic sample)", getSampleStyleSheet()["Title"]), Table([list(map(lat, m)) for m in meta], style=grid), Spacer(1, 12)]
    head = [h for h, _ in schema]
    body = [head] + [[lat(c) for c in r] for r in rows]
    for i in range(60, len(body), 75):
        body.insert(i, head)                                   # header repeated in the middle of the data
    story.append(Table(body, style=grid, repeatRows=1))
    doc.build(story)


def make_docx(g, path, n=150):
    from docx import Document
    schema = [("Emp. Code", "employee_id"), ("Name of Employee", "person_name"), ("Social Security #", "ssn"), ("Driving Licence", "driver_license"),
              ("Passport", "passport_number"), ("Res. Address", "address"), ("E-mail", "email"), ("Dept", "dept"), ("HR comments", "notes")]
    d = Document()
    rows = g.rows(schema, n)
    c = d.core_properties
    c.author, c.last_modified_by = g.log("person_name", "Kiran Desai"), g.log("person_name", "Wendy Hughes")
    c.title, c.keywords = "Onboarding tracker", "HR; onboarding; synthetic"
    c.comments = f"Queries to {g.log('email', 'kiran.desai7@example.com')}"
    d.sections[0].header.paragraphs[0].text = f"HR helpdesk contact: {g.log('phone', '415-555-0142')}"
    d.add_heading("Onboarding tracker (synthetic sample)", 1)
    t = d.add_table(0, 2, style="Table Grid")
    for k, v in g.meta("PeopleDesk", len(rows)):
        x = t.add_row().cells; x[0].text, x[1].text = k, v
    for part, chunk in (("Batch A", rows[:90]), ("Batch B (columns reordered by another team)", rows[90:])):
        d.add_paragraph(part)
        order = list(range(len(schema)))
        if part != "Batch A": order = order[::-1]
        t = d.add_table(1, len(schema), style="Table Grid")
        for x, i in zip(t.rows[0].cells, order): x.text = schema[i][0]
        for r in chunk:
            cells = t.add_row().cells
            for x, i in zip(cells, order): x.text = clean_xml(r[i])
    d.save(path)


def make_xlsx(g, path, n=1100):
    from openpyxl import Workbook
    from openpyxl.comments import Comment
    wb = Workbook()
    wb.properties.creator = g.log("person_name", "Omar Haddad")
    wb.properties.title = "Billing ledger"
    ws = wb.active; ws.title = "README_meta"
    for k, v in g.meta("LedgerPro export", n): ws.append([k, v])
    ws = wb.create_sheet("Payments FY26")
    ws.append(["Billing ledger - synthetic - do not edit!!"]); ws.merge_cells("A1:E1"); ws.append([])
    pay = [("Txn Ref", "order_id"), ("Name on Card", "cardholder_name"), ("CC Num", "card_number"), ("Security Code", "cvv"), ("Valid Thru", "card_expiry"),
           ("Amt", "amount"), ("Billing Addr", "address"), ("cust e-mail", "email"), ("Status", "status"), ("Comments", "notes")]
    ws.append([h for h, _ in pay])
    for i, r in enumerate(g.rows(pay, int(n * .6))):
        if r[3].isdigit() and r[3].isascii() and i % 3 == 0: r[3] = int(r[3])   # numeric cell: leading zeros are lost
        ws.append(r)
        if i and i % 150 == 0: ws.append(["SUBTOTAL", None, None, None, None, f"=SUM(F4:F{ws.max_row})"])
    ws["B3"].comment = Comment(f"Ask {g.log('person_name', 'Priya Menon')} about blanks", "reviewer")
    ws = wb.create_sheet("Ins claims")
    ins = [("policy no", "insurance_id"), ("Subscriber Name", "person_name"), ("patient_ref", "patient_id"), ("diag", "diagnosis"), ("claim amt", "amount"), ("field_6", "phone")]
    ws.append([h for h, _ in ins])
    for r in g.rows(ins, int(n * .3)): ws.append(r)
    ws = wb.create_sheet("tmp_old"); ws.sheet_state = "hidden"                     # forgotten hidden sheet
    old = [("misc", "card_number"), ("misc2", "ssn"), ("x", "person_name")]
    ws.append([h for h, _ in old] )
    for r in g.rows(old, int(n * .1)): ws.append(r)
    wb.save(path)


def make_csv(g, path, n=1500):
    a = [("cust_id", "sku"), ("Full Name", "person_name"), ("EMAIL_ADDR", "email"), ("mobile#", "phone"), ("Address Line", "address"), ("last_ip", "ip_address"),
         ("order_no", "order_id"), ("saved_card", "masked_card"), ("status", "status"), ("agent_notes", "notes")]
    b = [("agent_notes", "notes"), ("contact", "phone"), ("customer", "person_name"), ("mail", "email"), ("birth_dt", "dob"), ("tax/ssn", "ssn")]
    buf = io.StringIO()
    ra, rb = g.rows(a, int(n * .7)), g.rows(b, int(n * .3))
    for k, v in g.meta("CRM nightly job", len(ra) + len(rb)): buf.write(f"# {k}: {v}\n")
    buf.write("\n")
    w = csv.writer(buf, lineterminator="\n"); head = [h for h, _ in a]; w.writerow(head)
    for i, r in enumerate(ra):
        if i % 400 == 399: w.writerow(head)
        if i % 90 == 89: buf.write(",".join(r) + "\n")          # quoting forgotten: columns shift
        elif i % 120 == 119: w.writerow(r[:-2])                 # truncated row
        else: w.writerow(r)
    buf.write("\n")                                             # second export pasted below with another delimiter
    w = csv.writer(buf, delimiter="|", lineterminator="\n"); w.writerow([h for h, _ in b]); w.writerows(rb)
    lines = buf.getvalue().split("\n")
    raw = b"\xef\xbb\xbf" + b"\n".join(l.encode("cp1252") if i % 7 == 0 and l.encode("cp1252", "ignore").decode("cp1252") == l else l.encode("utf-8") for i, l in enumerate(lines))
    path.write_bytes(raw)                                       # BOM + two encodings mixed in one file


def make_json(g, path, n=650):
    recs = []
    v1 = [("patientId", "patient_id"), ("fullName", "person_name"), ("birthDate", "dob"), ("phoneNumber", "phone"), ("primaryDiagnosis", "diagnosis"), ("icdCode", "icd_code"), ("bloodPressureOrLab", "clinical_value"), ("notes", "notes")]
    v2 = [("MRN", "patient_id"), ("pt_name", "person_name"), ("dob", "dob"), ("e_mail", "email"), ("dx", "diagnosis"), ("meds", "medication"), ("member_id", "insurance_id"), ("dept", "dept")]
    for r in g.rows(v1, n // 2):
        d = dict(zip([h for h, _ in v1], r))
        recs.append({"schema": "1.0", "patient": {k: d[k] for k in ("patientId", "fullName", "birthDate", "phoneNumber")},
                     "clinical": {k: d[k] for k in ("primaryDiagnosis", "icdCode", "bloodPressureOrLab")}, "notes": d["notes"]})
    for i, r in enumerate(g.rows(v2, n - n // 2)):
        d = dict(zip([h for h, _ in v2], r))
        recs.append({"schema": "2.1-beta", "payload": json.dumps(d, ensure_ascii=False)} if i % 4 == 0 else {"schema": 2, **d, "meds": [d["meds"]]})
    g.r.shuffle(recs)
    path.write_text(json.dumps({"_metadata": dict(g.meta("EHR bridge", len(recs))), "records": recs, "errors": [None, "", {}]}, ensure_ascii=False, indent=1), encoding="utf-8")


def make_xml(g, path, n=650):
    schema = [("CardHolder", "cardholder_name"), ("PAN", "card_number"), ("Expiry", "card_expiry"), ("CVV2", "cvv"), ("OrderNo", "order_id"), ("Amount", "amount"), ("Payer_Email", "email"), ("ClientIP", "ip_address"), ("Memo", "notes")]
    e = lambda s: html.escape(clean_xml(s), quote=True)
    rows = g.rows(schema, n)
    out = ['<?xml version="1.0" encoding="UTF-8"?>', '<gw:export xmlns:gw="urn:sample:gateway" env="PROD-copy">',
           f"<!-- debug: retry card {g.log('card_number', g.card())} by {g.log('email', 'olga.novak12@example.org')} -->", "<metadata>"]
    out += [f'<entry key="{k}">{e(v)}</entry>' for k, v in g.meta("PayGate", len(rows))] + ["</metadata>"]
    for i, r in enumerate(rows):
        d = dict(zip([h for h, _ in schema], r)); memo = clean_xml(d.pop("Memo"))
        if i % 3 == 0: out.append("<txn " + " ".join(f'{k}="{e(v)}"' for k, v in d.items()) + f"><Memo><![CDATA[{memo}]]></Memo></txn>")
        else: out.append("<gw:txn>" + "".join(f"<{k}>{e(v)}</{k}>" for k, v in d.items()) + f"<Memo>{e(memo)}</Memo></gw:txn>")
    path.write_text("\n".join(out + ["</gw:export>"]), encoding="utf-8")


def make_html(g, path, n=350):
    schema = [("Ticket", "sku"), ("Raised By", "person_name"), ("Reply-To", "email"), ("Call back", "phone"), ("Login", "username"), ("Opened", "date"), ("State", "status"), ("Message", "notes")]
    e = html.escape
    rows = g.rows(schema, n)
    out = [f"<html><head><meta charset=utf-8><title>Support queue</title><meta name=author content=\"{e(g.log('person_name', 'Grace Bennett'))}\"><meta name=generator content='HelpHub 3'></head><body>",
           f"<!-- TODO remove test acct, SSN {g.log('ssn', '901-22-4417')} -->", f"<input type=hidden name=session_user_email value=\"{g.log('email', 'grace.bennett3@example.com')}\">",
           "<h1>Support queue (synthetic sample)</h1><table id=meta>"]
    out += [f"<tr><th>{k}<td>{e(v)}" for k, v in g.meta("HelpHub", len(rows))] + ["</table><table id=q><tr>" + "".join(f"<th>{h}" for h, _ in schema)]
    for i, r in enumerate(rows):                                # unclosed tags, inline styling, nested markup
        out.append(("<tr>" if i % 2 else "<TR bgcolor=#eee>") + "".join(f"<td><font color=red>{e(c)}</font>" if g.r.random() < .05 else f"<td>{e(c)}" for c in r))
    path.write_text("\n".join(out + ["</table></body>"]), encoding="utf-8")


def make_pptx(g, path, n=72):
    from pptx import Presentation
    from pptx.util import Inches, Pt
    schema = [("Traveller", "person_name"), ("Passport No", "passport_number"), ("Birth Date", "dob"), ("Staff ID", "employee_id"), ("Mobile", "phone"), ("Corp Card", "card_number"), ("Trip Dt", "date")]
    pr = Presentation(); rows = g.rows(schema, n, swap=.03)
    pr.core_properties.author, pr.core_properties.title = g.log("person_name", "Lucas Fischer"), "Travel desk"
    def table(title, data, note=None):
        s = pr.slides.add_slide(pr.slide_layouts[5]); s.shapes.title.text = title
        t = s.shapes.add_table(len(data), len(data[0]), Inches(.2), Inches(1.4), Inches(9.6), Inches(.3 * len(data))).table
        for i, r in enumerate(data):
            for j, c in enumerate(r):
                t.cell(i, j).text = clean_xml(c)
                for para in t.cell(i, j).text_frame.paragraphs:
                    for run in para.runs: run.font.size = Pt(8)
        if note: s.notes_slide.notes_text_frame.text = note
    table("Travel desk metadata (synthetic)", g.meta("TripDesk", len(rows)))
    for i in range(0, len(rows), 12):
        p = g.person()
        table(f"Bookings {i // 12 + 1}", [[h for h, _ in schema]] + rows[i:i + 12], f"Speaker note: call {g.log('phone', g.make('phone', p))} if visa is late" if i % 24 == 0 else None)
    pr.save(path)


def make_eml(g, path, n=200):
    schema = [("Claim#", "sku"), ("Member ID", "insurance_id"), ("Patient", "person_name"), ("DOB", "dob"), ("Condition", "diagnosis"), ("Rx given", "medication"), ("Tel", "phone"), ("Remarks", "notes")]
    m = EmailMessage(); rows = g.rows(schema, n)
    a, b = g.person(), g.person()
    addr = lambda p: f'"{g.log("person_name", p["first"] + " " + p["last"])}" <{g.log("email", g.make("email", p).replace("mailto:", "").lower())}>'
    m["From"], m["To"] = addr(a), addr(b)
    m["Subject"] = f"FW: RE: claims batch - urgent - {g.log('patient_id', 'MRN-5520917')}"
    m["Date"] = "Mon, 14 Sep 2026 09:12:44 -0400"; m["X-Originating-IP"] = g.log("ip_address", "203.0.113.77")
    m["Message-ID"] = "<batch-0914@mail.example.net>"
    m.set_content(f"Hi,\n\nsee table + attachment. Any issue call {g.log('phone', '646-555-0188')}.\n\nThx\n(synthetic sample)")
    head = "<tr>" + "".join(f"<th>{h}</th>" for h, _ in schema) + "</tr>"
    meta = "".join(f"<tr><td>{k}</td><td>{html.escape(v)}</td></tr>" for k, v in g.meta("ClaimsBox", len(rows)))
    trs = "".join("<tr>" + "".join(f"<td>{html.escape(c)}</td>" for c in r) + "</tr>" for r in rows[:60])
    m.add_alternative(f"<table>{meta}</table><table>{head}{trs}</table>", subtype="html")
    buf = io.StringIO(); w = csv.writer(buf, delimiter=";"); w.writerow([h for h, _ in schema]); w.writerows(rows[60:])
    m.add_attachment(buf.getvalue().encode("utf-8"), maintype="text", subtype="csv", filename="claims_rest.csv")
    m.set_boundary("=_outer_sample"); path.write_bytes(m.as_bytes())


def make_jpg(g, path, n=40):
    from PIL import Image, ImageDraw
    schema = [("badge_no", "employee_id"), ("holder", "person_name"), ("DL No", "driver_license"), ("NationalPassport", "passport_number"), ("dept", "dept")]
    rows = g.rows(schema, n)
    im = Image.new("RGB", (900, 560), "#dfe5ea"); d = ImageDraw.Draw(im)
    d.rectangle((40, 40, 860, 520), fill="white", outline="#345"); d.rectangle((40, 40, 860, 120), fill="#234a5c")
    d.text((64, 70), "BADGE BATCH SCAN - SYNTHETIC SAMPLE", fill="white", font_size=28)
    d.ellipse((80, 170, 260, 350), fill="#b9c6cf"); d.pieslice((60, 340, 280, 620), 180, 360, fill="#b9c6cf")
    for i in range(7): d.rectangle((320, 170 + i * 44, 780 - (i * 37) % 160, 190 + i * 44), fill="#e4e9ed")
    ex = Image.Exif()
    ex[0x010F], ex[0x0110], ex[0x0131] = "ScanCo", "FlatBed 9", "BadgeSuite 1.4"
    ex[0x013B] = g.log("person_name", "Samuel Carter")                                    # Artist
    ex[0x010E] = json.dumps({"_metadata": dict(g.meta("BadgeSuite", len(rows)))})          # ImageDescription
    ex.get_ifd(0x8769)[0x9286] = b"UNICODE\0" + json.dumps([dict(zip([h for h, _ in schema], r)) for r in rows], ensure_ascii=False).encode("utf-16-be")
    gps = ex.get_ifd(0x8825); gps[1], gps[2], gps[3], gps[4] = "N", (40.0, 44.0, 54.0), "W", (73.0, 59.0, 9.0)
    g.log("gps_location", "40.7483, -73.9858")
    im.save(path, exif=ex, quality=88)


WRITERS = [("01_admissions_register.pdf", make_pdf), ("02_hr_onboarding.docx", make_docx), ("03_billing_ledger.xlsx", make_xlsx), ("04_crm_export.csv", make_csv),
           ("05_ehr_bridge_dump.json", make_json), ("06_payment_gateway.xml", make_xml), ("07_support_queue.html", make_html), ("08_travel_desk.pptx", make_pptx),
           ("09_claims_mail.eml", make_eml), ("10_badge_scan.jpg", make_jpg)]


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--seed", type=int, default=42)
    g = Factory(ap.parse_args().seed)
    OUT.mkdir(parents=True, exist_ok=True)
    for name, write in WRITERS:
        g.file = name; write(g, OUT / name)
        print(f"{name:32} {(OUT / name).stat().st_size / 1024:8.0f} KB")
    with open(ROOT / "data" / "answer_key.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(["file", "data_type", "value"]); w.writerows(g.truth)
    print(f"{len(g.truth):,} sensitive values planted")


if __name__ == "__main__":
    main()
