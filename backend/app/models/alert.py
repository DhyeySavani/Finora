from datetime import datetime
from typing import TYPE_CHECKING
import uuid

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Index, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.mixins import TimestampMixin

if TYPE_CHECKING:
    from app.models.invoice import Invoice
    from app.models.trade_document import TradeDocument


class FinancialAlert(TimestampMixin, Base):
    """Operational risk alert linked to overdue receivables, FX exposure, or trade compliance."""

    __tablename__ = "financial_alerts"
    __table_args__ = (
        CheckConstraint(
            "alert_type IN ('overdue', 'fx', 'document')",
            name="valid_alert_type",
        ),
        CheckConstraint(
            "urgency IN ('high', 'medium', 'low')",
            name="valid_urgency",
        ),
        CheckConstraint(
            "target_tab IN ('overview', 'invoices', 'fx-risk', 'cash-flow', 'documents', 'copilot')",
            name="valid_target_tab",
        ),
        Index("ix_financial_alerts_resolved_urgency", "is_resolved", "urgency"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    external_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    alert_type: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    urgency: Mapped[str] = mapped_column(String(10), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    what_happened: Mapped[str] = mapped_column(Text, nullable=False)
    why_it_matters: Mapped[str] = mapped_column(Text, nullable=False)
    what_to_do_next: Mapped[str] = mapped_column(Text, nullable=False)
    action_label: Mapped[str] = mapped_column(String(100), nullable=False)
    target_tab: Mapped[str] = mapped_column(String(30), nullable=False)
    invoice_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("invoices.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    document_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("trade_documents.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    is_resolved: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    invoice: Mapped["Invoice | None"] = relationship(back_populates="alerts")
    document: Mapped["TradeDocument | None"] = relationship(back_populates="alerts")
