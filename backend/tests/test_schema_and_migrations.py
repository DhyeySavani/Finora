from datetime import date
from decimal import Decimal

from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.base import Base
from app.db.session import engine
import app.models  # noqa: F401
from app.models import CashFlowEntry, Customer, FXRate, Invoice, TradeDocument


def test_alembic_head_and_no_schema_drift() -> None:
    """Verify PostgreSQL matches SQLAlchemy metadata with zero pending Alembic diffs."""
    with engine.connect() as conn:
        version = conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
        assert version == "ab8c67489c82"

        mc = MigrationContext.configure(conn)
        diffs = compare_metadata(mc, Base.metadata)
        assert diffs == [], f"Unexpected schema drift between DB and models: {diffs}"


def test_expected_tables_columns_types_and_indexes_exist() -> None:
    """Verify tables, NUMERIC money types, timezone-aware timestamps, FKs, and indexes."""
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    expected_tables = {
        "alembic_version",
        "customers",
        "invoices",
        "fx_rates",
        "fx_exposures",
        "cash_flow_entries",
        "trade_documents",
        "document_chunks",
        "financial_alerts",
        "conversations",
        "conversation_messages",
    }
    assert expected_tables.issubset(tables)

    # Monetary and FX rate columns must use NUMERIC, never floating-point types.
    invoice_cols = {c["name"]: c for c in inspector.get_columns("invoices")}
    assert "NUMERIC" in str(invoice_cols["amount"]["type"]).upper()
    assert "NUMERIC" in str(invoice_cols["inr_equivalent_snapshot"]["type"]).upper()
    assert getattr(invoice_cols["created_at"]["type"], "timezone", False) is True
    assert getattr(invoice_cols["updated_at"]["type"], "timezone", False) is True

    fx_rate_cols = {c["name"]: c for c in inspector.get_columns("fx_rates")}
    assert "NUMERIC" in str(fx_rate_cols["rate"]["type"]).upper()

    cash_cols = {c["name"]: c for c in inspector.get_columns("cash_flow_entries")}
    for col_name in ("opening_balance", "inflows", "outflows"):
        assert "NUMERIC" in str(cash_cols[col_name]["type"]).upper()

    # Foreign keys & composite indexes
    invoice_fks = inspector.get_foreign_keys("invoices")
    assert any(fk["referred_table"] == "customers" for fk in invoice_fks)

    doc_fks = {fk["referred_table"] for fk in inspector.get_foreign_keys("trade_documents")}
    assert {"customers", "invoices"}.issubset(doc_fks)

    alert_fks = {fk["referred_table"] for fk in inspector.get_foreign_keys("financial_alerts")}
    assert {"invoices", "trade_documents"}.issubset(alert_fks)

    invoice_indexes = {idx["name"] for idx in inspector.get_indexes("invoices")}
    assert {"ix_invoices_status_due_date", "ix_invoices_customer_status"}.issubset(
        invoice_indexes
    )


def test_database_check_constraints_reject_invalid_financial_data(db_session: Session) -> None:
    """Verify PostgreSQL CHECK constraints enforce valid amounts, dates, currencies, and statuses."""
    customer = Customer(
        name="Constraint Test Corp",
        country="United States",
        contact_email="billing@constrainttest.example",
        default_currency="USD",
        payment_terms="Net 30",
    )
    db_session.add(customer)
    db_session.flush()

    # Negative invoice amount rejected
    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            db_session.add(
                Invoice(
                    external_id="inv-test-neg",
                    invoice_number="INV-TEST-NEG",
                    customer_id=customer.id,
                    currency="USD",
                    amount=Decimal("-100.00"),
                    inr_equivalent_snapshot=Decimal("0.00"),
                    issue_date=date(2026, 10, 1),
                    due_date=date(2026, 10, 31),
                    status="Upcoming",
                    payment_terms="Net 30",
                    description="Invalid negative amount",
                    shipping_reference="EXP-TEST-1",
                )
            )
            db_session.flush()

    # due_date < issue_date rejected
    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            db_session.add(
                Invoice(
                    external_id="inv-test-date",
                    invoice_number="INV-TEST-DATE",
                    customer_id=customer.id,
                    currency="USD",
                    amount=Decimal("100.00"),
                    inr_equivalent_snapshot=Decimal("8500.00"),
                    issue_date=date(2026, 10, 15),
                    due_date=date(2026, 10, 1),
                    status="Upcoming",
                    payment_terms="Net 30",
                    description="Invalid due date",
                    shipping_reference="EXP-TEST-2",
                )
            )
            db_session.flush()

    # Invalid invoice status rejected
    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            db_session.add(
                Invoice(
                    external_id="inv-test-status",
                    invoice_number="INV-TEST-STATUS",
                    customer_id=customer.id,
                    currency="USD",
                    amount=Decimal("100.00"),
                    inr_equivalent_snapshot=Decimal("8500.00"),
                    issue_date=date(2026, 10, 1),
                    due_date=date(2026, 10, 31),
                    status="Cancelled",
                    payment_terms="Net 30",
                    description="Invalid status",
                    shipping_reference="EXP-TEST-3",
                )
            )
            db_session.flush()

    # Same base and quote currency in FXRate rejected
    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            db_session.add(
                FXRate(
                    base_currency="USD",
                    quote_currency="USD",
                    rate=Decimal("1.000000"),
                    effective_date=date(2026, 10, 26),
                    source="test",
                    is_illustrative=True,
                )
            )
            db_session.flush()

    # Non-INR currency in CashFlowEntry rejected
    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            db_session.add(
                CashFlowEntry(
                    month_code="m-bad",
                    period_start=date(2028, 1, 1),
                    label="Bad Currency",
                    short_label="Jan 2028",
                    currency="USD",
                    opening_balance=Decimal("1000.00"),
                    inflows=Decimal("500.00"),
                    outflows=Decimal("200.00"),
                )
            )
            db_session.flush()

    # Invalid trade document status rejected
    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            db_session.add(
                TradeDocument(
                    external_id="doc-test-bad",
                    customer_id=customer.id,
                    invoice_id=None,
                    name="Bad Doc",
                    doc_type="Customs",
                    shipment_ref="EXP-BAD",
                    origin_port="INMUN",
                    destination_port="DEHAM",
                    status="Archived",
                    last_updated=date(2026, 10, 26),
                    deadline_date=date(2026, 10, 30),
                    issuing_authority="Test Authority",
                    notes="Invalid status test",
                )
            )
            db_session.flush()
