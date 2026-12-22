from datetime import date
from decimal import Decimal

from app.db import FinanceDatabase
from app.schemas import BudgetRule, ReceiptRecord


def test_insert_and_deduplicate_by_hash() -> None:
    db = FinanceDatabase(":memory:")
    r1 = ReceiptRecord(
        receipt_date=date(2026, 12, 10),
        amount="250.00",
        currency="TRY",
        merchant="Migros #1",
        category="groceries",
    )
    r2 = ReceiptRecord(
        receipt_date=date(2026, 12, 10),
        amount="250,00",
        currency="₺",
        merchant="migros 1",
        category="groceries",
    )

    first = db.upsert_receipt(r1)
    second = db.upsert_receipt(r2)

    assert first.status == "inserted"
    assert second.status == "duplicate"
    assert len(db.list_receipts()) == 1
    db.close()


def test_monthly_summary_and_budget_alerts() -> None:
    db = FinanceDatabase(":memory:")
    db.set_budget_rule(
        BudgetRule(category="groceries", monthly_limit="1000.00", alert_threshold="0.80")
    )
    db.upsert_receipt(
        ReceiptRecord(
            receipt_date=date(2026, 12, 5),
            amount="850.00",
            currency="TRY",
            merchant="Migros",
            category="groceries",
        )
    )

    summary = db.monthly_summary("2026-12")
    alerts = db.budget_alerts("2026-12")

    assert summary["groceries"] == Decimal("850.00")
    assert len(alerts) == 1
    assert alerts[0].status == "warning"
    db.close()