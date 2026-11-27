from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_db
from app.models import TradeDocument
from app.schemas.documents import (
    DocumentChunkSummarySchema,
    DocumentDetailResponse,
    DocumentListResponse,
    DocumentRecordSchema,
    DocumentSearchHitSchema,
    DocumentSearchRequest,
    DocumentSearchResponse,
    DocumentUploadResponse,
)
from app.services.documents import (
    DocumentNotFoundError,
    DocumentTooLargeError,
    DocumentValidationError,
    EmptyDocumentError,
    get_trade_document_detail,
    ingest_document_upload,
    list_trade_documents,
    search_document_chunks,
)
from app.services.embeddings import (
    EmbeddingConfigurationError,
    EmbeddingModelNotFoundError,
    EmbeddingProvider,
    EmbeddingProviderError,
    EmbeddingTimeoutError,
    EmbeddingUnavailableError,
    build_embedding_provider,
)

router = APIRouter(prefix="/api/v1/documents", tags=["documents"])


def get_embedding_provider() -> EmbeddingProvider:
    """Dependency providing local Ollama embedding generation."""
    return build_embedding_provider()


def _serialize_document(doc: TradeDocument, chunk_count: int) -> DocumentRecordSchema:
    return DocumentRecordSchema(
        id=doc.id,
        external_id=doc.external_id,
        name=doc.name,
        doc_type=doc.doc_type,
        customer_id=doc.customer_id,
        customer_name=doc.customer.name if doc.customer else None,
        shipment_ref=doc.shipment_ref,
        origin_port=doc.origin_port,
        destination_port=doc.destination_port,
        status=doc.status,  # type: ignore[arg-type]
        last_updated=doc.last_updated,
        deadline_date=doc.deadline_date,
        issuing_authority=doc.issuing_authority,
        notes=doc.notes,
        source_filename=doc.source_filename,
        mime_type=doc.mime_type,
        file_size_bytes=doc.file_size_bytes,
        content_hash=doc.content_hash,
        indexing_status=doc.indexing_status,  # type: ignore[arg-type]
        indexing_error=doc.indexing_error,
        page_count=doc.page_count,
        chunk_count=chunk_count,
        is_demo_document=doc.is_demo_document,
        indexed_at=doc.indexed_at,
    )


def _map_embedding_http_error(exc: Exception) -> HTTPException:
    if isinstance(
        exc,
        (
            EmbeddingConfigurationError,
            EmbeddingUnavailableError,
            EmbeddingModelNotFoundError,
        ),
    ):
        return HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)
        )
    if isinstance(exc, EmbeddingTimeoutError):
        return HTTPException(status_code=status.HTTP_504_GATEWAY_TIMEOUT, detail=str(exc))
    if isinstance(exc, EmbeddingProviderError):
        return HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc))
    return HTTPException(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        detail="Unexpected embedding failure.",
    )


@router.post(
    "/upload",
    response_model=DocumentUploadResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_document_endpoint(
    file: UploadFile = File(...),
    document_id: UUID | None = Form(default=None),
    name: str | None = Form(default=None),
    doc_type: str | None = Form(default=None),
    customer_id: UUID | None = Form(default=None),
    shipment_ref: str | None = Form(default=None),
    is_demo_document: bool = Form(default=True),
    db: Session = Depends(get_db),
    embedder: EmbeddingProvider = Depends(get_embedding_provider),
) -> DocumentUploadResponse:
    """Upload, extract, chunk, and embed a local PDF/TXT/Markdown trade document."""
    settings = get_settings()
    try:
        # Read at most max_upload_bytes + 1 so huge streams are rejected cleanly without unbounded RAM
        raw_bytes = await file.read(settings.rag_max_upload_bytes + 1)
        outcome = ingest_document_upload(
            db,
            embedder=embedder,
            filename=file.filename,
            content_type=file.content_type,
            file_bytes=raw_bytes,
            document_id=document_id,
            name=name,
            doc_type=doc_type,
            customer_id=customer_id,
            shipment_ref=shipment_ref,
            is_demo_document=is_demo_document,
            settings=settings,
        )
        chunk_count = outcome.chunks_created
        if outcome.duplicate_skipped:
            chunk_count = len(outcome.document.chunks)
        return DocumentUploadResponse(
            document=_serialize_document(outcome.document, chunk_count),
            chunks_created=outcome.chunks_created,
            duplicate_skipped=outcome.duplicate_skipped,
            embedding_model=outcome.embedding_model,
            embedding_dimensions=outcome.embedding_dimensions,
            message=outcome.message,
        )
    except DocumentTooLargeError as exc:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail=str(exc)
        ) from exc
    except EmptyDocumentError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc
    except DocumentValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc
    except DocumentNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
    except (
        EmbeddingConfigurationError,
        EmbeddingUnavailableError,
        EmbeddingModelNotFoundError,
        EmbeddingTimeoutError,
        EmbeddingProviderError,
    ) as exc:
        db.rollback()
        raise _map_embedding_http_error(exc) from exc
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while persisting document chunks.",
        ) from exc


@router.get("", response_model=DocumentListResponse)
def list_documents_endpoint(
    indexing_status: str | None = Query(default=None),
    doc_type: str | None = Query(default=None),
    customer_id: UUID | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
) -> DocumentListResponse:
    """List trade documents and their RAG indexing state."""
    docs, counts = list_trade_documents(
        db,
        indexing_status=indexing_status,
        doc_type=doc_type,
        customer_id=customer_id,
        status_filter=status_filter,
    )
    serialized = [_serialize_document(d, counts.get(d.id, 0)) for d in docs]
    return DocumentListResponse(total=len(serialized), items=serialized)


@router.get("/{document_id}", response_model=DocumentDetailResponse)
def get_document_endpoint(
    document_id: UUID,
    db: Session = Depends(get_db),
) -> DocumentDetailResponse:
    """Retrieve one trade document along with its extracted indexed chunks."""
    try:
        doc, chunks = get_trade_document_detail(db, document_id=document_id)
    except DocumentNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc

    return DocumentDetailResponse(
        document=_serialize_document(doc, len(chunks)),
        chunks=[DocumentChunkSummarySchema.model_validate(c) for c in chunks],
    )


@router.post("/search", response_model=DocumentSearchResponse)
def search_documents_endpoint(
    payload: DocumentSearchRequest,
    db: Session = Depends(get_db),
    embedder: EmbeddingProvider = Depends(get_embedding_provider),
) -> DocumentSearchResponse:
    """Semantic pgvector cosine similarity search returning grounded source passages."""
    settings = get_settings()
    clamped_top_k = min(payload.top_k, settings.rag_search_max_top_k)
    try:
        hits = search_document_chunks(
            db,
            embedder=embedder,
            query=payload.query,
            top_k=clamped_top_k,
            document_id=payload.document_id,
            customer_id=payload.customer_id,
            doc_type=payload.doc_type,
            shipment_ref=payload.shipment_ref,
            min_similarity=payload.min_similarity,
        )
    except DocumentValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc
    except (
        EmbeddingConfigurationError,
        EmbeddingUnavailableError,
        EmbeddingModelNotFoundError,
        EmbeddingTimeoutError,
        EmbeddingProviderError,
    ) as exc:
        raise _map_embedding_http_error(exc) from exc
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while querying document embeddings.",
        ) from exc

    return DocumentSearchResponse(
        query=payload.query,
        top_k=clamped_top_k,
        embedding_model=embedder.model,
        embedding_dimensions=embedder.dimensions,
        total_hits=len(hits),
        results=[
            DocumentSearchHitSchema(
                chunk_id=h.chunk.id,
                document_id=h.document.id,
                document_name=h.document.name,
                source_filename=h.document.source_filename,
                doc_type=h.document.doc_type,
                customer_id=h.document.customer_id,
                customer_name=h.customer_name,
                shipment_ref=h.document.shipment_ref,
                chunk_index=h.chunk.chunk_index,
                page_number=h.chunk.page_number,
                section_title=h.chunk.section_title,
                similarity_score=h.similarity_score,
                embedding_model=h.chunk.embedding_model,
                is_demo_document=h.document.is_demo_document,
                chunk_text=h.chunk.chunk_text,
            )
            for h in hits
        ],
    )
