from datetime import date
from decimal import Decimal

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.main import create_app
from app.services.finance import format_lakhs
from app.models import (
    CashFlowEntry,
    Customer,
    FXExposure,
    FXRate,
    FinancialAlert,
    Invoice,
    TradeDocument,
)


@pytest.fixture
def api_client(db_session: Session) -> TestClient:
    """FastAPI TestClient backed by savepoint-isolated live PostgreSQL session."""
    app = create_app()
    app.dependency_overrides[get_db] = lambda: db_session
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def test_overview_endpoint_returns_db_metrics_and_explicit_fx_provenance(
    api_client: TestClient,
) -> None:
    """GET /api/v1/overview returns accurate counts, unmixed & converted currency totals, and FX snapshots."""
    resp = api_client.get("/api/v1/overview?fx_as_of_date=2026-10-26&reference_date=2026-10-26")
    assert resp.status_code == 200
    data = resp.json()

    assert data["is_simulated_data"] is True
    assert data["total_invoices"] == 11
    assert data["outstanding_invoice_count"] == 9
    assert data["paid_invoice_count"] == 2
    assert data["overdue_invoice_count"] == 3
    assert data["due_soon_invoice_count"] == 1
    assert data["upcoming_invoice_count"] == 5
    assert data["status_distribution"] == {
        "Overdue": 3,
        "Due soon": 1,
        "Upcoming": 5,
        "Paid": 2,
    }

    by_curr = {b["currency"]: b for b in data["outstanding_by_currency"]}
    assert by_curr["USD"]["total_amount"] == "94600.00"
    assert by_curr["USD"]["rate_used"] == "85.000000"
    assert by_curr["EUR"]["total_amount"] == "14900.00"
    assert by_curr["EUR"]["rate_used"] == "99.000000"
    assert by_curr["GBP"]["total_amount"] == "4800.00"
    assert by_curr["GBP"]["rate_used"] == "113.000000"

    converted = data["converted_outstanding"]
    assert converted["target_currency"] == "INR"
    assert converted["total_amount"] == "10058500.00"
    assert converted["total_amount_lakhs"] == "100.59"
    assert converted["conversion_date"] == "2026-10-26"
    assert converted["is_illustrative"] is True

    assert data["converted_overdue"]["total_amount"] == "1581000.00"  # $18,600 * 85
    assert data["converted_overdue"]["total_amount_lakhs"] == "15.81"
    assert data["cash_flow_opening_balance"] == "2480000.00"
    assert data["cash_flow_opening_balance_lakhs"] == "24.8"
    assert data["top_overdue_invoice"]["invoice_number"] == "INV-2026-082"
    assert len(data["recent_invoices"]) == 5
    assert len(data["fx_exposures"]) == 3


def test_overview_matches_invoices_api_and_reflects_status_updates(
    api_client: TestClient,
    db_session: Session,
) -> None:
    """Overview counts stay consistent with /api/v1/invoices and update immediately on PATCH."""
    inv_resp = api_client.get("/api/v1/invoices")
    ov_before = api_client.get("/api/v1/overview").json()
    assert inv_resp.status_code == 200
    inv_data = inv_resp.json()

    assert ov_before["total_invoices"] == inv_data["total"]
    assert ov_before["status_distribution"] == inv_data["status_counts"]

    northstar = db_session.scalar(select(Invoice).where(Invoice.external_id == "inv-1"))
    assert northstar is not None

    patch_resp = api_client.patch(
        f"/api/v1/invoices/{northstar.id}/status",
        json={"status": "Paid", "authorized_demo_action": True},
    )
    assert patch_resp.status_code == 200

    ov_after = api_client.get("/api/v1/overview").json()
    assert ov_after["paid_invoice_count"] == 3
    assert ov_after["overdue_invoice_count"] == 2
    assert ov_after["outstanding_invoice_count"] == 8
    # 10,058,500 - (12,400 * 85 = 1,054,000) = 9,004,500.00
    assert ov_after["converted_outstanding"]["total_amount"] == "9004500.00"


def test_overview_rejects_conversion_when_fx_rate_missing(
    api_client: TestClient,
    db_session: Session,
) -> None:
    """Missing FX rate returns HTTP 422 instead of silently combining currencies."""
    db_session.execute(delete(FXRate).where(FXRate.base_currency == "GBP"))
    db_session.flush()

    resp = api_client.get("/api/v1/overview")
    assert resp.status_code == 422
    assert "GBP/INR" in resp.json()["detail"]


def test_cash_flow_endpoint_periods_date_boundaries_and_validation(
    api_client: TestClient,
) -> None:
    """GET /api/v1/cash-flow supports 3/6-month slices, date boundaries, and validates params."""
    six_resp = api_client.get("/api/v1/cash-flow?months=6")
    assert six_resp.status_code == 200
    six_data = six_resp.json()

    assert six_data["currency"] == "INR"
    assert six_data["is_simulated_forecast"] is True
    assert six_data["opening_balance"] == "2480000.00"
    assert six_data["total_inflows"] == "13500000.00"
    assert six_data["total_outflows"] == "11000000.00"
    assert six_data["total_net_change"] == "2500000.00"
    assert six_data["closing_balance"] == "4980000.00"
    assert six_data["closing_balance_lakhs"] == "49.8"
    assert six_data["deficit_months"] == ["Jan 2027"]
    assert len(six_data["months"]) == 6
    assert six_data["months"][2]["is_deficit"] is True
    assert six_data["months"][2]["net_change_lakhs"] == "-1.0"

    three_resp = api_client.get("/api/v1/cash-flow?months=3")
    assert three_resp.status_code == 200
    three_data = three_resp.json()
    assert len(three_data["months"]) == 3
    assert three_data["closing_balance"] == "3180000.00"
    assert three_data["closing_balance_lakhs"] == "31.8"

    window_resp = api_client.get(
        "/api/v1/cash-flow?start_date=2027-01-01&end_date=2027-02-01"
    )
    assert window_resp.status_code == 200
    window_data = window_resp.json()
    assert [m["month_code"] for m in window_data["months"]] == ["m3", "m4"]
    assert Decimal(window_data["total_inflows"]) == Decimal("4400000.00")

    assert api_client.get("/api/v1/cash-flow?months=0").status_code == 422
    assert api_client.get("/api/v1/cash-flow?months=99").status_code == 422
    assert (
        api_client.get(
            "/api/v1/cash-flow?start_date=2027-03-01&end_date=2027-01-01"
        ).status_code
        == 422
    )


def test_overview_and_cash_flow_handle_empty_datasets_cleanly(
    api_client: TestClient,
    db_session: Session,
) -> None:
    """Empty tables return deterministic zeroed responses with HTTP 200."""
    db_session.execute(delete(FinancialAlert))
    db_session.execute(delete(TradeDocument))
    db_session.execute(delete(Invoice))
    db_session.execute(delete(Customer))
    db_session.execute(delete(FXExposure))
    db_session.execute(delete(CashFlowEntry))
    db_session.flush()

    ov_resp = api_client.get("/api/v1/overview")
    assert ov_resp.status_code == 200
    ov = ov_resp.json()
    assert ov["total_invoices"] == 0
    assert ov["outstanding_invoice_count"] == 0
    assert ov["converted_outstanding"]["total_amount"] == "0.00"
    assert ov["top_overdue_invoice"] is None
    assert ov["recent_invoices"] == []

    cf_resp = api_client.get("/api/v1/cash-flow")
    assert cf_resp.status_code == 200
    cf = cf_resp.json()
    assert cf["opening_balance"] == "0.00"
    assert cf["closing_balance"] == "0.00"
    assert cf["months"] == []


def test_format_lakhs_round_half_up_regression() -> None:
    """Verify exact ROUND_HALF_UP lakh formatting without JS float rounding drift."""
    assert format_lakhs(Decimal("10058500.00"), places=2) == "100.59"
    assert format_lakhs(Decimal("10058499.99"), places=2) == "100.58"
    assert format_lakhs(Decimal("2480000.00"), places=1) == "24.8"
