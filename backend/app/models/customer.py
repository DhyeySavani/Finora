from typing import TYPE_CHECKING
import uuid

from sqlalchemy import CheckConstraint, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.mixins import TimestampMixin

if TYPE_CHECKING:
    from app.models.invoice import Invoice
    from app.models.trade_document import TradeDocument


class Customer(TimestampMixin, Base):
    """International buyer / counterparty entity."""

    __tablename__ = "customers"
    __table_args__ = (
        CheckConstraint(
            "default_currency IN ('USD', 'EUR', 'GBP', 'INR')",
            name="valid_default_currency",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(200), nullable=False, unique=True, index=True)
    country: Mapped[str] = mapped_column(String(100), nullable=False)
    contact_email: Mapped[str] = mapped_column(String(255), nullable=False)
    default_currency: Mapped[str] = mapped_column(String(3), nullable=False)
    payment_terms: Mapped[str] = mapped_column(String(50), nullable=False, default="Net 30")

    invoices: Mapped[list["Invoice"]] = relationship(back_populates="customer")
    trade_documents: Mapped[list["TradeDocument"]] = relationship(back_populates="customer")
