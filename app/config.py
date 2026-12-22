from __future__ import annotations

from dataclasses import dataclass
from datetime import date
import os
from pathlib import Path


@dataclass(frozen=True)
class AppSettings:
    db_path: Path
    export_dir: Path
    default_month: str
    gemini_model: str


def load_settings() -> AppSettings:
    db_raw = os.getenv("FINLEDGER_DB_PATH", "data/finledger.db").strip()
    export_raw = os.getenv("FINLEDGER_EXPORT_DIR", "data/exports").strip()
    default_month = os.getenv("FINLEDGER_DEFAULT_MONTH", "").strip()
    if not default_month:
        default_month = date.today().strftime("%Y-%m")
    gemini_model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip()

    return AppSettings(
        db_path=Path(db_raw or "data/finledger.db"),
        export_dir=Path(export_raw or "data/exports"),
        default_month=default_month,
        gemini_model=gemini_model or "gemini-2.5-flash",
    )