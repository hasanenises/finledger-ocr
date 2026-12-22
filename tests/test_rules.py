from datetime import date
from decimal import Decimal

from app.rules import DeterministicRuleEngine
from app.schemas import BudgetRule, ReceiptRecord


def _make_receipt(merchant: str, amount: str = "100.00") -> ReceiptRecord:
    return ReceiptRecord(
        receipt_date=date(2026, 12, 20),
        amount=amount,
        currency="TRY",
        merchant=merchant,
    )


def test_categorize_known_merchant_and_skip_llm_fallback() -> None:
    engine = DeterministicRuleEngine()
    receipt = _make_receipt("Migros Jet #42", "350.00")

    result = engine.categorize(receipt)

    assert result.category == "groceries"
    assert result.decided_by == "rules"
    assert engine.needs_llm_fallback(result) is False


def test_categorize_unknown_merchant_triggers_llm_fallback() -> None:
    engine = DeterministicRuleEngine()
    receipt = _make_receipt("Bilinmeyen Butik X", "900.00")

    result = engine.categorize(receipt)

    assert result.category == "uncategorized"
    assert result.decided_by == "default"
    assert engine.needs_llm_fallback(result) is True


def test_budget_status_ok_warning_and_exceeded() -> None:
    engine = DeterministicRuleEngine()
    rule = BudgetRule(category="groceries", monthly_limit="1000.00", alert_threshold="0.80")

    ok_status = engine.evaluate_budget("groceries", Decimal("500.00"), rule)
    warn_status = engine.evaluate_budget("groceries", Decimal("850.00"), rule)
    over_status = engine.evaluate_budget("groceries", Decimal("1200.00"), rule)

    assert ok_status.status == "ok"
    assert warn_status.status == "warning"
    assert over_status.status == "exceeded"