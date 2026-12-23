from __future__ import annotations

import csv
from decimal import Decimal
import json
from pathlib import Path

from app.rules import BudgetStatus
from app.schemas import CurrencyCode, ReceiptRecord


def export_receipts_csv(receipts: list[ReceiptRecord], output_path: Path | str) -> Path:
    """Fiş kayıtlarını Excel uyumlu UTF-8 CSV dosyasına yazar."""
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)

    fieldnames = [
        "receipt_date",
        "merchant",
        "amount",
        "currency",
        "category",
        "source_type",
        "raw_reference",
        "receipt_hash",
    ]
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for item in receipts:
            writer.writerow(
                {
                    "receipt_date": item.receipt_date.isoformat(),
                    "merchant": item.merchant,
                    "amount": f"{item.amount:.2f}",
                    "currency": item.currency,
                    "category": item.category,
                    "source_type": item.source_type,
                    "raw_reference": item.raw_reference or "",
                    "receipt_hash": item.receipt_hash or item.compute_hash(),
                }
            )
    return path


def export_report_json(
    year_month: str,
    receipts: list[ReceiptRecord],
    monthly_summary: dict[CurrencyCode, dict[str, Decimal]],
    budget_alerts: list[BudgetStatus],
    output_path: Path | str,
    summary_text: str | None = None,
) -> Path:
    """Aylık özet, bütçe uyarıları ve fişleri tek bir JSON raporuna yazar."""
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)

    payload = {
        "schema_version": 2,
        "year_month": year_month,
        "summary_text": summary_text,
        "totals_by_currency_and_category": {
            currency: {category: f"{total:.2f}" for category, total in categories.items()}
            for currency, categories in monthly_summary.items()
        },
        "budget_alerts": [
            {
                "category": alert.category,
                "currency": alert.currency,
                "spent": f"{alert.spent:.2f}",
                "monthly_limit": f"{alert.monthly_limit:.2f}",
                "ratio": round(alert.ratio, 4),
                "status": alert.status,
                "message": alert.message,
            }
            for alert in budget_alerts
        ],
        "receipts": [
            {
                "receipt_date": item.receipt_date.isoformat(),
                "merchant": item.merchant,
                "amount": f"{item.amount:.2f}",
                "currency": item.currency,
                "category": item.category,
                "source_type": item.source_type,
                "raw_reference": item.raw_reference,
                "receipt_hash": item.receipt_hash or item.compute_hash(),
            }
            for item in receipts
        ],
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path