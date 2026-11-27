from datetime import date, datetime, timezone
from decimal import Decimal

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.seed import seed_database
from app.models import (
    CashFlowEntry,
    Customer,
    FXExposure,
    FXRate,
    FinancialAlert,
    Invoice,
    TradeDocument,
)
from app.services.finance import (
    MissingFXRateError,
    get_cash_flow_summary,
    get_currency_wise_outstanding,
    get_outstanding_totals_converted,
    get_overdue_invoices,
    get_overdue_totals_by_currency,
    list_invoices,
)


def test_seeded_record_counts_match_finora_dataset(db_session: Session) -> None:
    """Verify baseline Finora dataset counts across all tables."""
    assert db_session.scalar(select(func.count()).select_from(Customer)) == 11
    assert db_session.scalar(select(func.count()).select_from(Invoice)) == 11
    assert db_session.scalar(select(func.count()).select_from(FXRate)) == 3
    assert db_session.scalar(select(func.count()).select_from(FXExposure)) == 3
    assert db_session.scalar(select(func.count()).select_from(CashFlowEntry)) == 6
    assert (
        db_session.scalar(
            select(func.count())
            .select_from(TradeDocument)
            .where(TradeDocument.external_id.like("doc-%"))
        )
        == 7
    )
    assert db_session.scalar(select(func.count()).select_from(FinancialAlert)) == 3


def test_seed_is_idempotent_and_preserves_user_edits(db_session: Session) -> None:
    """Re-running seed inserts zero duplicates and does not overwrite modified rows."""
    northstar_inv = db_session.scalar(
        select(Invoice).where(Invoice.external_id == "inv-1")
    )
    assert northstar_inv is not None
    assert northstar_inv.status == "Overdue"

    # Simulate a user marking INV-2026-089 as Paid before re-running seed
    northstar_inv.status = "Paid"
    northstar_inv.paid_at = datetime(2026, 10, 27, 9, 30, tzinfo=timezone.utc)
    db_session.flush()

    second_run = seed_database(db_session)
    for counts in second_run.values():
        assert counts["inserted"] == 0

    db_session.expire_all()
    refreshed = db_session.scalar(select(Invoice).where(Invoice.external_id == "inv-1"))
    assert refreshed is not None
    assert refreshed.status == "Paid"
    assert db_session.scalar(select(func.count()).select_from(Invoice)) == 11


def test_invoice_filtering_by_status_customer_currency_and_date(db_session: Session) -> None:
    """Verify DB-backed invoice filtering across all supported criteria."""
    overdue = list_invoices(db_session, status="Overdue")
    assert [inv.invoice_number for inv in overdue] == [
        "INV-2026-082",
        "INV-2026-085",
        "INV-2026-089",
    ]

    alpine = list_invoices(db_session, customer_name="alpine")
    assert len(alpine) == 1
    assert alpine[0].invoice_number == "INV-2026-091"
    assert alpine[0].currency == "EUR"

    gbp_invoices = list_invoices(db_session, currency="GBP")
    assert len(gbp_invoices) == 2

    oct_window = list_invoices(
        db_session,
        due_after=date(2026, 10, 15),
        due_before=date(2026, 10, 28),
    )
    assert {inv.invoice_number for inv in oct_window} == {
        "INV-2026-085",
        "INV-2026-089",
        "INV-2026-091",
    }


def test_currency_wise_outstanding_and_explicit_fx_conversion(db_session: Session) -> None:
    """Verify unmixed currency totals and explicit FX rate + date conversion."""
    by_currency = get_currency_wise_outstanding(db_session)
    assert set(by_currency.keys()) == {"USD", "EUR", "GBP"}
    assert by_currency["USD"].invoice_count == 6
    assert by_currency["USD"].total_amount == Decimal("94600.00")
    assert by_currency["EUR"].invoice_count == 2
    assert by_currency["EUR"].total_amount == Decimal("14900.00")
    assert by_currency["GBP"].invoice_count == 1
    assert by_currency["GBP"].total_amount == Decimal("4800.00")

    converted = get_outstanding_totals_converted(
        db_session,
        target_currency="INR",
        as_of_date=date(2026, 10, 26),
    )
    # 94600*85 (8,041,000) + 14900*99 (1,475,100) + 4800*113 (542,400) = 10,058,500.00
    assert converted.target_currency == "INR"
    assert converted.total_amount == Decimal("10058500.00")
    assert all(b.rate_effective_date == date(2026, 10, 26) for b in converted.breakdown)

    # Never combine currencies without an explicit FX rate in the database
    with pytest.raises(MissingFXRateError):
        get_outstanding_totals_converted(
            db_session,
            target_currency="JPY",
            as_of_date=date(2026, 10, 26),
        )


def test_overdue_identification_and_edge_cases(db_session: Session) -> None:
    """Verify overdue calculations with and without reference_date."""
    status_only = get_overdue_invoices(db_session)
    assert len(status_only) == 3

    overdue_by_curr = get_overdue_totals_by_currency(db_session)
    assert list(overdue_by_curr.keys()) == ["USD"]
    assert overdue_by_curr["USD"].total_amount == Decimal("18600.00")

    # On 2026-10-30, Alpine Imports (due 2026-10-28, Due soon) is also past due,
    # while Paid invoices remain excluded.
    as_of_oct30 = get_overdue_invoices(db_session, reference_date=date(2026, 10, 30))
    numbers = {item.invoice.invoice_number: item.days_overdue for item in as_of_oct30}
    assert numbers == {
        "INV-2026-082": 18,
        "INV-2026-085": 15,
        "INV-2026-089": 12,
        "INV-2026-091": 2,
    }


def test_cash_flow_aggregation_from_database(db_session: Session) -> None:
    """Verify deterministic cumulative cash-flow totals and deficit detection."""
    six_month = get_cash_flow_summary(db_session)
    assert six_month.currency == "INR"
    assert six_month.opening_balance == Decimal("2480000.00")
    assert six_month.total_inflows == Decimal("13500000.00")
    assert six_month.total_outflows == Decimal("11000000.00")
    assert six_month.total_net_change == Decimal("2500000.00")
    assert six_month.closing_balance == Decimal("4980000.00")
    assert six_month.deficit_months == ["Jan 2027"]
    assert six_month.months[2].net_change == Decimal("-100000.00")
    assert six_month.months[2].closing_balance == Decimal("3180000.00")

    three_month = get_cash_flow_summary(db_session, months=3)
    assert len(three_month.months) == 3
    assert three_month.total_inflows == Decimal("5900000.00")
    assert three_month.total_outflows == Decimal("5200000.00")
    assert three_month.closing_balance == Decimal("3180000.00")


def test_monetary_decimal_precision_roundtrip(db_session: Session) -> None:
    """Verify exact Decimal persistence and ROUND_HALF_UP FX conversion without float drift."""
    customer = db_session.scalar(select(Customer).limit(1))
    assert customer is not None

    fractional_inv = Invoice(
        external_id="inv-precision-test",
        invoice_number="INV-PRECISION-001",
        customer_id=customer.id,
        currency="GBP",
        amount=Decimal("1234.57"),
        inr_equivalent_snapshot=Decimal("139506.41"),
        issue_date=date(2026, 10, 26),
        due_date=date(2026, 11, 25),
        status="Upcoming",
        payment_terms="Net 30",
        description="Decimal precision check",
        shipping_reference="EXP-PREC-01",
    )
    fractional_rate = FXRate(
        base_currency="GBP",
        quote_currency="INR",
        rate=Decimal("113.456789"),
        effective_date=date(2026, 10, 27),
        source="precision_test",
        is_illustrative=True,
    )
    db_session.add_all([fractional_inv, fractional_rate])
    db_session.flush()

    converted = get_outstanding_totals_converted(
        db_session,
        target_currency="INR",
        as_of_date=date(2026, 10, 27),
    )
    gbp_bucket = next(b for b in converted.breakdown if b.currency == "GBP")
    # 4800.00 + 1234.57 = 6034.57; 6034.57 * 113.456789 = 684662.93519573 -> 684662.94
    assert gbp_bucket.original_amount == Decimal("6034.57")
    assert gbp_bucket.rate_used == Decimal("113.456789")
    assert gbp_bucket.converted_amount == Decimal("684662.94")
