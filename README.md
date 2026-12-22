# FinLedger OCR

A modular personal finance and receipt tracking application built with Python, Pydantic v2, SQLite, deterministic rules, optional LLM fallback, and Streamlit.

## Quick Start

```bash
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
pytest -v
$env:PYTHONPATH = "."
python -m streamlit run app\streamlit_app.py
