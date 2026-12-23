from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path
import sqlite3
from typing import Literal

from app.rules import BudgetStatus, DeterministicRuleEngine
from app.schemas import BudgetRule, CurrencyCode, ReceiptRecord

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS receipts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    receipt_date TEXT NOT NULL,
    amount_cents INTEGER NOT NULL,
    currency TEXT NOT NULL,
    merchant TEXT NOT NULL,
    category TEXT NOT NULL,
    source_type TEXT NOT NULL,
    raw_reference TEXT,
    receipt_hash TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_receipts_date ON receipts (receipt_date);
CREATE INDEX IF NOT EXISTS idx_receipts_category ON receipts (category);

CREATE TABLE IF NOT EXISTS budget_rules (
    category TEXT NOT NULL,
    monthly_limit_cents INTEGER NOT NULL,
    currency TEXT NOT NULL,
    alert_threshold TEXT NOT NULL,
    PRIMARY KEY (category, currency)
);
"""


@dataclass(frozen=True)
class InsertOutcome:
    status: Literal["inserted", "duplicate"]
    receipt_hash: str


def _to_cents(amount: Decimal) -> int:
    return int((amount * Decimal("100")).quantize(Decimal("1")))


def _from_cents(cents: int) -> Decimal:
    return Decimal(cents) / Decimal("100")


class FinanceDatabase:
    """SQLite kalıcı veri ve hash tabanlı yinelenen fiş koruması."""

    def __init__(self, db_path: Path | str = Path("finledger.db")) -> None:
        self.db_path = Path(db_path)
        if self.db_path != Path(":memory:"):
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self.db_path))
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        self._conn.executescript(SCHEMA_SQL)
        # Upgrade existing databases atomically: old releases keyed budgets by
        # category only. Serialize the schema check to avoid concurrent upgrades.
        with self._conn:
            self._conn.execute("BEGIN IMMEDIATE")
            columns = self._conn.execute("PRAGMA table_info(budget_rules)").fetchall()
            primary_key = {column["name"] for column in columns if column["pk"]}
            if primary_key == {"category"}:
                self._conn.execute("ALTER TABLE budget_rules RENAME TO budget_rules_legacy")
                self._conn.execute(
                    """CREATE TABLE budget_rules (
                        category TEXT NOT NULL,
                        monthly_limit_cents INTEGER NOT NULL,
                        currency TEXT NOT NULL,
                        alert_threshold TEXT NOT NULL,
                        PRIMARY KEY (category, currency)
                    )"""
                )
                self._conn.execute(
                    """INSERT INTO budget_rules
                       (category, monthly_limit_cents, currency, alert_threshold)
                       SELECT category, monthly_limit_cents, currency, alert_threshold
                       FROM budget_rules_legacy"""
                )
                self._conn.execute("DROP TABLE budget_rules_legacy")

    def close(self) -> None:
        self._conn.close()

    def upsert_receipt(self, receipt: ReceiptRecord) -> InsertOutcome:
        receipt_hash = receipt.receipt_hash or receipt.compute_hash()
        try:
            with self._conn:
                self._conn.execute(
                    """
                    INSERT INTO receipts (
                        receipt_date, amount_cents, currency, merchant,
                        category, source_type, raw_reference, receipt_hash
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        receipt.receipt_date.isoformat(),
                        _to_cents(receipt.amount),
                        receipt.currency,
                        receipt.merchant,
                        receipt.category,
                        receipt.source_type,
                        receipt.raw_reference,
                        receipt_hash,
                    ),
                )
            return InsertOutcome(status="inserted", receipt_hash=receipt_hash)
        except sqlite3.IntegrityError:
            return InsertOutcome(status="duplicate", receipt_hash=receipt_hash)

    def update_category(self, receipt_hash: str, category: str) -> None:
        with self._conn:
            self._conn.execute(
                "UPDATE receipts SET category = ? WHERE receipt_hash = ?",
                (category, receipt_hash),
            )

    def list_receipts(self) -> list[ReceiptRecord]:
        rows = self._conn.execute(
            """
            SELECT receipt_date, amount_cents, currency, merchant,
                   category, source_type, raw_reference, receipt_hash
            FROM receipts
            ORDER BY receipt_date DESC, id DESC
            """
        ).fetchall()
        return [
            ReceiptRecord(
                receipt_date=date.fromisoformat(row["receipt_date"]),
                amount=_from_cents(row["amount_cents"]),
                currency=row["currency"],
                merchant=row["merchant"],
                category=row["category"],
                source_type=row["source_type"],
                raw_reference=row["raw_reference"],
                receipt_hash=row["receipt_hash"],
            )
            for row in rows
        ]

    def set_budget_rule(self, rule: BudgetRule) -> None:
        with self._conn:
            self._conn.execute(
                """
                INSERT INTO budget_rules (category, monthly_limit_cents, currency, alert_threshold)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(category, currency) DO UPDATE SET
                    monthly_limit_cents = excluded.monthly_limit_cents,
                    alert_threshold = excluded.alert_threshold
                """,
                (
                    rule.category,
                    _to_cents(rule.monthly_limit),
                    rule.currency,
                    str(rule.alert_threshold),
                ),
            )

    def monthly_summary(self, year_month: str) -> dict[CurrencyCode, dict[str, Decimal]]:
        """Return monthly category totals grouped by currency, without FX conversion."""
        rows = self._conn.execute(
            """
            SELECT currency, category, COALESCE(SUM(amount_cents), 0) AS total_cents
            FROM receipts
            WHERE substr(receipt_date, 1, 7) = ?
            GROUP BY currency, category
            ORDER BY currency, total_cents DESC, category
            """,
            (year_month,),
        ).fetchall()
        summary: dict[CurrencyCode, dict[str, Decimal]] = {}
        for row in rows:
            summary.setdefault(row["currency"], {})[row["category"]] = _from_cents(
                int(row["total_cents"])
            )
        return summary

    def budget_alerts(
        self,
        year_month: str,
        engine: DeterministicRuleEngine | None = None,
    ) -> list[BudgetStatus]:
        rule_engine = engine or DeterministicRuleEngine()
        spent_by_currency = self.monthly_summary(year_month)
        rules = self._conn.execute(
            "SELECT category, monthly_limit_cents, currency, alert_threshold "
            "FROM budget_rules ORDER BY currency, category"
        ).fetchall()

        alerts: list[BudgetStatus] = []
        for row in rules:
            rule = BudgetRule(
                category=row["category"],
                monthly_limit=_from_cents(int(row["monthly_limit_cents"])),
                currency=row["currency"],
                alert_threshold=Decimal(row["alert_threshold"]),
            )
            spent = spent_by_currency.get(rule.currency, {}).get(
                rule.category, Decimal("0.00")
            )
            alerts.append(rule_engine.evaluate_budget(rule.category, spent, rule))
        return alerts