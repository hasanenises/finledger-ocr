# FinLedger OCR

A modular personal finance and receipt tracker built with Python, Streamlit, Pydantic v2 and SQLite. It imports receipts and spreadsheets, categorizes spending with deterministic rules, prevents duplicate entries, tracks budgets and exports CSV/JSON reports. Gemini is an optional fallback, not a requirement.

## Features

- Import CSV, XLSX, PDF and supported receipt images, or enter receipts manually.
- Validate receipt dates, amounts and supported currencies (TRY, USD, EUR, GBP).
- Categorize known merchants locally and optionally use Gemini for ambiguous records.
- Prevent duplicate receipts using deterministic hashes and SQLite.
- View monthly spending by category **and currency**, with independent budgets for each category/currency pair.
- Export receipt records and structured monthly reports.

## Quick start

Windows (PowerShell), from the repository root:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pytest -v
$env:PYTHONPATH = "."
python -m streamlit run app/streamlit_app.py
```

Linux/macOS:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pytest -v
PYTHONPATH=. python -m streamlit run app/streamlit_app.py
```

The app stores receipts locally in `data/finledger.db` by default. See `.env.example` for optional environment variables. Set `GEMINI_API_KEY` only if you want to enable the optional Gemini features; keep the key private. For optional image OCR, install the extra dependency with `python -m pip install rapidocr-onnxruntime`. CSV, XLSX and text-based PDF imports do not require this OCR package.

## One-minute sample demo (no API key)

1. Launch the app with a fresh database and set the period to `2026-12`.
2. Keep the LLM fallback off. Set a groceries budget of 1,500.00 TRY and an 80% warning threshold.
3. Import `sample/sample_receipts.csv` through **Dosya Yükle**.
4. Expect three new records, one duplicate skipped, and a groceries near-limit warning.

Monthly totals: groceries 1,250.50 TRY, transport 850.00 TRY, uncategorized 420.00 TRY.

For a mixed-currency example, use **Manuel Fiş Ekle** to add a 20.00 USD groceries receipt for December. The app shows that USD total separately from TRY. A USD groceries budget of 15.00 will be exceeded without affecting the TRY budget.

## Currency handling

No exchange-rate conversion is performed. Different currencies are never added together when calculating monthly totals or evaluating budgets. Older databases are upgraded automatically on startup, preserving existing receipts and budgets; back up the database before upgrading.

JSON reports use schema version 2: `totals_by_currency_and_category` contains a nested currency/category map, and each budget alert has a `currency` field. Consumers of the old `totals_by_category` field should migrate to the new structure.

## Architecture

- `app/schemas.py` — validated receipt and budget models
- `app/extractors.py` — input extraction
- `app/rules.py` — classification and budget rules
- `app/db.py` — SQLite persistence and currency-separated totals
- `app/llm_fallback.py` — optional Gemini integration
- `app/exporters.py` — CSV and JSON export
- `app/streamlit_app.py` — interactive application
- `tests/` — automated model, database, rules, export and UI tests
