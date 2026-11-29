from datetime import date
from decimal import Decimal
import uuid

from sqlalchemy import Boolean, CheckConstraint, Date, Numeric, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.mixins import TimestampMixin


class FXRate(TimestampMixin, Base):
    """Explicit timestamped currency conversion rate against quote currency (INR)."""

    __tablename__ = "fx_rates"
    __table_args__ = (
        CheckConstraint(
            "base_currency IN ('USD', 'EUR', 'GBP', 'INR')",
            name="valid_base_currency",
        ),
        CheckConstraint(
            "quote_currency IN ('USD', 'EUR', 'GBP', 'INR')",
            name="valid_quote_currency",
        ),
        CheckConstraint("base_currency <> quote_currency", name="distinct_currency_pair"),
        CheckConstraint("rate > 0", name="positive_rate"),
        UniqueConstraint(
            "base_currency",
            "quote_currency",
            "effective_date",
            "source",
            name="uq_fx_rates_pair_date_source",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    base_currency: Mapped[str] = mapped_column(String(3), nullable=False, index=True)
    quote_currency: Mapped[str] = mapped_column(String(3), nullable=False, default="INR")
    rate: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    effective_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    source: Mapped[str] = mapped_column(String(100), nullable=False)
    is_illustrative: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class FXExposure(TimestampMixin, Base):
    """Foreign-currency exposure snapshot across open receivables."""

    __tablename__ = "fx_exposures"
    __table_args__ = (
        CheckConstraint("currency IN ('USD', 'EUR', 'GBP')", name="valid_exposure_currency"),
        CheckConstraint("exposure_amount >= 0", name="non_negative_exposure"),
        CheckConstraint("previous_exposure_amount >= 0", name="non_negative_prev_exposure"),
        CheckConstraint("illustrative_rate > 0", name="positive_illustrative_rate"),
        CheckConstraint("share_percent >= 0 AND share_percent <= 100", name="valid_share_percent"),
        UniqueConstraint("currency", "as_of_date", name="uq_fx_exposures_currency_date"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, index=True)
    symbol: Mapped[str] = mapped_column(String(4), nullable=False)
    exposure_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    previous_exposure_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    illustrative_rate: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    share_percent: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    as_of_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
