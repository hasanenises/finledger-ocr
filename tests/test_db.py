from datetime import date
from decimal import Decimal
import sqlite3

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

    assert summary["TRY"]["groceries"] == Decimal("850.00")
    assert len(alerts) == 1
    assert alerts[0].status == "warning"
    db.close()

def test_mixed_currency_totals_and_budgets() -> None:
    db = FinanceDatabase(":memory:")
    try:
        for currency, amount, day in [
            ("TRY", "100.10", date(2026, 12, 1)),
            ("TRY", "50.20", date(2026, 12, 2)),
            ("USD", "20.00", date(2026, 12, 1)),
            ("EUR", "300.00", date(2026, 12, 1)),
            ("GBP", "10.00", date(2026, 11, 1)),
        ]:
            db.upsert_receipt(ReceiptRecord(
                receipt_date=day, merchant="Market", currency=currency,
                amount=amount, category="groceries",
            ))
        for currency, limit in [("TRY", "200.00"), ("USD", "15.00"), ("GBP", "50.00")]:
            db.set_budget_rule(BudgetRule(category="groceries", currency=currency, monthly_limit=limit))

        assert db.monthly_summary("2026-12") == {
            "TRY": {"groceries": Decimal("150.30")},
            "USD": {"groceries": Decimal("20.00")},
            "EUR": {"groceries": Decimal("300.00")},
        }
        alerts = {alert.currency: alert for alert in db.budget_alerts("2026-12")}
        assert alerts["TRY"].spent == Decimal("150.30")
        assert alerts["TRY"].status == "ok"
        assert alerts["USD"].spent == Decimal("20.00")
        assert alerts["USD"].status == "exceeded"
        assert alerts["GBP"].spent == Decimal("0.00")
        assert alerts["GBP"].status == "ok"
        assert "EUR" not in alerts
        assert db.monthly_summary("2026-10") == {}

        # Updating one currency must not overwrite another's budget.
        db.set_budget_rule(BudgetRule(category="groceries", currency="USD", monthly_limit="40.00"))
        alerts = {alert.currency: alert for alert in db.budget_alerts("2026-12")}
        assert alerts["USD"].monthly_limit == Decimal("40.00")
        assert alerts["TRY"].monthly_limit == Decimal("200.00")
        assert alerts["GBP"].monthly_limit == Decimal("50.00")
    finally:
        db.close()


def test_legacy_budget_schema_migrates_without_losing_data(tmp_path) -> None:
    path = tmp_path / "legacy.sqlite"
    connection = sqlite3.connect(path)
    with connection:
        connection.executescript("""
            CREATE TABLE budget_rules (
                category TEXT PRIMARY KEY,
                monthly_limit_cents INTEGER NOT NULL,
                currency TEXT NOT NULL,
                alert_threshold TEXT NOT NULL
            );
            INSERT INTO budget_rules VALUES ('groceries', 12345, 'EUR', '0.80');
        """)
    connection.close()
    db = FinanceDatabase(path)
    try:
        db.upsert_receipt(ReceiptRecord(
            receipt_date=date(2026, 12, 2), merchant="Market",
            amount="100.00", currency="EUR", category="groceries",
        ))
        db.set_budget_rule(BudgetRule(category="groceries", currency="TRY", monthly_limit="500.00"))
        alerts = {alert.currency: alert for alert in db.budget_alerts("2026-12")}
        assert alerts["EUR"].monthly_limit == Decimal("123.45")
        assert alerts["EUR"].status == "warning"
        assert alerts["TRY"].spent == Decimal("0.00")
    finally:
        db.close()

    # Migration can be run again on the next app start.
    db = FinanceDatabase(path)
    try:
        assert len(db.budget_alerts("2026-12")) == 2
        assert len(db.list_receipts()) == 1
        assert db.monthly_summary("2026-12") == {"EUR": {"groceries": Decimal("100.00")}}
    finally:
        db.close()
