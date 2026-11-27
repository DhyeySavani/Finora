import React, { useMemo, useRef, useState } from 'react';
import {
  FolderLock,
  Search,
  X,
  AlertCircle,
  Eye,
  CheckCircle2,
  FileText,
  Upload,
  RefreshCw,
  Database,
  Sparkles,
  AlertTriangle,
} from 'lucide-react';
import {
  DocumentSearchHitDto,
  searchTradeDocuments,
  uploadTradeDocument,
  validateLocalDocumentFile,
} from '../../api/documents';
import { TradeDocument } from '../../types';
import { StatusBadge } from '../common/Badge';

interface DocumentsScreenProps {
  documents: TradeDocument[];
  isLoading: boolean;
  error: string | null;
  onRefreshDocuments: () => void;
  onSelectDocument: (doc: TradeDocument) => void;
  onUpdateStatus: (docId: string, newStatus: 'Complete' | 'Pending') => void;
  onNotify?: (
    type: 'success' | 'warning' | 'info' | 'error',
    title: string,
    message: string
  ) => void;
}

function renderIndexingBadge(doc: TradeDocument): React.ReactNode {
  const status = doc.indexingStatus || 'metadata_only';
  if (status === 'indexed') {
    return (
      <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-semibold bg-[#ECF9A8] text-[#111111] border border-[#D9F83F]">
        <Database className="w-2.5 h-2.5" />
        Indexed ({doc.chunkCount ?? 0} chunks)
      </span>
    );
  }
  if (status === 'needs_ocr') {
    return (
      <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-semibold bg-amber-50 text-amber-800 border border-amber-200">
        <AlertTriangle className="w-2.5 h-2.5" />
        Needs OCR
      </span>
    );
  }
  if (status === 'failed') {
    return (
      <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-semibold bg-red-50 text-red-700 border border-red-200">
        Indexing Failed
      </span>
    );
  }
  return (
    <span className="inline-flex items-center px-2 py-0.5 rounded-full text-[10px] font-medium bg-[#F5F5F2] text-[#8B8D86] border border-[#E7E7E2]">
      Metadata Only
    </span>
  );
}

export const DocumentsScreen: React.FC<DocumentsScreenProps> = ({
  documents,
  isLoading,
  error,
  onRefreshDocuments,
  onSelectDocument,
  onUpdateStatus,
  onNotify,
}) => {
  const [searchTerm, setSearchTerm] = useState('');
  const [statusFilter, setStatusFilter] = useState<string>('All');

  // Upload state
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [docTitle, setDocTitle] = useState('');
  const [docTypeInput, setDocTypeInput] = useState('Trade Reference');
  const [shipmentRefInput, setShipmentRefInput] = useState('');
  const [isUploading, setIsUploading] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [uploadNotice, setUploadNotice] = useState<{
    tone: 'success' | 'warning' | 'info';
    text: string;
  } | null>(null);

  // Semantic search state
  const [semanticQuery, setSemanticQuery] = useState('');
  const [semanticDocTypeFilter, setSemanticDocTypeFilter] = useState('');
  const [isSearchingSemantic, setIsSearchingSemantic] = useState(false);
  const [semanticError, setSemanticError] = useState<string | null>(null);
  const [semanticResults, setSemanticResults] = useState<DocumentSearchHitDto[] | null>(null);
  const [lastSemanticMeta, setLastSemanticMeta] = useState<{
    model: string;
    dimensions: number;
  } | null>(null);

  const filteredDocs = useMemo(() => {
    return documents.filter((doc) => {
      const q = searchTerm.toLowerCase();
      const matchesSearch =
        !q ||
        doc.name.toLowerCase().includes(q) ||
        doc.customer.toLowerCase().includes(q) ||
        doc.shipmentRef.toLowerCase().includes(q) ||
        doc.issuingAuthority.toLowerCase().includes(q) ||
        (doc.sourceFilename || '').toLowerCase().includes(q);

      const matchesStatus = statusFilter === 'All' ? true : doc.status === statusFilter;
      return matchesSearch && matchesStatus;
    });
  }, [documents, searchTerm, statusFilter]);

  const totalCount = documents.length;
  const missingCount = documents.filter((d) => d.status === 'Missing').length;
  const pendingCount = documents.filter((d) => d.status === 'Pending').length;
  const completeCount = documents.filter((d) => d.status === 'Complete').length;
  const indexedCount = documents.filter((d) => d.indexingStatus === 'indexed').length;

  const handleClearFilters = () => {
    setSearchTerm('');
    setStatusFilter('All');
  };

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0] || null;
    setSelectedFile(file);
    setUploadError(file ? validateLocalDocumentFile(file) : null);
    setUploadNotice(null);
  };

  const handleUploadSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (isUploading) return;

    const validationError = validateLocalDocumentFile(selectedFile);
    if (validationError || !selectedFile) {
      setUploadError(validationError || 'Please select a valid document.');
      return;
    }

    setIsUploading(true);
    setUploadError(null);
    setUploadNotice(null);

    try {
      const result = await uploadTradeDocument({
        file: selectedFile,
        name: docTitle,
        docType: docTypeInput,
        shipmentRef: shipmentRefInput,
      });

      if (result.duplicateSkipped) {
        setUploadNotice({ tone: 'info', text: result.message });
        onNotify?.('info', 'Duplicate Document Skipped', result.message);
      } else if (result.document.indexingStatus === 'needs_ocr') {
        setUploadNotice({ tone: 'warning', text: result.message });
        onNotify?.('warning', 'PDF Requires OCR', result.message);
      } else {
        setUploadNotice({ tone: 'success', text: result.message });
        onNotify?.('success', 'Document Indexed Locally', result.message);
      }

      setSelectedFile(null);
      setDocTitle('');
      setShipmentRefInput('');
      if (fileInputRef.current) {
        fileInputRef.current.value = '';
      }
      onRefreshDocuments();
    } catch (err) {
      const msg =
        err instanceof Error ? err.message : 'Document upload and local indexing failed.';
      setUploadError(msg);
      onNotify?.('error', 'Upload Failed', msg);
    } finally {
      setIsUploading(false);
    }
  };

  const handleSemanticSearch = async (e: React.FormEvent) => {
    e.preventDefault();
    const q = semanticQuery.trim();
    if (q.length < 2 || isSearchingSemantic) {
      if (q.length < 2) {
        setSemanticError('Enter at least 2 characters to run semantic search.');
      }
      return;
    }

    setIsSearchingSemantic(true);
    setSemanticError(null);

    try {
      const res = await searchTradeDocuments({
        query: q,
        topK: 5,
        docType: semanticDocTypeFilter || undefined,
      });
      setSemanticResults(res.results);
      setLastSemanticMeta({
        model: res.embedding_model,
        dimensions: res.embedding_dimensions,
      });
    } catch (err) {
      const msg =
        err instanceof Error ? err.message : 'Semantic retrieval request failed.';
      setSemanticError(msg);
      setSemanticResults(null);
    } finally {
      setIsSearchingSemantic(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* Header & Status Buttons */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 pb-2 border-b border-[#E7E7E2]">
        <div>
          <div className="flex flex-wrap items-center gap-2.5">
            <h2 className="text-xl lg:text-2xl font-bold text-[#111111] tracking-tight">
              Trade Documents
            </h2>
            <span className="px-2.5 py-0.5 rounded-full text-[11px] font-bold bg-[#ECF9A8] text-[#111111] border border-[#D9F83F]">
              PostgreSQL + pgvector ({indexedCount} Indexed)
            </span>
          </div>
          <p className="text-xs text-[#8B8D86] mt-1">
            Track compliance records, upload demo PDF/TXT/Markdown files, and search indexed chunks locally via Ollama embeddings.
          </p>
        </div>

        <div className="flex items-center gap-2 text-xs flex-wrap">
          <button
            onClick={() => setStatusFilter('All')}
            className={`px-3 py-1.5 rounded-lg border text-xs font-semibold transition-colors ${
              statusFilter === 'All'
                ? 'bg-[#111111] text-white border-[#111111]'
                : 'bg-white text-[#8B8D86] border-[#E7E7E2] hover:bg-[#F5F5F2]'
            }`}
          >
            All ({totalCount})
          </button>
          <button
            onClick={() => setStatusFilter('Missing')}
            className={`px-3 py-1.5 rounded-lg border text-xs font-semibold transition-colors ${
              statusFilter === 'Missing'
                ? 'bg-[#B94A48] text-white border-[#B94A48]'
                : 'bg-[#FDF2F2] text-[#B94A48] border-[#F6CECE] hover:bg-[#FBE4E4]'
            }`}
          >
            Missing ({missingCount})
          </button>
          <button
            onClick={() => setStatusFilter('Pending')}
            className={`px-3 py-1.5 rounded-lg border text-xs font-semibold transition-colors ${
              statusFilter === 'Pending'
                ? 'bg-[#A87524] text-white border-[#A87524]'
                : 'bg-[#FEF8EC] text-[#A87524] border-[#F5DCB2] hover:bg-[#FDF0D5]'
            }`}
          >
            Pending ({pendingCount})
          </button>
          <button
            onClick={() => setStatusFilter('Complete')}
            className={`px-3 py-1.5 rounded-lg border text-xs font-semibold transition-colors ${
              statusFilter === 'Complete'
                ? 'bg-[#39765A] text-white border-[#39765A]'
                : 'bg-[#EDF7F2] text-[#39765A] border-[#BDE3D1] hover:bg-[#DCF1E6]'
            }`}
          >
            Complete ({completeCount})
          </button>
        </div>
      </div>

      {/* API Error Banner (No static mock fallback) */}
      {error && (
        <div
          role="alert"
          className="p-4 rounded-xl bg-red-50 border border-red-200 text-xs text-red-900 flex flex-col sm:flex-row sm:items-center justify-between gap-3"
        >
          <div className="flex items-start gap-2.5">
            <AlertCircle className="w-4 h-4 text-red-700 shrink-0 mt-0.5" />
            <div>
              <div className="font-bold">Unable to Load Trade Documents from PostgreSQL</div>
              <p className="text-[11px] mt-0.5">{error}</p>
            </div>
          </div>
          <button
            type="button"
            onClick={onRefreshDocuments}
            className="self-start sm:self-center px-3 py-1.5 text-[11px] font-bold bg-white hover:bg-red-100 text-red-900 border border-red-300 rounded-lg inline-flex items-center gap-1.5"
          >
            <RefreshCw className="w-3.5 h-3.5" />
            <span>Retry Load</span>
          </button>
        </div>
      )}

      {/* Upload & Semantic Search Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        {/* Local Demo Document Upload Card */}
        <form
          onSubmit={handleUploadSubmit}
          className="bg-white p-4 rounded-xl border border-[#E7E7E2] shadow-xs space-y-3"
        >
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <div className="p-1.5 rounded-lg bg-[#111111] text-[#D9F83F]">
                <Upload className="w-4 h-4" />
              </div>
              <div>
                <h3 className="text-xs font-bold text-[#111111]">
                  Upload Demo Document for Local RAG
                </h3>
                <p className="text-[10px] text-[#8B8D86]">
                  Accepts .pdf, .txt, .md (max 5 MB). Stored &amp; embedded locally via Ollama.
                </p>
              </div>
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
            <input
              type="text"
              aria-label="Document title (optional)"
              placeholder="Document title (optional)"
              value={docTitle}
              onChange={(e) => setDocTitle(e.target.value)}
              disabled={isUploading}
              className="py-1.5 px-2.5 text-xs bg-[#F5F5F2] border border-[#E7E7E2] rounded-lg text-[#111111] focus:bg-white focus:border-[#111111]"
            />
            <input
              type="text"
              aria-label="Document type"
              placeholder="Doc type (e.g. Payment Policy)"
              value={docTypeInput}
              onChange={(e) => setDocTypeInput(e.target.value)}
              disabled={isUploading}
              className="py-1.5 px-2.5 text-xs bg-[#F5F5F2] border border-[#E7E7E2] rounded-lg text-[#111111] focus:bg-white focus:border-[#111111]"
            />
            <input
              type="text"
              aria-label="Shipment reference (optional)"
              placeholder="Shipment ref (optional)"
              value={shipmentRefInput}
              onChange={(e) => setShipmentRefInput(e.target.value)}
              disabled={isUploading}
              className="py-1.5 px-2.5 text-xs bg-[#F5F5F2] border border-[#E7E7E2] rounded-lg text-[#111111] focus:bg-white focus:border-[#111111]"
            />
          </div>

          <div className="flex flex-col sm:flex-row sm:items-center gap-2.5">
            <input
              ref={fileInputRef}
              type="file"
              accept=".pdf,.txt,.md,.markdown"
              onChange={handleFileChange}
              disabled={isUploading}
              aria-label="Choose local trade document file"
              className="flex-1 text-[11px] text-[#111111] file:mr-2.5 file:py-1.5 file:px-3 file:rounded-lg file:border file:border-[#E7E7E2] file:text-[11px] file:font-semibold file:bg-[#F5F5F2] file:text-[#111111] hover:file:bg-[#EBEBE6]"
            />
            <button
              type="submit"
              disabled={!selectedFile || !!uploadError || isUploading}
              className="px-3.5 py-2 text-xs font-bold text-[#111111] bg-[#D9F83F] hover:bg-[#c8ea2e] disabled:bg-[#F5F5F2] disabled:text-[#8B8D86] rounded-lg transition-colors inline-flex items-center justify-center gap-1.5 shrink-0"
            >
              <Upload className="w-3.5 h-3.5" />
              <span>{isUploading ? 'Indexing...' : 'Upload & Index'}</span>
            </button>
          </div>

          {uploadError && (
            <div className="p-2.5 rounded-lg bg-red-50 border border-red-200 text-[11px] text-red-900 flex items-start gap-1.5">
              <AlertCircle className="w-3.5 h-3.5 text-red-700 shrink-0 mt-0.5" />
              <span>{uploadError}</span>
            </div>
          )}

          {uploadNotice && (
            <div
              className={`p-2.5 rounded-lg border text-[11px] flex items-start gap-1.5 ${
                uploadNotice.tone === 'warning'
                  ? 'bg-amber-50 border-amber-200 text-amber-900'
                  : uploadNotice.tone === 'info'
                    ? 'bg-[#F5F5F2] border-[#E7E7E2] text-[#111111]'
                    : 'bg-[#EDF7F2] border-[#BDE3D1] text-[#39765A]'
              }`}
            >
              <CheckCircle2 className="w-3.5 h-3.5 shrink-0 mt-0.5" />
              <span>{uploadNotice.text}</span>
            </div>
          )}
        </form>

        {/* Semantic Document Search Card */}
        <div className="bg-white p-4 rounded-xl border border-[#E7E7E2] shadow-xs space-y-3">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <div className="p-1.5 rounded-lg bg-[#111111] text-[#D9F83F]">
                <Sparkles className="w-4 h-4" />
              </div>
              <div>
                <h3 className="text-xs font-bold text-[#111111]">
                  Semantic Document Search (pgvector)
                </h3>
                <p className="text-[10px] text-[#8B8D86]">
                  Query indexed trade documents by meaning using cosine similarity.
                </p>
              </div>
            </div>
            {lastSemanticMeta && (
              <span className="text-[10px] text-[#8B8D86] bg-[#F5F5F2] px-2 py-0.5 rounded border border-[#E7E7E2]">
                {lastSemanticMeta.model} ({lastSemanticMeta.dimensions}d)
              </span>
            )}
          </div>

          <form onSubmit={handleSemanticSearch} className="flex flex-col sm:flex-row gap-2">
            <input
              type="text"
              aria-label="Semantic search query"
              placeholder="Search payment escalation, Net 30, customs or L/C notes..."
              value={semanticQuery}
              onChange={(e) => setSemanticQuery(e.target.value)}
              disabled={isSearchingSemantic}
              className="flex-1 py-1.5 px-2.5 text-xs bg-[#F5F5F2] border border-[#E7E7E2] rounded-lg text-[#111111] focus:bg-white focus:border-[#111111]"
            />
            <input
              type="text"
              aria-label="Optional document type filter"
              placeholder="Doc type (opt.)"
              value={semanticDocTypeFilter}
              onChange={(e) => setSemanticDocTypeFilter(e.target.value)}
              disabled={isSearchingSemantic}
              className="sm:w-32 py-1.5 px-2.5 text-xs bg-[#F5F5F2] border border-[#E7E7E2] rounded-lg text-[#111111] focus:bg-white focus:border-[#111111]"
            />
            <button
              type="submit"
              disabled={isSearchingSemantic || semanticQuery.trim().length < 2}
              className="px-3.5 py-2 text-xs font-bold text-white bg-[#111111] hover:bg-zinc-800 disabled:bg-[#F5F5F2] disabled:text-[#8B8D86] rounded-lg transition-colors shrink-0"
            >
              {isSearchingSemantic ? 'Searching...' : 'Semantic Search'}
            </button>
          </form>

          {semanticError && (
            <div className="p-2.5 rounded-lg bg-red-50 border border-red-200 text-[11px] text-red-900">
              {semanticError}
            </div>
          )}

          {indexedCount === 0 && !semanticResults && !isSearchingSemantic && (
            <div className="p-2.5 rounded-lg bg-[#F5F5F2] border border-[#E7E7E2] text-[11px] text-[#8B8D86]">
              No indexed documents are stored yet. Upload a synthetic PDF, TXT, or Markdown file on the left to enable vector search.
            </div>
          )}

          {semanticResults !== null && (
            <div className="space-y-2 max-h-56 overflow-y-auto pr-1">
              {semanticResults.length === 0 ? (
                <div className="p-3 rounded-lg bg-[#F5F5F2] border border-[#E7E7E2] text-[11px] text-[#8B8D86]">
                  No matching document passages found for &ldquo;{semanticQuery}&rdquo;.
                </div>
              ) : (
                semanticResults.map((hit) => {
                  const matchedDoc = documents.find((d) => d.id === hit.document_id);
                  return (
                    <div
                      key={hit.chunk_id}
                      className="p-2.5 rounded-lg bg-[#F5F5F2] border border-[#E7E7E2] text-[11px] space-y-1"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="font-bold text-[#111111]">
                          {hit.source_filename || hit.document_name}
                          <span className="ml-1.5 font-normal text-[#8B8D86]">
                            • {hit.doc_type}
                            {hit.page_number ? ` • Page ${hit.page_number}` : ''}
                            {hit.section_title ? ` • ${hit.section_title}` : ''}
                          </span>
                        </div>
                        <span className="px-1.5 py-0.5 rounded bg-white border border-[#E7E7E2] text-[10px] font-mono text-[#111111]">
                          Score: {hit.similarity_score.toFixed(3)}
                        </span>
                      </div>
                      <p className="text-[#111111] whitespace-pre-wrap leading-relaxed line-clamp-3">
                        {hit.chunk_text}
                      </p>
                      {matchedDoc && (
                        <button
                          type="button"
                          onClick={() => onSelectDocument(matchedDoc)}
                          className="text-[10px] font-bold text-[#111111] underline hover:text-zinc-700"
                        >
                          Inspect Document
                        </button>
                      )}
                    </div>
                  );
                })
              )}
            </div>
          )}
        </div>
      </div>

      {/* Missing Doc Alert Notice */}
      {missingCount > 0 && !error && (
        <div className="p-4 rounded-xl bg-[#FDF2F2] border border-[#F6CECE] text-xs flex items-start gap-3">
          <AlertCircle className="w-5 h-5 text-[#B94A48] shrink-0 mt-0.5" />
          <div className="space-y-1">
            <h4 className="font-bold text-[#B94A48]">
              Immediate Clearance Risk: {missingCount} Required Document Awaiting Submission
            </h4>
            <p className="text-[#8C3432] text-[11px] leading-relaxed">
              Consignment #EXP-2026-441 to Alpine Imports is scheduled to dock in Hamburg. The original Certificate of Origin has not been endorsed by the Export Inspection Council. Without this, standard third-country customs duty applies and cargo detention charges may accrue.
            </p>
          </div>
        </div>
      )}

      {/* Filter and Search Bar */}
      <div className="bg-white p-4 rounded-xl border border-[#E7E7E2] shadow-xs space-y-3">
        <div className="grid grid-cols-1 sm:grid-cols-12 gap-3 items-center">
          <div className="sm:col-span-7 relative">
            <Search className="w-4 h-4 text-[#8B8D86] absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              aria-label="Filter document table"
              placeholder="Filter document table by name, filename, shipment ref, or customer..."
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
              className="w-full pl-9 pr-8 py-2 text-xs bg-[#F5F5F2] border border-[#E7E7E2] rounded-lg text-[#111111] focus:bg-white focus:border-[#111111] transition-colors"
            />
            {searchTerm && (
              <button
                onClick={() => setSearchTerm('')}
                className="absolute right-2.5 top-1/2 -translate-y-1/2 text-[#8B8D86] hover:text-[#111111]"
                aria-label="Clear search"
              >
                <X className="w-3.5 h-3.5" />
              </button>
            )}
          </div>

          <div className="sm:col-span-3 flex items-center gap-2">
            <label htmlFor="doc-status-filter" className="text-xs text-[#8B8D86] shrink-0 font-medium">
              Filter Status:
            </label>
            <select
              id="doc-status-filter"
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="w-full py-2 px-2.5 text-xs bg-[#F5F5F2] border border-[#E7E7E2] rounded-lg text-[#111111] focus:bg-white focus:border-[#111111] transition-colors"
            >
              <option value="All">All Documents</option>
              <option value="Missing">Missing</option>
              <option value="Pending">Pending</option>
              <option value="Complete">Complete</option>
            </select>
          </div>

          <div className="sm:col-span-2 flex items-center justify-end text-xs">
            {searchTerm || statusFilter !== 'All' ? (
              <button
                onClick={handleClearFilters}
                className="text-xs text-[#B94A48] hover:underline font-semibold flex items-center gap-1"
              >
                <X className="w-3.5 h-3.5" />
                Reset
              </button>
            ) : (
              <span className="text-[11px] text-[#8B8D86]">
                {filteredDocs.length} documents
              </span>
            )}
          </div>
        </div>
      </div>

      {/* Documents Table */}
      <div className="bg-white rounded-xl border border-[#E7E7E2] shadow-xs overflow-hidden">
        {isLoading ? (
          <div className="p-10 text-center text-xs text-[#8B8D86]">
            Loading trade documents from PostgreSQL...
          </div>
        ) : filteredDocs.length > 0 ? (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs border-collapse">
              <thead>
                <tr className="border-b border-[#E7E7E2] text-[#8B8D86] text-[11px] font-semibold bg-[#F5F5F2]">
                  <th className="py-3 px-4">Document Name</th>
                  <th className="py-3 px-4">Customer / Shipment</th>
                  <th className="py-3 px-4">RAG Index Status</th>
                  <th className="py-3 px-4">Issuing Authority</th>
                  <th className="py-3 px-4">Deadline</th>
                  <th className="py-3 px-4">Status</th>
                  <th className="py-3 px-4 text-center">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#F5F5F2]">
                {filteredDocs.map((doc) => (
                  <tr key={doc.id} className="hover:bg-[#F5F5F2] transition-colors">
                    <td className="py-3.5 px-4">
                      <div className="flex items-center gap-2.5">
                        <div className="p-1.5 rounded-lg bg-[#F5F5F2] text-[#111111]">
                          <FileText className="w-4 h-4 shrink-0" />
                        </div>
                        <div>
                          <span className="font-bold text-[#111111] block">
                            {doc.name}
                          </span>
                          <span className="text-[10px] text-[#8B8D86]">
                            {doc.type}
                            {doc.sourceFilename ? ` • ${doc.sourceFilename}` : ''}
                          </span>
                        </div>
                      </div>
                    </td>

                    <td className="py-3.5 px-4">
                      <span className="font-bold text-[#111111] block">
                        {doc.customer}
                      </span>
                      <span className="font-mono text-[11px] text-[#8B8D86]">
                        {doc.shipmentRef}
                      </span>
                    </td>

                    <td className="py-3.5 px-4">{renderIndexingBadge(doc)}</td>

                    <td className="py-3.5 px-4 text-[#111111]">
                      {doc.issuingAuthority}
                    </td>

                    <td className="py-3.5 px-4 text-[#8B8D86]">
                      {doc.deadlineDate}
                    </td>

                    <td className="py-3.5 px-4">
                      <StatusBadge status={doc.status} size="sm" />
                    </td>

                    <td className="py-3.5 px-4 text-center">
                      <div className="flex items-center justify-center gap-2">
                        <button
                          onClick={() => onSelectDocument(doc)}
                          className="px-2.5 py-1 text-[11px] font-bold text-[#111111] bg-white hover:bg-[#F5F5F2] rounded-lg border border-[#E7E7E2] transition-colors inline-flex items-center gap-1"
                        >
                          <Eye className="w-3 h-3 text-[#111111]" />
                          <span>Review</span>
                        </button>
                        {doc.status !== 'Complete' && (
                          <button
                            onClick={() => onUpdateStatus(doc.id, 'Complete')}
                            className="px-2.5 py-1 text-[11px] font-bold text-[#111111] bg-[#D9F83F] hover:bg-[#c8ea2e] rounded-lg border border-[#D9F83F] transition-colors inline-flex items-center gap-1 shadow-xs"
                            title="Mark as Received & Verified"
                          >
                            <CheckCircle2 className="w-3 h-3 text-[#111111]" />
                            <span>Verify</span>
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="p-12 text-center">
            <div className="w-12 h-12 rounded-full bg-[#F5F5F2] text-[#8B8D86] flex items-center justify-center mx-auto mb-3">
              <FolderLock className="w-5 h-5" />
            </div>
            <h3 className="text-sm font-bold text-[#111111]">No trade documents found</h3>
            <p className="text-xs text-[#8B8D86] max-w-sm mx-auto mt-1">
              {error
                ? 'Unable to display records until PostgreSQL connectivity is restored.'
                : `No records matched '${searchTerm}' with current status filters.`}
            </p>
            {!error && (searchTerm || statusFilter !== 'All') && (
              <button
                onClick={handleClearFilters}
                className="mt-4 px-4 py-2 text-xs font-bold text-[#111111] bg-[#D9F83F] hover:bg-[#c8ea2e] rounded-lg transition-colors"
              >
                Clear Filters
              </button>
            )}
          </div>
        )}

        <div className="px-4 py-3 bg-[#F5F5F2] border-t border-[#E7E7E2] flex flex-col sm:flex-row items-center justify-between text-[11px] text-[#8B8D86] gap-2">
          <span>Synthetic local trade document repository backed by PostgreSQL &amp; pgvector.</span>
          <span className="text-[#111111] font-semibold">Manual compliance verify stays local in UI session</span>
        </div>
      </div>
    </div>
  );
};
