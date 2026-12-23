"""Start here. In VS Code, open this file and click the Run button.

It installs any missing packages, creates the sample files if there are none,
scans them, and opens the masked report in your browser.
"""
import importlib.util
import subprocess
import sys
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PACKAGES = ["pdfplumber", "docx", "pptx", "openpyxl", "lxml", "bs4", "PIL", "reportlab"]


def main():
    if any(importlib.util.find_spec(p) is None for p in PACKAGES):
        print("Installing packages (first run only)...")
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-r", str(ROOT / "requirements.txt")], check=True)

    folder = ROOT / "data" / "input"
    if not folder.exists() or not any(folder.iterdir()):
        print("Creating the 10 sample files...")
        subprocess.run([sys.executable, str(ROOT / "generate_data.py")], check=True)

    print("Scanning files...\n", flush=True)
    from run_pipeline import main as run
    code = run()

    report = ROOT / "docs" / "index.html"
    print(f"\nReports saved in: {ROOT / 'output'}\nOpening the web report: {report}")
    webbrowser.open(report.as_uri())
    return code


if __name__ == "__main__":
    raise SystemExit(main())
