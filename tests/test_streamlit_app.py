from datetime import date
import json
from pathlib import Path

from streamlit.testing.v1 import AppTest


def test_manual_receipts_and_budget_show_currency_separately(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("FINLEDGER_DB_PATH", str(tmp_path / "ledger.db"))
    monkeypatch.setenv("FINLEDGER_EXPORT_DIR", str(tmp_path / "exports"))
    monkeypatch.setenv("FINLEDGER_DEFAULT_MONTH", "2026-12")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    app = AppTest.from_file(str(Path(__file__).parents[1] / "app" / "streamlit_app.py")).run()
    assert not app.exception

    def set_widget(widgets, label, value):
        next(widget for widget in widgets if widget.label == label).set_value(value)

    def click(label):
        next(button for button in app.button if button.label == label).click()
        app.run()
        assert not app.exception

    for currency, amount in [("TRY", "100.00"), ("USD", "20.00")]:
        set_widget(app.date_input, "Tarih", date(2026, 12, 5))
        set_widget(app.text_input, "Tutar", amount)
        set_widget(app.text_input, "Satıcı / İşyeri", "Migros")
        set_widget(app.selectbox, "Para Birimi", currency)
        click("Kaydet")

    table_rows = app.table[0].value.to_dict("records")
    assert {"Kategori": "groceries", "Para Birimi": "TRY", "Toplam": "100.00"} in table_rows
    assert {"Kategori": "groceries", "Para Birimi": "USD", "Toplam": "20.00"} in table_rows

    set_widget(app.selectbox, "Bütçe Para Birimi", "USD")
    set_widget(app.text_input, "Aylık Limit", "15.00")
    click("Bütçe Kuralını Kaydet")
    assert any("20.00 / 15.00 USD" in message.value for message in app.error)
    click("JSON Rapor Dışa Aktar")
    report = json.loads((tmp_path / "exports" / "report_2026-12.json").read_text())
    assert report["totals_by_currency_and_category"] == {
        "TRY": {"groceries": "100.00"},
        "USD": {"groceries": "20.00"},
    }
    assert report["budget_alerts"][0]["currency"] == "USD"
    click("Özet Metni Üret")
    assert any("100.00 TRY" in message.value and "20.00 USD" in message.value for message in app.info)
