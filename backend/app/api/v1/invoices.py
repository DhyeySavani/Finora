from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.v1.serializers import serialize_invoice
from app.db.session import get_db
from app.schemas.invoice import (
    CurrencyLiteral,
    InvoiceListResponse,
    InvoiceResponse,
    InvoiceSortField,
    InvoiceStatusLiteral,
    InvoiceStatusUpdateRequest,
    InvoiceStatusUpdateResponse,
    SortOrderLiteral,
)
from app.services.finance import (
    InvalidInvoiceTransitionError,
    InvoiceNotFoundError,
    UnauthorizedDemoActionError,
    get_invoice_by_id,
    query_invoices_paginated,
    update_invoice_status,
)

router = APIRouter(prefix="/api/v1/invoices", tags=["invoices"])


@router.get("", response_model=InvoiceListResponse)
def list_invoices_endpoint(
    status_filter: InvoiceStatusLiteral | None = Query(default=None, alias="status"),
    customer: str | None = Query(default=None, max_length=200),
    currency: CurrencyLiteral | None = Query(default=None),
    search: str | None = Query(default=None, max_length=200),
    sort_by: InvoiceSortField = Query(default="due_date"),
    sort_order: SortOrderLiteral = Query(default="asc"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    reference_date: date | None = Query(default=None),
    db: Session = Depends(get_db),
) -> InvoiceListResponse:
    """List invoices from PostgreSQL with filtering, search, sorting, and pagination."""
    items, total, status_counts = query_invoices_paginated(
        db,
        status=status_filter,
        customer=customer,
        currency=currency,
        search=search,
        sort_by=sort_by,
        sort_order=sort_order,
        limit=limit,
        offset=offset,
    )
    return InvoiceListResponse(
        items=[serialize_invoice(inv, reference_date=reference_date) for inv in items],
        total=total,
        limit=limit,
        offset=offset,
        status_counts=status_counts,
    )


@router.get("/{invoice_id}", response_model=InvoiceResponse)
def get_invoice_endpoint(
    invoice_id: UUID,
    reference_date: date | None = Query(default=None),
    db: Session = Depends(get_db),
) -> InvoiceResponse:
    """Return full invoice and customer details by UUID."""
    try:
        invoice = get_invoice_by_id(db, invoice_id)
    except InvoiceNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Invoice not found.",
        ) from exc
    return serialize_invoice(invoice, reference_date=reference_date)


@router.patch("/{invoice_id}/status", response_model=InvoiceStatusUpdateResponse)
def update_invoice_status_endpoint(
    invoice_id: UUID,
    payload: InvoiceStatusUpdateRequest,
    reference_date: date | None = Query(default=None),
    db: Session = Depends(get_db),
) -> InvoiceStatusUpdateResponse:
    """Persist an explicitly authorized simulated invoice status update."""
    try:
        invoice, previous_status = update_invoice_status(
            db,
            invoice_id=invoice_id,
            new_status=payload.status,
            authorized_demo_action=payload.authorized_demo_action,
        )
    except UnauthorizedDemoActionError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc
    except InvoiceNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Invoice not found.",
        ) from exc
    except InvalidInvoiceTransitionError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to persist invoice status update due to a database error.",
        ) from exc

    return InvoiceStatusUpdateResponse(
        invoice=serialize_invoice(invoice, reference_date=reference_date),
        previous_status=previous_status,  # type: ignore[arg-type]
        simulation_notice=(
            "Simulated demo status update persisted in PostgreSQL. "
            "No real banking settlement occurred."
        ),
    )
