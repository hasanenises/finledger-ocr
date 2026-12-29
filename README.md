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

[**Download the Windows launcher**](https://github.com/hasanenises/finledger-ocr/releases/download/windows-launcher-v1/FinLedger-OCR-Windows.zip)

1. Extract the ZIP to a folder.
2. Install [Python 3.11 or 3.12](https://www.python.org/downloads/windows/) if you do not have it.
3. Double-click **BASLAT.exe**. Choose the graphical setup on the first run to install the required packages.

The launcher opens the app in your usual browser. No command prompt is required. Python and its packages are not bundled; first-time setup needs an Internet connection. Follow Windows security guidance when opening unsigned applications.

Select **Dosya Yükle** to import your receipts, or **Manuel Fiş Ekle** to enter one yourself. For a quick example, choose December 2026 and upload `sample/sample_receipts.csv`.

Image recognition uses an optional extra OCR package; spreadsheets and text-PDF imports do not need it.

## Spending and privacy

FinLedger keeps TRY, USD, EUR and GBP totals and budgets separate, without automatic currency conversion. Data is stored in `data/finledger.db` by default; back up your database before updating.

No API key is required for local use. To enable optional Gemini assistance, set `GEMINI_API_KEY` in your environment (see `.env.example`), which may send receipt details or monthly totals to Google and incur charges under your provider's account. Leave the key unset for local-only use.

## Technologies

Python, Streamlit, Pydantic, SQLite, RapidOCR (optional), Google Gemini (optional).

**Technology:** Python · Streamlit · SQLite · OCR
