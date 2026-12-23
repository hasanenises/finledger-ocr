from datetime import date
from decimal import Decimal
import json
from pathlib import Path

from app.exporters import export_receipts_csv, export_report_json
from app.rules import BudgetStatus
from app.schemas import ReceiptRecord


def test_export_csv_and_json(tmp_path: Path) -> None:
    receipt = ReceiptRecord(
        receipt_date=date(2026, 12, 12),
        amount="300.00",
        currency="TRY",
        merchant="Migros",
        category="groceries",
    )
    csv_path = export_receipts_csv([receipt], tmp_path / "out.csv")
    assert csv_path.exists()
    assert "300.00" in csv_path.read_text(encoding="utf-8-sig")

    alert = BudgetStatus(
        category="groceries",
        currency="TRY",
        spent=Decimal("300.00"),
        monthly_limit=Decimal("1000.00"),
        ratio=0.3,
        status="ok",
        message="groceries: within budget (300.00 / 1000.00 TRY).",
    )
    json_path = export_report_json(
        "2026-12",
        [receipt],
        {"TRY": {"groceries": Decimal("300.00")}, "USD": {"groceries": Decimal("20.00")}},
        [alert],
        tmp_path / "report.json",
        summary_text="Aralık özeti hazır.",
    )
    data = json.loads(json_path.read_text(encoding="utf-8"))
    assert data["year_month"] == "2026-12"
    assert data["schema_version"] == 2
    assert data["totals_by_currency_and_category"] == {
        "TRY": {"groceries": "300.00"},
        "USD": {"groceries": "20.00"},
    }
    assert data["budget_alerts"][0]["currency"] == "TRY"
    assert len(data["receipts"]) == 1