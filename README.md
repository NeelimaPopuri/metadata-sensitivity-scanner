# Metadata sensitivity scanner

Reads files in 10 formats, pulls out their metadata, finds PHI, PII, PCI and identity data, and writes masked reports.

**All sample data is synthetic.** Names are random pairings, emails use `example.*` domains, phones use the 555-01xx block, SSNs use ranges that are never issued, and card numbers are built on public test-card prefixes.

## Results on the sample data

| File | Values read | PHI | PII | PCI | Identity | Highest level |
|---|--:|--:|--:|--:|--:|---|
| 01_admissions_register.pdf | 2,347 | 1,096 | 719 | 36 | 39 | Critical |
| 02_hr_onboarding.docx | 1,308 | 12 | 658 | 39 | 458 | Critical |
| 03_billing_ledger.xlsx | 8,724 | 1,045 | 2,469 | 2,918 | 113 | Critical |
| 04_crm_export.csv | 12,759 | 176 | 7,944 | 394 | 217 | Critical |
| 05_ehr_bridge_dump.json | 5,650 | 2,528 | 2,022 | 91 | 51 | Critical |
| 06_payment_gateway.xml | 5,594 | 77 | 1,566 | 2,651 | 108 | Critical |
| 07_support_queue.html | 2,704 | 29 | 1,186 | 83 | 409 | Critical |
| 08_travel_desk.pptx | 507 | 0 | 218 | 68 | 138 | Critical |
| 09_claims_mail.eml | 1,520 | 595 | 684 | 33 | 42 | Critical |
| 10_badge_scan.jpg | 208 | 0 | 45 | 0 | 116 | High |

Measured against an answer key of 24,240 distinct planted values: **99.7% precision, 99.2% recall**.

The sample files and the detector were written together, so expect lower scores on data the scanner has not seen.

## Run it

Open `main.py` and click **Run**, or use `python main.py`. It installs what is missing, scans the files and opens the report.

To run each step yourself:

```bash
pip install -r requirements.txt
python generate_data.py     # optional: recreate the sample files
python run_pipeline.py      # scan data/input, write output/ and docs/
python -m pytest            # accuracy, masking and leak tests
```

To scan another folder: `python run_pipeline.py --input path/to/folder --output out --docs out/html`

## Publish the web report

In the GitHub repo, open **Settings > Pages**, choose **Deploy from a branch**, then `main` and `/docs`. The page updates on every push.

## What you get

| File | Contents |
|---|---|
| `output/consolidated_metadata.csv` | One row per file, field and data type, with a masked example |
| `output/all_findings.csv` | Every sensitive value found, masked, with its location |
| `output/sensitivity_report.xlsx` | Both tables, plus a file summary and accuracy sheet, coloured by sensitivity |
| `docs/index.html` | The same report as a web page with filters |

## How it works

1. **Extract** (`scanner/extractors.py`). One reader per format, and every reader returns the same record: file, location, row, field, value. Readers also cover places people forget: document properties, cell comments, hidden sheets, speaker notes, HTML comments and hidden inputs, email headers and attachments, EXIF tags.
2. **Clean** (`scanner/normalize.py`). Repairs broken accents, removes invisible characters, converts full-width digits, and drops placeholders such as `N/A` and `#REF!`.
3. **Detect** (`scanner/detectors.py`). Three signals are combined:
   - the field name, accepted only if the value has the right shape
   - the value itself, using patterns, with a Luhn checksum for card numbers
   - the rest of the column, when the field name says nothing (`misc`, `field_6`)
4. **Classify**. Each data type has one category and one sensitivity level.
5. **Mask** (`scanner/masking.py`). Runs before any report is written. A test fails if a planted value appears unmasked in any report.

## Sensitivity levels

| Level | Data types |
|---|---|
| Critical | Card number, CVV, Social Security Number |
| High | Patient ID, diagnosis, ICD-10 code, medication, insurance ID, clinical value, date of birth, card expiry, cardholder name, passport, driver's license |
| Medium | Name, email, phone, address, GPS location, employee ID |
| Low | IP address, username |

## Mess built into the sample files

Inconsistent and misleading headers, headers repeated mid-table, values in the wrong column, duplicate and truncated rows, unquoted commas, two delimiters and two encodings in one CSV, JSON stored inside JSON strings, unclosed HTML tags, a forgotten hidden sheet, letter O typed for zero in card numbers, sensitive values buried in free-text notes, and look-alikes such as 16-digit order numbers and cards already masked at source.

## Known limits

- Text inside pictures is not read. The JPG is scanned through its EXIF metadata only.
- A name in free text is found only if a cue word such as "Patient" or "Customer" comes before it. This causes most of the misses.
- About 1 in 40 random 16-digit order numbers passes both card checks and is reported as a card.
- Patterns are tuned to US-style IDs, phones and addresses.
- The leak test skips CVVs, expiry dates, ICD codes and clinical values, because they are too short to search for reliably.
