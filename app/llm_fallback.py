from __future__ import annotations

import json
import os
from typing import Callable, Iterable
from urllib import error, request

from app.schemas import CategorizationResult, ReceiptRecord

ALLOWED_CATEGORIES: tuple[str, ...] = (
    "groceries",
    "dining",
    "transport",
    "utilities",
    "subscriptions",
    "shopping",
    "healthcare",
    "other",
)

TransportFn = Callable[[str, str, str], str]


def _default_gemini_transport(api_key: str, model: str, prompt: str) -> str:
    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{model}:generateContent?key={api_key}"
    )
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.0, "responseMimeType": "application/json"},
    }
    req = request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with request.urlopen(req, timeout=15) as resp:
            body = json.loads(resp.read().decode("utf-8"))
    except (error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"LLM isteği başarısız oldu: {exc}") from exc

    candidates = body.get("candidates") or []
    if not candidates:
        raise RuntimeError("LLM yanıtında aday bulunamadı.")
    parts = (candidates[0].get("content") or {}).get("parts") or []
    if not parts or "text" not in parts[0]:
        raise RuntimeError("LLM yanıtında metin alanı yok.")
    return str(parts[0]["text"])


class LLMFallbackClient:
    """Kural motorunun çözemediği kayıtlar için opsiyonel LLM fallback istemcisi."""

    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        transport: TransportFn | None = None,
    ) -> None:
        self.api_key = api_key if api_key is not None else os.getenv("GEMINI_API_KEY", "").strip()
        self.model = model or os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip()
        self.transport = transport or _default_gemini_transport

    @property
    def is_configured(self) -> bool:
        return bool(self.api_key)

    def categorize_receipt(self, receipt: ReceiptRecord) -> CategorizationResult:
        """API anahtarı yoksa veya hata olursa güvenli default döner."""
        if not self.is_configured:
            return CategorizationResult(
                category="uncategorized",
                confidence=0.20,
                decided_by="default",
                reason="LLM fallback skipped: GEMINI_API_KEY is not set.",
            )

        prompt = (
            "Classify this receipt into one category from "
            f"{list(ALLOWED_CATEGORIES)}. Return JSON only with keys "
            '{"category": "...", "confidence": 0.0-1.0, "reason": "..."}.\n'
            f"Merchant: {receipt.merchant}\n"
            f"Amount: {receipt.amount} {receipt.currency}\n"
            f"Date: {receipt.receipt_date.isoformat()}"
        )

        try:
            raw_text = self.transport(self.api_key, self.model, prompt)
            data = json.loads(raw_text)
            category = str(data.get("category", "other")).strip().lower()
            if category not in ALLOWED_CATEGORIES:
                category = "other"
            confidence = float(data.get("confidence", 0.6))
            reason = str(data.get("reason", "LLM fallback classification.")).strip()
            return CategorizationResult(
                category=category,
                confidence=confidence,
                decided_by="llm_fallback",
                reason=reason or "LLM fallback classification.",
            )
        except Exception as exc:  # noqa: BLE001
            return CategorizationResult(
                category="uncategorized",
                confidence=0.20,
                decided_by="default",
                reason=f"LLM fallback failed safely: {exc}",
            )

    def summarize_month(self, year_month: str, totals: Iterable[tuple[str, str]]) -> str:
        """Aylık kategori toplamları için kısa özet üretir; anahtar yoksa deterministik metin döner."""
        rows = list(totals)
        fallback_summary = (
            f"{year_month} özeti: "
            + (", ".join(f"{cat}={amt}" for cat, amt in rows) if rows else "kayıt yok.")
        )
        if not self.is_configured or not rows:
            return fallback_summary

        prompt = (
            f"Write a concise 2-sentence spending summary in Turkish for {year_month} "
            f"based on these totals: {dict(rows)}. "
            "Preserve currency labels. Never add, compare, or convert different currencies."
        )
        try:
            return self.transport(self.api_key, self.model, prompt).strip() or fallback_summary
        except Exception:  # noqa: BLE001
            return fallback_summary