from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path
import tempfile

import streamlit as st

from app.config import load_settings
from app.db import FinanceDatabase
from app.exporters import export_receipts_csv, export_report_json
from app.extractors import (
    ExtractionError,
    extract_from_csv,
    extract_from_image,
    extract_from_pdf,
    extract_from_xlsx,
)
from app.llm_fallback import LLMFallbackClient
from app.rules import DeterministicRuleEngine
from app.schemas import BudgetRule, ReceiptRecord

st.set_page_config(page_title="FinLedger OCR", page_icon="🧾", layout="wide")


def _ingest_record(
    record: ReceiptRecord,
    db: FinanceDatabase,
    rules: DeterministicRuleEngine,
    llm: LLMFallbackClient,
    use_llm_fallback: bool,
) -> tuple[str, str]:
    decision = rules.categorize(record)
    if record.category == "uncategorized":
        record.category = decision.category

    if use_llm_fallback and rules.needs_llm_fallback(decision):
        llm_decision = llm.categorize_receipt(record)
        if llm_decision.decided_by == "llm_fallback":
            decision = llm_decision
            record.category = llm_decision.category

    outcome = db.upsert_receipt(record)
    info = f"{record.merchant} ({record.amount:.2f} {record.currency}) -> {record.category} [{decision.decided_by}]"
    return outcome.status, info


def main() -> None:
    settings = load_settings()
    st.title("FinLedger OCR — Kişisel Finans & Fatura Takipçisi")
    st.caption("Deterministik kurallar + opsiyonel LLM fallback + SQLite deduplication")

    db = FinanceDatabase(settings.db_path)
    rules = DeterministicRuleEngine()
    llm = LLMFallbackClient(model=settings.gemini_model)

    with st.sidebar:
        st.header("Ayarlar")
        year_month = st.text_input("Dönem (YYYY-MM)", value=settings.default_month)
        use_llm_fallback = st.checkbox(
            "Belirsiz kayıtlarda LLM fallback kullan",
            value=llm.is_configured,
            help="GEMINI_API_KEY tanımlıysa yalnızca düşük güvenli/kategorisiz fişlerde çalışır.",
        )
        st.divider()
        st.subheader("Bütçe Kuralı Ekle / Güncelle")
        budget_cat = st.text_input("Kategori", value="groceries")
        budget_currency = st.selectbox("Bütçe Para Birimi", ["TRY", "USD", "EUR", "GBP"])
        budget_limit = st.text_input("Aylık Limit", value="5000.00")
        budget_threshold = st.slider("Uyarı Eşiği", min_value=0.5, max_value=1.0, value=0.8, step=0.05)
        if st.button("Bütçe Kuralını Kaydet"):
            try:
                db.set_budget_rule(
                    BudgetRule(
                        category=budget_cat.strip().lower(),
                        monthly_limit=Decimal(budget_limit),
                        currency=budget_currency,
                        alert_threshold=Decimal(str(budget_threshold)),
                    )
                )
                st.success("Bütçe kuralı kaydedildi.")
            except Exception as exc:  # noqa: BLE001
                st.error(f"Kural kaydedilemedi: {exc}")

    upload_tab, manual_tab = st.tabs(["Dosya Yükle (Görsel / PDF / CSV / XLSX)", "Manuel Fiş Ekle"])

    with upload_tab:
        uploaded = st.file_uploader(
            "Makbuz veya tablo dosyası seçin",
            type=["png", "jpg", "jpeg", "webp", "pdf", "csv", "xlsx"],
        )
        if uploaded is not None and st.button("Dosyayı İşle ve Kaydet"):
            suffix = Path(uploaded.name).suffix.lower()
            with tempfile.TemporaryDirectory() as tmp_dir:
                tmp_file = Path(tmp_dir) / uploaded.name
                tmp_file.write_bytes(uploaded.getvalue())
                try:
                    if suffix == ".csv":
                        records = extract_from_csv(tmp_file)
                    elif suffix == ".xlsx":
                        records = extract_from_xlsx(tmp_file)
                    elif suffix == ".pdf":
                        records = [extract_from_pdf(tmp_file)]
                    else:
                        records = [extract_from_image(tmp_file)]

                    inserted = 0
                    duplicates = 0
                    for rec in records:
                        status, msg = _ingest_record(rec, db, rules, llm, use_llm_fallback)
                        if status == "inserted":
                            inserted += 1
                            st.write(f"Eklendi: {msg}")
                        else:
                            duplicates += 1
                            st.warning(f"Yinelenen fiş atlandı: {msg}")
                    st.success(f"Tamamlandı: {inserted} yeni, {duplicates} yinelenen.")
                except ExtractionError as exc:
                    st.error(f"Ayrıştırma hatası: {exc}")

    with manual_tab:
        with st.form("manual_receipt_form"):
            col1, col2, col3 = st.columns(3)
            m_date = col1.date_input("Tarih", value=date.today())
            m_amount = col2.text_input("Tutar", value="250.00")
            m_currency = col3.selectbox("Para Birimi", ["TRY", "USD", "EUR", "GBP"])
            m_merchant = st.text_input("Satıcı / İşyeri", placeholder="Örn: Migros Jet #42")
            submitted = st.form_submit_button("Kaydet")
            if submitted:
                try:
                    rec = ReceiptRecord(
                        receipt_date=m_date,
                        amount=m_amount,
                        currency=m_currency,
                        merchant=m_merchant,
                        source_type="manual",
                    )
                    status, msg = _ingest_record(rec, db, rules, llm, use_llm_fallback)
                    if status == "inserted":
                        st.success(f"Eklendi: {msg}")
                    else:
                        st.warning(f"Yinelenen fiş atlandı: {msg}")
                except Exception as exc:  # noqa: BLE001
                    st.error(f"Doğrulama hatası: {exc}")

    st.divider()
    summary = db.monthly_summary(year_month)
    alerts = db.budget_alerts(year_month, rules)
    receipts = db.list_receipts()

    col_left, col_right = st.columns(2)
    with col_left:
        st.subheader(f"Aylık Kategori Özeti ({year_month})")
        if summary:
            st.caption("Para birimleri ayrı hesaplanır; kur dönüşümü yapılmaz.")
            st.table([
                {"Kategori": category, "Para Birimi": currency, "Toplam": f"{total:.2f}"}
                for currency, categories in summary.items()
                for category, total in categories.items()
            ])
        else:
            st.info("Bu dönem için kayıt bulunamadı.")

    with col_right:
        st.subheader("Bütçe Uyarıları")
        if alerts:
            for alert in alerts:
                if alert.status == "exceeded":
                    st.error(alert.message)
                elif alert.status == "warning":
                    st.warning(alert.message)
                else:
                    st.success(alert.message)
        else:
            st.info("Henüz bütçe kuralı tanımlanmamış.")

    if st.button("Özet Metni Üret"):
        summary_text = llm.summarize_month(
            year_month,
            [
                (f"{category} ({currency})", f"{total:.2f} {currency}")
                for currency, categories in summary.items()
                for category, total in categories.items()
            ],
        )
        st.info(summary_text)

    st.subheader("Kayıtlı Fişler")
    if receipts:
        st.dataframe(
            [
                {
                    "date": r.receipt_date.isoformat(),
                    "merchant": r.merchant,
                    "amount": f"{r.amount:.2f}",
                    "currency": r.currency,
                    "category": r.category,
                    "source": r.source_type,
                    "hash": (r.receipt_hash or "")[:12],
                }
                for r in receipts
            ],
            use_container_width=True,
        )

        exp_col1, exp_col2 = st.columns(2)
        if exp_col1.button("CSV Dışa Aktar"):
            out_csv = export_receipts_csv(receipts, settings.export_dir / f"receipts_{year_month}.csv")
            st.success(f"CSV oluşturuldu: {out_csv}")
        if exp_col2.button("JSON Rapor Dışa Aktar"):
            out_json = export_report_json(
                year_month,
                receipts,
                summary,
                alerts,
                settings.export_dir / f"report_{year_month}.json",
            )
            st.success(f"JSON oluşturuldu: {out_json}")
    else:
        st.info("Henüz kayıtlı fiş yok.")

    db.close()


if __name__ == "__main__":
    main()