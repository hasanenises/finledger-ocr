from datetime import date
from decimal import Decimal
from pathlib import Path

from app.extractors import extract_from_csv, parse_receipt_text


def test_parse_receipt_text_prefers_total_line() -> None:
    sample = """
    Migros Jet #12
    Tarih: 18.12.2026
    Ara Toplam: 200,00 TL
    GENEL TOPLAM: 245,50 TL
    """
    record = parse_receipt_text(sample, source_type="image", raw_reference="sample.png")

    assert record.merchant == "Migros Jet #12"
    assert record.receipt_date == date(2026, 12, 18)
    assert record.amount == Decimal("245.50")
    assert record.currency == "TRY"


def test_extract_from_csv(tmp_path: Path) -> None:
    csv_file = tmp_path / "receipts.csv"
    csv_file.write_text(
        "date,merchant,amount,currency,category\n"
        '2026-12-10,Shell İstasyon,"1.150,00",TRY,transport\n',
        encoding="utf-8",
    )

    records = extract_from_csv(csv_file)
    assert len(records) == 1
    assert records[0].merchant == "Shell İstasyon"
    assert records[0].amount == Decimal("1150.00")
    assert records[0].source_type == "csv"