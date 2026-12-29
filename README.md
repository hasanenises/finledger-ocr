# FinLedger OCR

**Track your receipts, spending and budgets in one personal finance workspace.**

FinLedger OCR turns receipts and spreadsheets into organized financial records, helping you understand where your money goes and stay within your monthly budgets.

## Features

- Import CSV, XLSX, text-based PDF and supported receipt images, or enter a receipt manually.
- Automatically categorize familiar merchants and skip duplicate receipts.
- Overview of monthly spending by category and currency.
- Set category budgets and receive near-limit or exceeded-budget warnings.
- Export receipts as CSV and monthly reports as JSON.
- Keep records in a local database.

## Quick start

Download this repository and open its folder. With Python installed, run the following on Windows:

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:PYTHONPATH = "."
.venv\Scripts\python.exe -m streamlit run app/streamlit_app.py
```

On Linux or macOS, use `.venv/bin/python` instead of `.venv\Scripts\python.exe` and launch with `PYTHONPATH=. .venv/bin/python -m streamlit run app/streamlit_app.py`.

Open [localhost:8501](http://localhost:8501). Select **Dosya Yükle** to import your receipts, or **Manuel Fiş Ekle** to enter one yourself. For a quick example, choose December 2026 and upload `sample/sample_receipts.csv`.

Image recognition is optional; install `rapidocr-onnxruntime` in the virtual environment to use it. Spreadsheet and text-PDF imports do not need that extra dependency.

## Spending and privacy

FinLedger keeps TRY, USD, EUR and GBP totals and budgets separate, without automatic currency conversion. Data is stored in `data/finledger.db` by default; back up your database before updating.

No API key is required for local use. To enable optional Gemini assistance, set `GEMINI_API_KEY` in your environment (see `.env.example`), which may send receipt details or monthly totals to Google and incur charges under your provider's account. Leave the key unset for local-only use.

## Technologies

Python, Streamlit, Pydantic, SQLite, RapidOCR (optional), Google Gemini (optional).
