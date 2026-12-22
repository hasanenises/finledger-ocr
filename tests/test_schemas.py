from datetime import date
from decimal import Decimal
import pytest
from pydantic import ValidationError

from app.schemas import BudgetRule, ReceiptRecord, normalize_merchant


def test_receipt_parses_tr_and_us_amounts_and_hashes_identically() -> None:
    r1 = ReceiptRecord(
        receipt_date=date(2026, 12, 15),
        amount="1.250,50",
        currency="₺",
        merchant="Migros Jet #42",
        source_type="image",
    )
    r2 = ReceiptRecord(
        receipt_date=date(2026, 12, 15),
        amount="1250.50",
        currency="TRY",
        merchant="migros jet 42",
        source_type="csv",
    )

    assert r1.amount == Decimal("1250.50")
    assert r1.currency == "TRY"
    assert r1.receipt_hash == r2.receipt_hash
    assert len(r1.receipt_hash or "") == 64


def test_normalize_merchant_strips_punctuation() -> None:
    assert normalize_merchant("  A.Ş. - Kahve Dünyası! ") == "a ş kahve dünyası"


def test_negative_or_zero_amount_rejected() -> None:
    with pytest.raises(ValidationError):
        ReceiptRecord(
            receipt_date=date(2026, 12, 15),
            amount="0",
            merchant="Test Market",
        )


def test_budget_rule_threshold_bounds() -> None:
    rule = BudgetRule(category="groceries", monthly_limit="10000")
    assert rule.alert_threshold == Decimal("0.80")

    with pytest.raises(ValidationError):
        BudgetRule(category="groceries", monthly_limit="10000", alert_threshold="1.5")