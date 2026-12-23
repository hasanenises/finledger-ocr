from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Literal

from app.schemas import BudgetRule, CategorizationResult, CurrencyCode, ReceiptRecord, normalize_merchant

DEFAULT_CATEGORY_KEYWORDS: dict[str, tuple[str, ...]] = {
    "groceries": ("migros", "carrefour", "sok", "bim", "a101", "macrocenter", "market"),
    "dining": ("kahve", "starbucks", "espresso", "restoran", "lokanta", "burger", "pizza"),
    "transport": ("shell", "opet", "bp", "total", "uber", "taksi", "metro", "ibb", "bilet"),
    "utilities": ("elektrik", "dogalgaz", "su", "turkcell", "vodafone", "turk telekom", "internet"),
    "subscriptions": ("netflix", "spotify", "youtube", "icloud", "google", "openai", "github"),
}


@dataclass(frozen=True)
class BudgetStatus:
    """Kategori bazlı bütçe değerlendirme sonucu."""

    category: str
    currency: CurrencyCode
    spent: Decimal
    monthly_limit: Decimal
    ratio: float
    status: Literal["ok", "warning", "exceeded"]
    message: str


class DeterministicRuleEngine:
    """LLM kullanmadan kategori ve bütçe sapması üreten kural motoru."""

    def __init__(
        self,
        keyword_map: dict[str, tuple[str, ...]] | None = None,
        fallback_confidence_threshold: float = 0.75,
    ) -> None:
        raw_map = keyword_map if keyword_map is not None else DEFAULT_CATEGORY_KEYWORDS
        self.keyword_map: dict[str, tuple[str, ...]] = {
            category: tuple(normalize_merchant(kw) for kw in keywords)
            for category, keywords in raw_map.items()
        }
        self.fallback_confidence_threshold = fallback_confidence_threshold

    def categorize(self, receipt: ReceiptRecord) -> CategorizationResult:
        """Satıcı adını kurallarla eşleştirir; eşleşmezse belirsiz/düşük güven döner."""
        normalized_merchant = normalize_merchant(receipt.merchant)

        for category, keywords in self.keyword_map.items():
            for keyword in keywords:
                if keyword and keyword in normalized_merchant:
                    return CategorizationResult(
                        category=category,
                        confidence=0.95,
                        decided_by="rules",
                        reason=f"Matched keyword '{keyword}' in merchant.",
                    )

        return CategorizationResult(
            category="uncategorized",
            confidence=0.20,
            decided_by="default",
            reason="No deterministic keyword match; eligible for LLM fallback.",
        )

    def needs_llm_fallback(self, result: CategorizationResult) -> bool:
        """Düşük güvenli veya kategorisiz kayıtların LLM fallback'e gidip gitmeyeceğini belirler."""
        return (
            result.category == "uncategorized"
            or result.confidence < self.fallback_confidence_threshold
        )

    def evaluate_budget(self, category: str, spent: Decimal, rule: BudgetRule) -> BudgetStatus:
        """Harcanan tutarı bütçe kuralına göre değerlendirir."""
        limit = rule.monthly_limit
        ratio = float(spent / limit) if limit > 0 else 0.0

        if spent > limit:
            status: Literal["ok", "warning", "exceeded"] = "exceeded"
            message = f"{category}: limit exceeded ({spent:.2f} / {limit:.2f} {rule.currency})."
        elif spent >= limit * rule.alert_threshold:
            status = "warning"
            message = f"{category}: near limit ({spent:.2f} / {limit:.2f} {rule.currency})."
        else:
            status = "ok"
            message = f"{category}: within budget ({spent:.2f} / {limit:.2f} {rule.currency})."

        return BudgetStatus(
            category=category,
            currency=rule.currency,
            spent=spent,
            monthly_limit=limit,
            ratio=ratio,
            status=status,
            message=message,
        )