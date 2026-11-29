from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING
import uuid

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, Index, Numeric, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.mixins import TimestampMixin

if TYPE_CHECKING:
    from app.models.alert import FinancialAlert
    from app.models.customer import Customer
    from app.models.trade_document import TradeDocument


class Invoice(TimestampMixin, Base):
    """Export trade receivable invoice with exact decimal amount and settlement state."""

    __tablename__ = "invoices"
    __table_args__ = (
        CheckConstraint(
            "currency IN ('USD', 'EUR', 'GBP', 'INR')",
            name="valid_currency",
        ),
        CheckConstraint("amount > 0", name="positive_amount"),
        CheckConstraint(
            "inr_equivalent_snapshot >= 0",
            name="non_negative_inr_snapshot",
        ),
        CheckConstraint("due_date >= issue_date", name="due_after_or_on_issue"),
        CheckConstraint(
            "status IN ('Paid', 'Upcoming', 'Due soon', 'Overdue')",
            name="valid_status",
        ),
        Index("ix_invoices_status_due_date", "status", "due_date"),
        Index("ix_invoices_customer_status", "customer_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    external_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    invoice_number: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    customer_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("customers.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    currency: Mapped[str] = mapped_column(String(3), nullable=False, index=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    inr_equivalent_snapshot: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    issue_date: Mapped[date] = mapped_column(Date, nullable=False)
    due_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    payment_terms: Mapped[str] = mapped_column(String(50), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    shipping_reference: Mapped[str] = mapped_column(String(120), nullable=False, index=True)

    customer: Mapped["Customer"] = relationship(back_populates="invoices")
    trade_documents: Mapped[list["TradeDocument"]] = relationship(back_populates="invoice")
    alerts: Mapped[list["FinancialAlert"]] = relationship(back_populates="invoice")
