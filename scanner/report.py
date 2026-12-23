"""Write the masked reports: CSV, XLSX and a single-page HTML report."""
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path

from .detectors import CATEGORIES, LEVELS, TYPES, header_hint
from .masking import mask
from .normalize import snake

COLUMNS = ["File Name", "File Format", "Metadata Field", "Extracted Value", "Data Category", "Sensitivity Level", "Data Type", "Scope", "Values Found", "Confidence", "Detected By", "Location"]
FINDING_COLUMNS = ["File Name", "File Format", "Location", "Row", "Metadata Field", "Masked Value", "Data Category", "Sensitivity Level", "Data Type", "Confidence", "Detected By"]
SCOPE = {"file": "Document metadata", "table": "Table column"}
FILL = {"Critical": "F4B6B0", "High": "F9D5A7", "Medium": "FBEFB5", "Low": "DCEBE9"}


def _sample(item):
    """Value to show for a field with no findings. Withhold anything we are not sure about."""
    if header_hint(snake(item.field)) or item.field.startswith("(") or len(item.value) > 60:
        return "[withheld: free text]"
    return item.value


def consolidate(items, findings):
    """One row per file + field + data type, sensitive rows first within each file."""
    groups, flagged, rows = defaultdict(list), set(), []
    for f in findings:
        groups[f.item.file, f.item.scope, f.item.field, f.type].append(f)
        flagged.add((f.item.file, f.item.scope, f.item.field))
    for (file, scope, field, t), fs in groups.items():
        label, cat, level = TYPES[t]
        best = max(fs, key=lambda f: ["Low", "Medium", "High"].index(f.confidence))
        rows.append([file, best.item.fmt, field, mask(t, best.value), cat, level, label, SCOPE[scope], len(fs), best.confidence, Counter(f.how for f in fs).most_common(1)[0][0], best.item.container])
    plain = {}
    for i in items:
        k = (i.file, i.scope, i.field)
        if k not in flagged:
            plain.setdefault(k, [i, 0])[1] += 1
    for (file, scope, field), (i, n) in plain.items():
        rows.append([file, i.fmt, field, _sample(i), "None", "None", "Not sensitive", SCOPE[scope], n, "", "", i.container])
    rank = lambda lv: -LEVELS.index(lv) if lv in LEVELS else 9
    return sorted(rows, key=lambda r: (r[0], rank(r[5]), -r[8]))


def summarize(items, findings):
    out = []
    for file in sorted({i.file for i in items}):
        mine = [f for f in findings if f.item.file == file]
        cats = Counter(TYPES[f.type][1] for f in mine)
        levels = Counter(TYPES[f.type][2] for f in mine)
        out.append({"file": file, "format": next(i.fmt for i in items if i.file == file), "values": sum(i.file == file for i in items), "sensitive": len(mine),
                    "categories": {c: cats[c] for c in CATEGORIES}, "levels": {l: levels[l] for l in LEVELS},
                    "highest": max(levels, key=LEVELS.index) if levels else "None", "multi": len(cats) > 1,
                    "fields": len({(f.item.scope, f.item.field) for f in mine})})
    return out


def _csv(path, header, rows):
    # A leading = + - @ would run as a formula when the file is opened in a spreadsheet.
    safe = lambda v: "'" + v if isinstance(v, str) and v[:1] in "=+-@" else v
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows([safe(v) for v in r] for r in rows)


def _xlsx(path, rows, summary, finding_rows, scores):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    wb = Workbook()
    wb.remove(wb.active)

    def sheet(title, header, data, widths, level_col=None):
        ws = wb.create_sheet(title)
        ws.append(header)
        for c in ws[1]:
            c.font, c.fill, c.alignment = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="0B5D63"), Alignment(vertical="center", wrap_text=True)
        for n, r in enumerate(data, 2):            # counted here: ws.max_row rescans the sheet each time
            ws.append(r)
            if isinstance(r[3], str) and r[3][:1] == "=":
                ws.cell(n, 4).data_type = "s"
            if level_col is not None and r[level_col] in FILL:
                ws.cell(n, level_col + 1).fill = PatternFill("solid", fgColor=FILL[r[level_col]])
        for i, w in enumerate(widths, 1):
            ws.column_dimensions[get_column_letter(i)].width = w
        ws.freeze_panes, ws.auto_filter.ref = "A2", ws.dimensions
        return ws

    sheet("File summary", ["File Name", "File Format", "Values Read", "Sensitive Values", "Sensitive Fields", *CATEGORIES, "Multiple Categories", "Highest Level"],
          [[s["file"], s["format"], s["values"], s["sensitive"], s["fields"], *s["categories"].values(), "Yes" if s["multi"] else "No", s["highest"]] for s in summary],
          [30, 12, 12, 12, 12, 10, 10, 10, 10, 12, 14], 10)
    sheet("Consolidated metadata", COLUMNS, rows, [30, 12, 24, 34, 14, 14, 24, 20, 12, 12, 28, 34], 5)
    sheet("All findings", FINDING_COLUMNS, finding_rows, [30, 12, 34, 8, 24, 34, 14, 14, 24, 12, 28], 7)
    if scores:
        ws = sheet("Accuracy", ["Data Type", "Planted", "Found", "Correct", "Precision", "Recall"],
                   [[TYPES[k][0] if k in TYPES else k, *v.values()] for k, v in [*scores["by_type"].items(), ("All types", scores["overall"])]], [28, 12, 12, 12, 12, 12])
        for row in ws.iter_rows(min_row=2, min_col=5, max_col=6):
            for c in row:
                c.number_format = "0.0%"
    wb.save(path)


def write_reports(items, findings, scores, out, docs):
    out, docs = Path(out), Path(docs)
    out.mkdir(parents=True, exist_ok=True)
    docs.mkdir(parents=True, exist_ok=True)
    rows, summary = consolidate(items, findings), summarize(items, findings)
    finding_rows = []
    for f in findings:
        label, cat, level = TYPES[f.type]
        finding_rows.append([f.item.file, f.item.fmt, f.item.container, f.item.row, f.item.field, mask(f.type, f.value), cat, level, label, f.confidence, f.how])
    _csv(out / "consolidated_metadata.csv", COLUMNS, rows)
    _csv(out / "all_findings.csv", FINDING_COLUMNS, finding_rows)
    _xlsx(out / "sensitivity_report.xlsx", rows, summary, finding_rows, scores)
    data = {"rows": rows, "summary": summary, "scores": scores, "types": {k: v[0] for k, v in TYPES.items()}}
    (out / "summary.json").write_text(json.dumps({"summary": summary, "accuracy": scores}, indent=1), encoding="utf-8")
    template = (Path(__file__).parent / "report_template.html").read_text(encoding="utf-8")
    blob = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    (docs / "index.html").write_text(template.replace("/*DATA*/null", blob), encoding="utf-8")
    return rows, summary
