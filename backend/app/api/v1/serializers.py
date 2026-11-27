from datetime import date

from app.models import Invoice
from app.schemas.invoice import CustomerSummary, InvoiceResponse
from app.services.finance import compute_overdue_metadata


def serialize_invoice(invoice: Invoice, reference_date: date | None = None) -> InvoiceResponse:
    """Convert an ORM Invoice into a schema-validated InvoiceResponse."""
    is_past_due, is_overdue, days_past_due, effective_ref = compute_overdue_metadata(
        invoice,
        reference_date=reference_date,
    )
    return InvoiceResponse(
        id=invoice.id,
        external_id=invoice.external_id,
        invoice_number=invoice.invoice_number,
        customer_id=invoice.customer_id,
        customer=CustomerSummary.model_validate(invoice.customer),
        currency=invoice.currency,  # type: ignore[arg-type]
        amount=invoice.amount,
        inr_equivalent_snapshot=invoice.inr_equivalent_snapshot,
        issue_date=invoice.issue_date,
        due_date=invoice.due_date,
        status=invoice.status,  # type: ignore[arg-type]
        is_past_due=is_past_due,
        is_overdue=is_overdue,
        days_past_due=days_past_due,
        reference_date=effective_ref,
        paid_at=invoice.paid_at,
        payment_terms=invoice.payment_terms,
        description=invoice.description,
        shipping_reference=invoice.shipping_reference,
        created_at=invoice.created_at,
        updated_at=invoice.updated_at,
    )
