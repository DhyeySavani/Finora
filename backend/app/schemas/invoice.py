from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, PlainSerializer

CurrencyLiteral = Literal["USD", "EUR", "GBP", "INR"]
InvoiceStatusLiteral = Literal["Paid", "Upcoming", "Due soon", "Overdue"]
InvoiceSortField = Literal[
    "due_date",
    "amount",
    "customer",
    "issue_date",
    "invoice_number",
    "status",
]
SortOrderLiteral = Literal["asc", "desc"]

DecimalMoney = Annotated[
    Decimal,
    PlainSerializer(lambda v: f"{Decimal(v):.2f}", return_type=str, when_used="json"),
]


class CustomerSummary(BaseModel):
    """Customer summary embedded in invoice responses."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    country: str
    contact_email: str
    default_currency: CurrencyLiteral
    payment_terms: str


class InvoiceResponse(BaseModel):
    """Schema-validated invoice record distinguishing stored status from date-derived overdue state."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    external_id: str
    invoice_number: str
    customer_id: UUID
    customer: CustomerSummary
    currency: CurrencyLiteral
    amount: DecimalMoney
    inr_equivalent_snapshot: DecimalMoney
    issue_date: date
    due_date: date
    status: InvoiceStatusLiteral
    is_past_due: bool
    is_overdue: bool
    days_past_due: int
    reference_date: date
    paid_at: datetime | None
    payment_terms: str
    description: str
    shipping_reference: str
    created_at: datetime
    updated_at: datetime


class InvoiceListResponse(BaseModel):
    """Paginated invoice list response with total count and status summary."""

    items: list[InvoiceResponse]
    total: int
    limit: int
    offset: int
    status_counts: dict[str, int]


class InvoiceStatusUpdateRequest(BaseModel):
    """Explicitly authorized simulated invoice status update payload."""

    status: InvoiceStatusLiteral
    authorized_demo_action: bool = Field(
        ...,
        description="Must be true to authorize simulated demo invoice-status update.",
    )


class InvoiceStatusUpdateResponse(BaseModel):
    """Response returned after persisting a simulated invoice status change."""

    invoice: InvoiceResponse
    previous_status: InvoiceStatusLiteral
    simulation_notice: str
