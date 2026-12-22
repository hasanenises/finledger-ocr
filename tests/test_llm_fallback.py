from datetime import date

from app.llm_fallback import LLMFallbackClient
from app.schemas import ReceiptRecord


def _sample_receipt() -> ReceiptRecord:
    return ReceiptRecord(
        receipt_date=date(2026, 12, 21),
        amount="420.00",
        currency="TRY",
        merchant="Gizemli Tasarım Atölyesi",
    )


def test_fallback_skips_safely_without_api_key(monkeypatch) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    client = LLMFallbackClient(api_key="")

    result = client.categorize_receipt(_sample_receipt())

    assert result.decided_by == "default"
    assert result.category == "uncategorized"
    assert client.is_configured is False


def test_fallback_uses_injected_transport_and_validates_category() -> None:
    def fake_transport(api_key: str, model: str, prompt: str) -> str:
        assert api_key == "test-key"
        return '{"category": "shopping", "confidence": 0.84, "reason": "Design shop"}'

    client = LLMFallbackClient(api_key="test-key", transport=fake_transport)
    result = client.categorize_receipt(_sample_receipt())

    assert result.decided_by == "llm_fallback"
    assert result.category == "shopping"
    assert result.confidence == 0.84