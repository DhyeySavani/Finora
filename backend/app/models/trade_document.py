from datetime import date, datetime
from typing import TYPE_CHECKING
import uuid

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    Uuid,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.mixins import TimestampMixin

if TYPE_CHECKING:
    from app.models.alert import FinancialAlert
    from app.models.customer import Customer
    from app.models.document_chunk import DocumentChunk
    from app.models.invoice import Invoice


class TradeDocument(TimestampMixin, Base):
    """Statutory export compliance and trade document metadata with ingestion status."""

    __tablename__ = "trade_documents"
    __table_args__ = (
        CheckConstraint(
            "status IN ('Complete', 'Pending', 'Missing')",
            name="valid_document_status",
        ),
        CheckConstraint(
            "indexing_status IN ('metadata_only', 'pending', 'indexed', 'needs_ocr', 'failed')",
            name="valid_document_indexing_status",
        ),
        CheckConstraint(
            "file_size_bytes IS NULL OR file_size_bytes > 0",
            name="positive_document_file_size",
        ),
        CheckConstraint(
            "page_count IS NULL OR page_count > 0",
            name="positive_document_page_count",
        ),
        Index("ix_trade_documents_status_deadline", "status", "deadline_date"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    external_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    customer_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("customers.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    invoice_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("invoices.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    doc_type: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    shipment_ref: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    origin_port: Mapped[str] = mapped_column(String(120), nullable=False)
    destination_port: Mapped[str] = mapped_column(String(120), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    last_updated: Mapped[date] = mapped_column(Date, nullable=False)
    deadline_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    issuing_authority: Mapped[str] = mapped_column(String(200), nullable=False)
    notes: Mapped[str] = mapped_column(Text, nullable=False)

    # Local RAG ingestion metadata (additive fields preserving existing seeded records)
    source_filename: Mapped[str | None] = mapped_column(String(255), nullable=True)
    mime_type: Mapped[str | None] = mapped_column(String(100), nullable=True)
    file_size_bytes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    content_hash: Mapped[str | None] = mapped_column(String(64), nullable=True, unique=True)
    indexing_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="metadata_only",
        server_default="metadata_only",
        index=True,
    )
    indexing_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    page_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_demo_document: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=true(),
    )
    indexed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    customer: Mapped["Customer | None"] = relationship(back_populates="trade_documents")
    invoice: Mapped["Invoice | None"] = relationship(back_populates="trade_documents")
    alerts: Mapped[list["FinancialAlert"]] = relationship(back_populates="document")
    chunks: Mapped[list["DocumentChunk"]] = relationship(
        back_populates="document",
        cascade="all, delete-orphan",
        order_by="DocumentChunk.chunk_index",
    )
