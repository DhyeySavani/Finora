from datetime import date
from decimal import Decimal
import uuid

from sqlalchemy import CheckConstraint, Date, Numeric, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.mixins import TimestampMixin


class CashFlowEntry(TimestampMixin, Base):
    """Monthly projected trade inflows and supplier outflows stored in exact INR."""

    __tablename__ = "cash_flow_entries"
    __table_args__ = (
        CheckConstraint("currency = 'INR'", name="inr_base_currency"),
        CheckConstraint("opening_balance >= 0", name="non_negative_opening_balance"),
        CheckConstraint("inflows >= 0", name="non_negative_inflows"),
        CheckConstraint("outflows >= 0", name="non_negative_outflows"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    month_code: Mapped[str] = mapped_column(String(16), nullable=False, unique=True)
    period_start: Mapped[date] = mapped_column(Date, nullable=False, unique=True, index=True)
    label: Mapped[str] = mapped_column(String(64), nullable=False)
    short_label: Mapped[str] = mapped_column(String(32), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="INR")
    opening_balance: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    inflows: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    outflows: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
