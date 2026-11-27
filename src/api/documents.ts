import { DocumentIndexingStatus, DocumentStatus, TradeDocument } from '../types';
import { apiRequest } from './client';

export const MAX_DOCUMENT_UPLOAD_BYTES = 5 * 1024 * 1024;
const ALLOWED_UPLOAD_EXTENSIONS = ['.pdf', '.txt', '.md', '.markdown'];

export interface DocumentRecordDto {
  id: string;
  external_id: string;
  name: string;
  doc_type: string;
  customer_id: string | null;
  customer_name: string | null;
  shipment_ref: string;
  origin_port: string;
  destination_port: string;
  status: DocumentStatus;
  last_updated: string;
  deadline_date: string;
  issuing_authority: string;
  notes: string;
  source_filename: string | null;
  mime_type: string | null;
  file_size_bytes: number | null;
  content_hash: string | null;
  indexing_status: DocumentIndexingStatus;
  indexing_error: string | null;
  page_count: number | null;
  chunk_count: number;
  is_demo_document: boolean;
  indexed_at: string | null;
}

export interface DocumentChunkSummaryDto {
  id: string;
  chunk_index: number;
  page_number: number | null;
  section_title: string | null;
  char_count: number;
  content_hash: string;
  embedding_model: string;
  chunk_text: string;
}

export interface DocumentListResponseDto {
  total: number;
  items: DocumentRecordDto[];
}

export interface DocumentDetailResponseDto {
  document: DocumentRecordDto;
  chunks: DocumentChunkSummaryDto[];
}

export interface DocumentUploadResponseDto {
  document: DocumentRecordDto;
  chunks_created: number;
  duplicate_skipped: boolean;
  embedding_model: string | null;
  embedding_dimensions: number | null;
  message: string;
}

export interface DocumentSearchHitDto {
  chunk_id: string;
  document_id: string;
  document_name: string;
  source_filename: string | null;
  doc_type: string;
  customer_id: string | null;
  customer_name: string | null;
  shipment_ref: string;
  chunk_index: number;
  page_number: number | null;
  section_title: string | null;
  similarity_score: number;
  embedding_model: string;
  is_demo_document: boolean;
  chunk_text: string;
}

export interface DocumentSearchResponseDto {
  query: string;
  top_k: number;
  embedding_model: string;
  embedding_dimensions: number;
  total_hits: number;
  results: DocumentSearchHitDto[];
}

export function mapDocumentDtoToModel(dto: DocumentRecordDto): TradeDocument {
  return {
    id: dto.id,
    externalId: dto.external_id,
    name: dto.name,
    type: dto.doc_type,
    customer: dto.customer_name || 'Meridian Textiles (General)',
    customerId: dto.customer_id,
    shipmentRef: dto.shipment_ref,
    originPort: dto.origin_port,
    destinationPort: dto.destination_port,
    status: dto.status,
    lastUpdated: dto.last_updated,
    deadlineDate: dto.deadline_date,
    issuingAuthority: dto.issuing_authority,
    notes: dto.notes,
    sourceFilename: dto.source_filename,
    mimeType: dto.mime_type,
    fileSizeBytes: dto.file_size_bytes,
    indexingStatus: dto.indexing_status,
    indexingError: dto.indexing_error,
    pageCount: dto.page_count,
    chunkCount: dto.chunk_count,
    isDemoDocument: dto.is_demo_document,
    indexedAt: dto.indexed_at,
  };
}

export function validateLocalDocumentFile(file: File | null | undefined): string | null {
  if (!file) {
    return 'Please select a PDF, TXT, or Markdown file to upload.';
  }
  const lowerName = file.name.trim().toLowerCase();
  const hasAllowedExt = ALLOWED_UPLOAD_EXTENSIONS.some((ext) => lowerName.endsWith(ext));
  if (!hasAllowedExt) {
    return 'Unsupported file format. Only .pdf, .txt, and .md files are permitted.';
  }
  if (file.size === 0) {
    return 'Selected file is empty (0 bytes).';
  }
  if (file.size > MAX_DOCUMENT_UPLOAD_BYTES) {
    return 'File exceeds the 5 MB upload limit.';
  }
  return null;
}

export async function fetchDocuments(
  filters?: {
    indexing_status?: string;
    doc_type?: string;
    status?: string;
  },
  signal?: AbortSignal
): Promise<{ total: number; items: TradeDocument[] }> {
  const params = new URLSearchParams();
  if (filters?.indexing_status) params.set('indexing_status', filters.indexing_status);
  if (filters?.doc_type) params.set('doc_type', filters.doc_type);
  if (filters?.status) params.set('status', filters.status);
  const qs = params.toString();
  const res = await apiRequest<DocumentListResponseDto>(
    `/api/v1/documents${qs ? `?${qs}` : ''}`,
    { method: 'GET', signal }
  );
  return {
    total: res.total,
    items: res.items.map(mapDocumentDtoToModel),
  };
}

export async function fetchDocumentDetail(
  documentId: string,
  signal?: AbortSignal
): Promise<{ document: TradeDocument; chunks: DocumentChunkSummaryDto[] }> {
  const res = await apiRequest<DocumentDetailResponseDto>(
    `/api/v1/documents/${documentId}`,
    { method: 'GET', signal }
  );
  return {
    document: mapDocumentDtoToModel(res.document),
    chunks: res.chunks,
  };
}

export async function uploadTradeDocument(
  params: {
    file: File;
    name?: string;
    docType?: string;
    shipmentRef?: string;
    documentId?: string;
  },
  signal?: AbortSignal
): Promise<{
  document: TradeDocument;
  chunksCreated: number;
  duplicateSkipped: boolean;
  embeddingModel: string | null;
  embeddingDimensions: number | null;
  message: string;
}> {
  const form = new FormData();
  form.append('file', params.file);
  if (params.name?.trim()) form.append('name', params.name.trim());
  if (params.docType?.trim()) form.append('doc_type', params.docType.trim());
  if (params.shipmentRef?.trim()) form.append('shipment_ref', params.shipmentRef.trim());
  if (params.documentId?.trim()) form.append('document_id', params.documentId.trim());
  form.append('is_demo_document', 'true');

  const res = await apiRequest<DocumentUploadResponseDto>('/api/v1/documents/upload', {
    method: 'POST',
    body: form,
    signal,
  });

  return {
    document: mapDocumentDtoToModel(res.document),
    chunksCreated: res.chunks_created,
    duplicateSkipped: res.duplicate_skipped,
    embeddingModel: res.embedding_model,
    embeddingDimensions: res.embedding_dimensions,
    message: res.message,
  };
}

export async function searchTradeDocuments(
  params: {
    query: string;
    topK?: number;
    documentId?: string;
    customerId?: string;
    docType?: string;
  },
  signal?: AbortSignal
): Promise<DocumentSearchResponseDto> {
  return apiRequest<DocumentSearchResponseDto>('/api/v1/documents/search', {
    method: 'POST',
    body: JSON.stringify({
      query: params.query.trim(),
      top_k: params.topK ?? 5,
      ...(params.documentId ? { document_id: params.documentId } : {}),
      ...(params.customerId ? { customer_id: params.customerId } : {}),
      ...(params.docType?.trim() ? { doc_type: params.docType.trim() } : {}),
    }),
    signal,
  });
}
