from datetime import date
from decimal import Decimal
import uuid

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.main import create_app
from app.models import Invoice


@pytest.fixture
def api_client(db_session: Session) -> TestClient:
    """FastAPI TestClient backed by the live PostgreSQL test session."""
    app = create_app()
    app.dependency_overrides[get_db] = lambda: db_session
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def test_list_invoices_returns_seeded_records_and_decimal_strings(api_client: TestClient) -> None:
    """GET /api/v1/invoices returns seeded PostgreSQL rows with exact decimal strings."""
    response = api_client.get("/api/v1/invoices?reference_date=2026-10-26")
    assert response.status_code == 200
    payload = response.json()

    assert payload["total"] == 11
    assert payload["limit"] == 50
    assert payload["offset"] == 0
    assert payload["status_counts"] == {
        "Overdue": 3,
        "Due soon": 1,
        "Upcoming": 5,
        "Paid": 2,
    }
    assert len(payload["items"]) == 11

    first = payload["items"][0]
    assert first["invoice_number"] == "INV-2026-071"
    assert first["status"] == "Paid"
    assert first["is_past_due"] is False
    assert first["is_overdue"] is False
    assert isinstance(first["amount"], str)
    assert first["amount"] == "3200.00"
    assert first["customer"]["name"] == "Cambridge Mills"


def test_list_invoices_distinguishes_stored_status_from_date_overdue(api_client: TestClient) -> None:
    """Invoices with status='Due soon' report is_past_due/is_overdue when reference_date > due_date."""
    # On 2026-10-26, INV-2026-091 (due 2026-10-28) is Due soon and NOT past due.
    before_due = api_client.get("/api/v1/invoices?customer=Alpine&reference_date=2026-10-26")
    assert before_due.status_code == 200
    inv_before = before_due.json()["items"][0]
    assert inv_before["status"] == "Due soon"
    assert inv_before["is_past_due"] is False
    assert inv_before["is_overdue"] is False
    assert inv_before["days_past_due"] == 0

    # On 2026-10-30, stored status remains 'Due soon' while date-derived overdue flags become True.
    after_due = api_client.get("/api/v1/invoices?customer=Alpine&reference_date=2026-10-30")
    assert after_due.status_code == 200
    inv_after = after_due.json()["items"][0]
    assert inv_after["status"] == "Due soon"
    assert inv_after["is_past_due"] is True
    assert inv_after["is_overdue"] is True
    assert inv_after["days_past_due"] == 2


def test_list_invoices_filtering_search_sorting_and_pagination(api_client: TestClient) -> None:
    """Verify status, customer, currency, search, sort_by/sort_order, and pagination."""
    overdue_resp = api_client.get("/api/v1/invoices?status=Overdue&sort_by=amount&sort_order=desc")
    assert overdue_resp.status_code == 200
    overdue_items = overdue_resp.json()["items"]
    assert [i["invoice_number"] for i in overdue_items] == [
        "INV-2026-089",
        "INV-2026-082",
        "INV-2026-085",
    ]
    assert [Decimal(i["amount"]) for i in overdue_items] == [
        Decimal("12400.00"),
        Decimal("3800.00"),
        Decimal("2400.00"),
    ]

    search_resp = api_client.get("/api/v1/invoices?search=INV-2026-094")
    assert search_resp.status_code == 200
    assert search_resp.json()["total"] == 1
    assert search_resp.json()["items"][0]["customer"]["name"] == "Pacific Home Co"

    eur_resp = api_client.get("/api/v1/invoices?currency=EUR&sort_by=customer&sort_order=asc")
    assert eur_resp.status_code == 200
    assert [i["customer"]["name"] for i in eur_resp.json()["items"]] == [
        "Alpine Imports",
        "Lyon Deco SA",
        "Nova Living",
    ]

    page1 = api_client.get("/api/v1/invoices?limit=4&offset=0&sort_by=due_date&sort_order=asc")
    page2 = api_client.get("/api/v1/invoices?limit=4&offset=4&sort_by=due_date&sort_order=asc")
    assert page1.status_code == 200 and page2.status_code == 200
    assert page1.json()["total"] == 11
    assert len(page1.json()["items"]) == 4
    assert len(page2.json()["items"]) == 4
    ids1 = {i["id"] for i in page1.json()["items"]}
    ids2 = {i["id"] for i in page2.json()["items"]}
    assert ids1.isdisjoint(ids2)


def test_get_invoice_detail_and_not_found_handling(
    api_client: TestClient,
    db_session: Session,
) -> None:
    """GET /api/v1/invoices/{id} returns full customer/invoice data or 404/422."""
    inv = db_session.scalar(select(Invoice).where(Invoice.external_id == "inv-1"))
    assert inv is not None

    resp = api_client.get(f"/api/v1/invoices/{inv.id}?reference_date=2026-10-26")
    assert resp.status_code == 200
    data = resp.json()
    assert data["invoice_number"] == "INV-2026-089"
    assert data["amount"] == "12400.00"
    assert data["currency"] == "USD"
    assert data["customer"]["contact_email"] == "ap@northstar-retail.com"
    assert data["issue_date"] == date(2026, 9, 18).isoformat()
    assert data["due_date"] == date(2026, 10, 18).isoformat()

    missing_resp = api_client.get(f"/api/v1/invoices/{uuid.uuid4()}")
    assert missing_resp.status_code == 404

    invalid_resp = api_client.get("/api/v1/invoices/not-a-uuid")
    assert invalid_resp.status_code == 422


def test_patch_invoice_status_validation_and_persistence(
    api_client: TestClient,
    db_session: Session,
) -> None:
    """PATCH /api/v1/invoices/{id}/status enforces auth, valid transitions, and persistence."""
    inv = db_session.scalar(select(Invoice).where(Invoice.external_id == "inv-1"))
    assert inv is not None
    assert inv.status == "Overdue"

    # Un-authorized demo update rejected with 403
    unauth = api_client.patch(
        f"/api/v1/invoices/{inv.id}/status",
        json={"status": "Paid", "authorized_demo_action": False},
    )
    assert unauth.status_code == 403

    # Invalid status rejected with 422
    bad_status = api_client.patch(
        f"/api/v1/invoices/{inv.id}/status",
        json={"status": "WrittenOff", "authorized_demo_action": True},
    )
    assert bad_status.status_code == 422

    # Disallowed backward transition Overdue -> Upcoming rejected with 409
    bad_transition = api_client.patch(
        f"/api/v1/invoices/{inv.id}/status",
        json={"status": "Upcoming", "authorized_demo_action": True},
    )
    assert bad_transition.status_code == 409

    # Valid transition Overdue -> Paid succeeds and persists in DB
    paid_resp = api_client.patch(
        f"/api/v1/invoices/{inv.id}/status",
        json={"status": "Paid", "authorized_demo_action": True},
    )
    assert paid_resp.status_code == 200
    paid_data = paid_resp.json()
    assert paid_data["previous_status"] == "Overdue"
    assert paid_data["invoice"]["status"] == "Paid"
    assert paid_data["invoice"]["paid_at"] is not None
    assert paid_data["invoice"]["amount"] == "12400.00"
    assert paid_data["invoice"]["currency"] == "USD"
    assert "Simulated demo status update" in paid_data["simulation_notice"]

    # Confirm GET reflects persisted change
    refetched = api_client.get(f"/api/v1/invoices/{inv.id}")
    assert refetched.status_code == 200
    assert refetched.json()["status"] == "Paid"

    # Same-status transition Paid -> Paid rejected with 409
    noop = api_client.patch(
        f"/api/v1/invoices/{inv.id}/status",
        json={"status": "Paid", "authorized_demo_action": True},
    )
    assert noop.status_code == 409

    # Valid demo revert Paid -> Overdue succeeds and clears paid_at
    revert_resp = api_client.patch(
        f"/api/v1/invoices/{inv.id}/status",
        json={"status": "Overdue", "authorized_demo_action": True},
    )
    assert revert_resp.status_code == 200
    assert revert_resp.json()["previous_status"] == "Paid"
    assert revert_resp.json()["invoice"]["status"] == "Overdue"
    assert revert_resp.json()["invoice"]["paid_at"] is None


def test_patch_invoice_status_rolls_back_on_db_error(
    api_client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Database commit errors roll back cleanly and return generic HTTP 500."""
    inv = db_session.scalar(select(Invoice).where(Invoice.external_id == "inv-2"))
    assert inv is not None

    def fail_commit() -> None:
        raise SQLAlchemyError("simulated connection drop")

    monkeypatch.setattr(db_session, "commit", fail_commit)

    resp = api_client.patch(
        f"/api/v1/invoices/{inv.id}/status",
        json={"status": "Paid", "authorized_demo_action": True},
    )
    assert resp.status_code == 500
    assert "simulated connection drop" not in resp.text
    assert resp.json()["detail"] == "Unable to persist invoice status update due to a database error."
