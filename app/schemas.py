from __future__ import annotations

from datetime import date
from decimal import Decimal, InvalidOperation
import hashlib
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

CurrencyCode = Literal["TRY", "USD", "EUR", "GBP"]


def normalize_merchant(value: str) -> str:
    """Satıcı adını hash ve kural eşleşmesi için normalize eder."""
    cleaned = re.sub(r"[^a-z0-9çğıöşü\s]", " ", value.lower(), flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", cleaned).strip()


class ReceiptRecord(BaseModel):
    """OCR, PDF veya tablo girdisinden çıkan doğrulanmış fiş şeması."""

    model_config = ConfigDict(str_strip_whitespace=True)

    receipt_date: date
    amount: Decimal = Field(gt=Decimal("0"))
    currency: CurrencyCode = "TRY"
    merchant: str = Field(min_length=1, max_length=160)
    category: str = Field(default="uncategorized", min_length=1, max_length=64)
    source_type: Literal["image", "pdf", "csv", "xlsx", "manual"] = "manual"
    raw_reference: str | None = Field(default=None, max_length=255)
    receipt_hash: str | None = None

    @field_validator("amount", mode="before")
    @classmethod
    def parse_amount(cls, value: object) -> Decimal:
        if isinstance(value, Decimal):
            return value
        if isinstance(value, (int, float)):
            return Decimal(str(value))
        if isinstance(value, str):
            text = value.strip().replace(" ", "")
            # Hem 1.234,56 hem 1,234.56 formatlarını güvenli ayrıştır
            if "," in text and "." in text:
                if text.rfind(",") > text.rfind("."):
                    text = text.replace(".", "").replace(",", ".")
                else:
                    text = text.replace(",", "")
            elif "," in text:
                text = text.replace(",", ".")
            try:
                return Decimal(text)
            except InvalidOperation as exc:
                raise ValueError(f"Geçersiz tutar formatı: {value}") from exc
        raise ValueError("Tutar sayısal veya metin olmalıdır.")

    @field_validator("currency", mode="before")
    @classmethod
    def normalize_currency(cls, value: object) -> str:
        if not isinstance(value, str):
            return "TRY"
        mapping = {
            "₺": "TRY",
            "TL": "TRY",
            "TRY": "TRY",
            "$": "USD",
            "USD": "USD",
            "€": "EUR",
            "EUR": "EUR",
            "£": "GBP",
            "GBP": "GBP",
        }
        code = mapping.get(value.strip().upper())
        if code is None:
            raise ValueError(f"Desteklenmeyen para birimi: {value}")
        return code

    @model_validator(mode="after")
    def ensure_hash(self) -> ReceiptRecord:
        if not self.receipt_hash:
            self.receipt_hash = self.compute_hash()
        return self

    def compute_hash(self) -> str:
        """Tarih, normalize satıcı, tutar ve para biriminden deterministik SHA-256 üretir."""
        payload = "|".join(
            [
                self.receipt_date.isoformat(),
                normalize_merchant(self.merchant),
                f"{self.amount:.2f}",
                self.currency,
            ]
        )
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class BudgetRule(BaseModel):
    """Kategori bazlı aylık bütçe sınırı."""

    category: str = Field(min_length=1, max_length=64)
    monthly_limit: Decimal = Field(gt=Decimal("0"))
    currency: CurrencyCode = "TRY"
    alert_threshold: Decimal = Field(default=Decimal("0.80"), gt=Decimal("0"), le=Decimal("1.0"))


class CategorizationResult(BaseModel):
    """Kural motoru veya LLM fallback çıktısı."""

    category: str
    confidence: float = Field(ge=0.0, le=1.0)
    decided_by: Literal["rules", "llm_fallback", "default"]
    reason: str