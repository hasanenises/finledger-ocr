from __future__ import annotations

import csv
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
import re
from typing import Any

from app.schemas import CurrencyCode, ReceiptRecord


class ExtractionError(RuntimeError):
    """Dosya okuma veya OCR/ayrıştırma sırasında oluşan kontrollü hata."""


_DATE_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\b(\d{4}-\d{2}-\d{2})\b"),
    re.compile(r"\b(\d{2}[./-]\d{2}[./-]\d{4})\b"),
)
_AMOUNT_PATTERN = re.compile(
    r"(?:(TRY|USD|EUR|GBP|TL|₺|\$|€|£)\s*)?(\d{1,3}(?:[.,]\d{3})*(?:[.,]\d{2})|\d+[.,]\d{2})\s*(TRY|USD|EUR|GBP|TL|₺|\$|€|£)?",
    re.IGNORECASE,
)


def _parse_date_token(token: str) -> date | None:
    normalized = token.replace("/", "-").replace(".", "-")
    parts = normalized.split("-")
    if len(parts) != 3:
        return None
    try:
        if len(parts[0]) == 4:
            year, month, day = int(parts[0]), int(parts[1]), int(parts[2])
        else:
            day, month, year = int(parts[0]), int(parts[1]), int(parts[2])
        return date(year, month, day)
    except ValueError:
        return None


def _map_currency(raw: str | None) -> CurrencyCode:
    if not raw:
        return "TRY"
    mapping: dict[str, CurrencyCode] = {
        "TRY": "TRY",
        "TL": "TRY",
        "₺": "TRY",
        "USD": "USD",
        "$": "USD",
        "EUR": "EUR",
        "€": "EUR",
        "GBP": "GBP",
        "£": "GBP",
    }
    return mapping.get(raw.strip().upper(), "TRY")


def parse_receipt_text(
    text: str,
    *,
    source_type: str = "image",
    raw_reference: str | None = None,
    default_date: date | None = None,
) -> ReceiptRecord:
    """OCR veya PDF'ten çıkan ham metinden yapılandırılmış ReceiptRecord üretir."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if not lines:
        raise ExtractionError("Ayrıştırılacak metin boş.")

    found_date: date | None = None
    for line in lines:
        for pattern in _DATE_PATTERNS:
            match = pattern.search(line)
            if match:
                parsed = _parse_date_token(match.group(1))
                if parsed:
                    found_date = parsed
                    break
        if found_date:
            break
    receipt_date = found_date or default_date or date.today()

    best_amount: Decimal | None = None
    best_currency: CurrencyCode = "TRY"
    for line in lines:
        lower = line.lower()
        for match in _AMOUNT_PATTERN.finditer(line):
            prefix_curr, raw_num, suffix_curr = match.groups()
            curr_token = suffix_curr or prefix_curr
            try:
                candidate = ReceiptRecord.parse_amount(raw_num)
            except ValueError:
                continue
            if candidate <= Decimal("0"):
                continue
            # Toplam/genel toplam satırlarına öncelik ver; yoksa en büyük tutarı seç
            is_total_line = any(k in lower for k in ("toplam", "total", "genel", "tutar"))
            if best_amount is None or is_total_line or candidate >= best_amount:
                best_amount = candidate
                best_currency = _map_currency(curr_token)
                if is_total_line:
                    break

    if best_amount is None:
        raise ExtractionError("Metin içinde geçerli bir tutar bulunamadı.")

    merchant = lines[0][:160]
    return ReceiptRecord(
        receipt_date=receipt_date,
        amount=best_amount,
        currency=best_currency,
        merchant=merchant,
        source_type="pdf" if source_type == "pdf" else "image",
        raw_reference=raw_reference,
    )


def extract_from_csv(path: Path | str) -> list[ReceiptRecord]:
    """CSV dosyasından ReceiptRecord listesi okur."""
    file_path = Path(path)
    if not file_path.exists():
        raise ExtractionError(f"CSV dosyası bulunamadı: {file_path}")

    records: list[ReceiptRecord] = []
    with file_path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames:
            raise ExtractionError("CSV başlık satırı eksik.")
        for idx, row in enumerate(reader, start=2):
            merchant = (row.get("merchant") or row.get("satıcı") or "").strip()
            amount_raw = (row.get("amount") or row.get("tutar") or "").strip()
            date_raw = (row.get("date") or row.get("tarih") or "").strip()
            currency_raw = (row.get("currency") or row.get("para_birimi") or "TRY").strip()
            category_raw = (row.get("category") or row.get("kategori") or "uncategorized").strip()

            parsed_date = _parse_date_token(date_raw)
            if not parsed_date:
                raise ExtractionError(f"CSV satır {idx}: geçersiz tarih '{date_raw}'.")
            try:
                records.append(
                    ReceiptRecord(
                        receipt_date=parsed_date,
                        amount=amount_raw,
                        currency=_map_currency(currency_raw),
                        merchant=merchant or "Bilinmeyen İşyeri",
                        category=category_raw or "uncategorized",
                        source_type="csv",
                        raw_reference=f"{file_path.name}#L{idx}",
                    )
                )
            except (ValueError, InvalidOperation) as exc:
                raise ExtractionError(f"CSV satır {idx} doğrulanamadı: {exc}") from exc
    return records


def extract_from_xlsx(path: Path | str) -> list[ReceiptRecord]:
    """Excel (.xlsx) dosyasından ReceiptRecord listesi okur."""
    file_path = Path(path)
    if not file_path.exists():
        raise ExtractionError(f"Excel dosyası bulunamadı: {file_path}")

    try:
        import openpyxl  # type: ignore[import-not-found]
    except ImportError as exc:
        raise ExtractionError("Excel okumak için 'openpyxl' paketi gerekli.") from exc

    workbook = openpyxl.load_workbook(file_path, read_only=True, data_only=True)
    sheet = workbook.active
    rows = list(sheet.iter_rows(values_only=True))
    workbook.close()

    if len(rows) < 2:
        return []

    headers = [str(h or "").strip().lower() for h in rows[0]]
    records: list[ReceiptRecord] = []
    for idx, row in enumerate(rows[1:], start=2):
        data: dict[str, Any] = {headers[i]: row[i] for i in range(min(len(headers), len(row)))}
        date_val = data.get("date") or data.get("tarih")
        amount_val = data.get("amount") or data.get("tutar")
        merchant_val = str(data.get("merchant") or data.get("satıcı") or "Bilinmeyen İşyeri").strip()
        currency_val = str(data.get("currency") or data.get("para_birimi") or "TRY").strip()
        category_val = str(data.get("category") or data.get("kategori") or "uncategorized").strip()

        if isinstance(date_val, date):
            parsed_date = date_val
        else:
            parsed_date = _parse_date_token(str(date_val or ""))
        if not parsed_date:
            raise ExtractionError(f"XLSX satır {idx}: geçersiz tarih '{date_val}'.")

        records.append(
            ReceiptRecord(
                receipt_date=parsed_date,
                amount=str(amount_val if amount_val is not None else ""),
                currency=_map_currency(currency_val),
                merchant=merchant_val,
                category=category_val or "uncategorized",
                source_type="xlsx",
                raw_reference=f"{file_path.name}#L{idx}",
            )
        )
    return records


def extract_from_pdf(path: Path | str) -> ReceiptRecord:
    """PDF dosyasından metin çıkarır ve ReceiptRecord üretir."""
    file_path = Path(path)
    if not file_path.exists():
        raise ExtractionError(f"PDF dosyası bulunamadı: {file_path}")

    try:
        from pypdf import PdfReader  # type: ignore[import-not-found]
    except ImportError as exc:
        raise ExtractionError("PDF okumak için 'pypdf' paketi gerekli.") from exc

    reader = PdfReader(str(file_path))
    text = "\n".join(page.extract_text() or "" for page in reader.pages)
    return parse_receipt_text(text, source_type="pdf", raw_reference=file_path.name)


def extract_from_image(path: Path | str) -> ReceiptRecord:
    """Sistem binary gerektirmeyen RapidOCR (ONNX) ile görselden metin çıkarır."""
    file_path = Path(path)
    if not file_path.exists():
        raise ExtractionError(f"Görsel dosyası bulunamadı: {file_path}")

    try:
        from rapidocr_onnxruntime import RapidOCR  # type: ignore[import-not-found]
    except ImportError as exc:
        raise ExtractionError(
            "Görsel OCR için 'rapidocr-onnxruntime' paketi gerekli."
        ) from exc

    engine = RapidOCR()
    result, _ = engine(str(file_path))
    if not result:
        raise ExtractionError("OCR görselden metin çıkaramadı.")

    lines = [item[1] for item in result if len(item) >= 2 and item[1]]
    return parse_receipt_text("\n".join(lines), source_type="image", raw_reference=file_path.name)