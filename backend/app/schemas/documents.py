from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


IndexingStatus = Literal["metadata_only", "pending", "indexed", "needs_ocr", "failed"]


class DocumentChunkSummarySchema(BaseModel):
    """Stored document chunk preview returned in document detail responses."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    chunk_index: int
    page_number: int | None = None
    section_title: str | None = None
    char_count: int
    content_hash: str
    embedding_model: str
    chunk_text: str


class DocumentRecordSchema(BaseModel):
    """Trade document metadata and RAG indexing status."""

    id: UUID
    external_id: str
    name: str
    doc_type: str
    customer_id: UUID | None = None
    customer_name: str | None = None
    shipment_ref: str
    origin_port: str
    destination_port: str
    status: Literal["Complete", "Pending", "Missing"]
    last_updated: date
    deadline_date: date
    issuing_authority: str
    notes: str
    source_filename: str | None = None
    mime_type: str | None = None
    file_size_bytes: int | None = None
    content_hash: str | None = None
    indexing_status: IndexingStatus
    indexing_error: str | None = None
    page_count: int | None = None
    chunk_count: int = 0
    is_demo_document: bool = True
    indexed_at: datetime | None = None


class DocumentListResponse(BaseModel):
    """Paginated/filtered list of trade documents."""

    total: int
    items: list[DocumentRecordSchema]


class DocumentDetailResponse(BaseModel):
    """Document metadata along with extracted indexed chunks."""

    document: DocumentRecordSchema
    chunks: list[DocumentChunkSummarySchema]


class DocumentUploadResponse(BaseModel):
    """Result of uploading and locally indexing a trade document."""

    document: DocumentRecordSchema
    chunks_created: int
    duplicate_skipped: bool
    embedding_model: str | None = None
    embedding_dimensions: int | None = None
    message: str


class DocumentSearchRequest(BaseModel):
    """Semantic similarity search request over indexed trade document chunks."""

    model_config = ConfigDict(extra="forbid")

    query: str = Field(..., min_length=2, max_length=1000)
    top_k: int = Field(default=5, ge=1, le=20)
    document_id: UUID | None = None
    customer_id: UUID | None = None
    doc_type: str | None = Field(default=None, max_length=100)
    shipment_ref: str | None = Field(default=None, max_length=100)
    min_similarity: float = Field(default=-1.0, ge=-1.0, le=1.0)


class DocumentSearchHitSchema(BaseModel):
    """Retrieved semantic passage with source provenance and cosine similarity score."""

    chunk_id: UUID
    document_id: UUID
    document_name: str
    source_filename: str | None = None
    doc_type: str
    customer_id: UUID | None = None
    customer_name: str | None = None
    shipment_ref: str
    chunk_index: int
    page_number: int | None = None
    section_title: str | None = None
    similarity_score: float
    embedding_model: str
    is_demo_document: bool
    chunk_text: str


class DocumentSearchResponse(BaseModel):
    """Semantic retrieval output returning ranked document passages (no LLM synthesis)."""

    query: str
    top_k: int
    embedding_model: str
    embedding_dimensions: int
    total_hits: int
    results: list[DocumentSearchHitSchema]
