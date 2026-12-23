"""One extractor per format. All of them yield the same Item, so detection is format-agnostic.

scope = "file"  : metadata about the document (author, EXIF, headers, its metadata table)
scope = "table" : a cell of a data table
"""
import csv
import email
import email.policy
import io
import json
import re
from dataclasses import dataclass
from pathlib import Path

from .detectors import header_hint
from .normalize import clean, is_null, snake


@dataclass(slots=True)
class Item:
    file: str
    fmt: str
    scope: str
    container: str   # sheet, slide, page, XML path...
    row: int
    field: str
    value: str


# ---------------------------------------------------------------- grid -> items
def _looks_like_header(cells):
    filled = [c for c in cells if c]
    if len(filled) < 3 or any("@" in c or len(c) > 40 or re.search(r"\d{4}", c) for c in filled):
        return False
    return sum(header_hint(snake(c)) is not None for c in filled) >= 2


def grid(rows, container, header=None):
    """Turn a raw grid into (scope, container, row, field, value).

    Handles title rows, key/value metadata tables, repeated headers, subtotals and
    rows that are too short or too long. Yields the header it used last.
    """
    for n, raw in enumerate(rows, 1):
        cells = [clean(c) for c in raw]
        filled = [c for c in cells if c]
        if not filled:
            continue
        if header is None and _looks_like_header(cells):
            header = [c or f"column_{i + 1}" for i, c in enumerate(cells)]
        elif header is None and all(re.fullmatch(r"[a-z]\w*", c) for c in filled) and len(filled) >= 3:
            header = cells                                         # bare technical names: misc | misc2 | x
        elif header is not None and [c for c in cells] == [c for c in header if c]:
            continue                                               # header repeated mid-table
        elif header is None and len(cells) == 2 and cells[0]:
            yield "file", container, n, cells[0], cells[1]
        elif header is None or len(filled) == 1 and len(header) > 1:
            yield "table", container, n, "(loose text)", " ".join(filled)
        else:
            for i, c in enumerate(cells):
                if c:
                    yield "table", container, n, header[i] if i < len(header) else "(overflow)", c


# ---------------------------------------------------------------- formats
def read_pdf(data):
    import pdfplumber
    header = None
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        for k, v in (pdf.metadata or {}).items():
            yield "file", "PDF info", 0, k, v
        for p, page in enumerate(pdf.pages, 1):
            for table in page.extract_tables():
                first = [clean(c) for c in table[0]]
                if _looks_like_header(first):
                    header = first
                # a table that continues from the previous page keeps its header
                yield from grid(table, f"Page {p}", header if header and len(first) == len(header) else None)


def _core_props(props, label):
    for k in ("author", "creator", "last_modified_by", "lastModifiedBy", "title", "subject", "keywords", "comments", "description", "category", "created", "modified"):
        v = getattr(props, k, None)
        if v:
            yield "file", label, 0, k, str(v)


def read_docx(data):
    from docx import Document
    d = Document(io.BytesIO(data))
    yield from _core_props(d.core_properties, "Document properties")
    for s in d.sections:
        for part, label in ((s.header, "Page header"), (s.footer, "Page footer")):
            for p in part.paragraphs:
                if p.text.strip():
                    yield "file", label, 0, "(loose text)", p.text
    for n, p in enumerate(d.paragraphs, 1):
        if p.text.strip():
            yield "table", "Body", n, "(loose text)", p.text
    for t, table in enumerate(d.tables, 1):
        cells, width = table._cells, len(table.columns)            # one read; row.cells is quadratic
        yield from grid([[c.text for c in cells[i:i + width]] for i in range(0, len(cells), width)], f"Table {t}")


def read_xlsx(data):
    from openpyxl import load_workbook
    wb = load_workbook(io.BytesIO(data))
    yield from _core_props(wb.properties, "Workbook properties")
    for ws in wb:
        label = f"Sheet {ws.title}" + ("" if ws.sheet_state == "visible" else " (hidden)")
        yield from grid(ws.iter_rows(values_only=True), label)
        for row in ws.iter_rows():
            for c in row:
                if c.comment:
                    yield "file", label, c.row, "(cell comment)", c.comment.text


def read_pptx(data):
    from pptx import Presentation
    pr = Presentation(io.BytesIO(data))
    yield from _core_props(pr.core_properties, "Presentation properties")
    for n, s in enumerate(pr.slides, 1):
        for shape in s.shapes:
            if shape.has_table:
                yield from grid([[c.text for c in r.cells] for r in shape.table.rows], f"Slide {n}")
            elif shape.has_text_frame and shape.text_frame.text.strip():
                yield "table", f"Slide {n}", 0, "(loose text)", shape.text_frame.text
        if s.has_notes_slide and s.notes_slide.notes_text_frame.text.strip():
            yield "file", f"Slide {n}", 0, "(speaker notes)", s.notes_slide.notes_text_frame.text


def _decode(data):
    """Line by line, because one file can mix encodings."""
    out = []
    for line in data.removeprefix(b"\xef\xbb\xbf").split(b"\n"):
        try:
            out.append(line.decode("utf-8"))
        except UnicodeDecodeError:
            out.append(line.decode("cp1252", "replace"))
    return "\n".join(out)


def read_csv(data):
    # Blank lines separate blocks; each block may have its own delimiter and header.
    for b, block in enumerate(re.split(r"\r?\n\s*\r?\n", _decode(data).strip("\n")), 1):
        lines = block.splitlines()
        if all(l.startswith("#") for l in lines):
            for n, l in enumerate(lines, 1):
                k, _, v = l.lstrip("# ").partition(":")
                yield "file", "Preamble", n, k, clean(v)
            continue
        delim = max(",;|\t", key=lines[0].count)
        yield from grid(csv.reader(io.StringIO(block), delimiter=delim), f"Block {b}")


def _walk(node, path, row):
    if isinstance(node, dict):
        for k, v in node.items():
            yield from _walk(v, path + [k], row)
    elif isinstance(node, list):
        top = not any(isinstance(p, int) for p in path)
        for i, v in enumerate(node, 1):
            yield from _walk(v, path + [i], i if top else row)
    elif isinstance(node, str) and node[:1] in "{[" and node[-1:] in "}]" and len(node) > 2:
        try:
            yield from _walk(json.loads(node), path, row)          # JSON stored inside a string
        except ValueError:
            yield path, row, node
    elif node is not None:
        yield path, row, str(node)


def read_json(data):
    for path, row, value in _walk(json.loads(_decode(data)), [], 0):
        names = [p for p in path if isinstance(p, str)]
        scope = "file" if "metadata" in names[0].lower() or not row else "table"
        yield scope, "$." + ".".join(names[:-1]), row, names[-1], clean(value)


def read_xml(data):
    from lxml import etree
    # No external entities or network: input files are untrusted.
    root = etree.fromstring(data, etree.XMLParser(resolve_entities=False, no_network=True, recover=True))
    local = lambda e: etree.QName(e).localname
    row = 0
    for el in root.iter():
        if el.tag is etree.Comment:
            yield "file", "XML comment", el.sourceline, "(comment)", clean(el.text)
            continue
        if not isinstance(el.tag, str):
            continue
        parent = el.getparent()
        if parent is root:
            row += 1
        in_meta = any("metadata" in local(a).lower() for a in [el, *el.iterancestors()])
        scope = "file" if in_meta or el is root else "table"
        where = "/" + "/".join(local(a) for a in reversed([el, *el.iterancestors()]))
        text = clean(el.text)
        if "key" in el.attrib:                                     # <entry key="Owner">value</entry>
            yield scope, where, row, el.get("key"), text
            continue
        for k, v in el.attrib.items():
            yield scope, where, row, k, clean(v)
        if text:
            yield scope, where.rsplit("/", 1)[0], row, local(el), text


def read_html(data, label="HTML"):
    from bs4 import BeautifulSoup, Comment
    soup = BeautifulSoup(data if isinstance(data, str) else _decode(data), "lxml")
    if soup.title:
        yield "file", f"{label} head", 0, "title", soup.title.get_text()
    for m in soup.find_all("meta"):
        if m.get("name"):
            yield "file", f"{label} head", 0, m["name"], m.get("content", "")
    for c in soup.find_all(string=lambda s: isinstance(s, Comment)):
        yield "file", f"{label} comment", 0, "(comment)", clean(c)
    for i in soup.find_all("input"):
        yield "file", f"{label} {i.get('type', 'text')} input", 0, i.get("name", "input"), i.get("value", "")
    for t, table in enumerate(soup.find_all("table"), 1):
        yield from grid([[c.get_text() for c in tr.find_all(["td", "th"], recursive=False)] for tr in table.find_all("tr")], f"{label} table {t}")


def read_eml(data):
    msg = email.message_from_bytes(data, policy=email.policy.default)
    for k, v in msg.items():
        if k.lower() not in ("content-type", "mime-version", "content-transfer-encoding"):
            yield "file", "Mail header", 0, k, clean(v)
    for part in msg.walk():
        name = part.get_filename()
        if name:                                                   # attachment: hand it to its own extractor
            reader = READERS.get(Path(name).suffix.lower())
            for scope, where, *rest in reader[1](part.get_payload(decode=True)) if reader else ():
                yield scope, f"Attachment {name} {where}", *rest
        elif part.get_content_type() == "text/html":
            yield from read_html(part.get_content(), "Mail body")
        elif part.get_content_type() == "text/plain":
            yield "file", "Mail body", 0, "(loose text)", clean(part.get_content())


def read_jpg(data):
    from PIL import ExifTags, Image
    im = Image.open(io.BytesIO(data))
    yield "file", "Image", 0, "Dimensions", f"{im.width} x {im.height}"
    exif = im.getexif()
    tags = {ExifTags.TAGS.get(k, str(k)): v for k, v in {**exif, **exif.get_ifd(0x8769)}.items() if k not in (0x8769, 0x8825)}
    gps = exif.get_ifd(0x8825)
    if 2 in gps and 4 in gps:
        deg = lambda t, ref: round((float(t[0]) + float(t[1]) / 60 + float(t[2]) / 3600) * (-1 if ref in "SW" else 1), 4)
        yield "file", "EXIF GPS", 0, "GPSLocation", f"{deg(gps[2], gps[1])}, {deg(gps[4], gps[3])}"
    for name, v in tags.items():
        if isinstance(v, bytes):                                   # UserComment starts with an 8-byte charset label
            v = v[8:].decode("utf-16-be" if v.startswith(b"UNICODE") else "utf-8", "replace")
        if isinstance(v, str) and v[:1] in "{[":
            for path, row, value in _walk(json.loads(v), [], 0):
                names = [p for p in path if isinstance(p, str)]
                yield "table" if row else "file", f"EXIF {name}", row, names[-1], clean(value)
        else:
            yield "file", "EXIF", 0, name, clean(v)


READERS = {".pdf": ("PDF", read_pdf), ".docx": ("DOCX", read_docx), ".xlsx": ("XLSX", read_xlsx), ".csv": ("CSV", read_csv),
           ".json": ("JSON", read_json), ".xml": ("XML", read_xml), ".html": ("HTML", read_html), ".pptx": ("PPTX", read_pptx),
           ".eml": ("EML", read_eml), ".jpg": ("JPG", read_jpg), ".jpeg": ("JPG", read_jpg)}


def extract(path):
    """Read one file and return its Items, empty cells dropped."""
    path = Path(path)
    fmt, reader = READERS[path.suffix.lower()]
    items = [Item(path.name, fmt, "file", "File system", 0, "File size", f"{path.stat().st_size / 1024:.0f} KB")]
    for scope, container, row, field, value in reader(path.read_bytes()):
        value = clean(value)
        if not is_null(value):
            items.append(Item(path.name, fmt, scope, container, row, clean(field), value))
    return items
