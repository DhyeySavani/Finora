import React, { useEffect, useRef, useState } from 'react';
import {
  X,
  FileText,
  CheckCircle2,
  Clock,
  Building,
  Anchor,
  Info,
  Database,
  AlertTriangle,
} from 'lucide-react';
import { DocumentChunkSummaryDto, fetchDocumentDetail } from '../../api/documents';
import { TradeDocument } from '../../types';
import { StatusBadge } from '../common/Badge';
import { useModalFocus } from '../../hooks/useModalFocus';

interface DocumentDetailModalProps {
  document: TradeDocument | null;
  onClose: () => void;
  onUpdateStatus: (docId: string, newStatus: 'Complete' | 'Pending') => void;
}

export const DocumentDetailModal: React.FC<DocumentDetailModalProps> = ({
  document,
  onClose,
  onUpdateStatus,
}) => {
  const closeBtnRef = useRef<HTMLButtonElement>(null);
  const [chunks, setChunks] = useState<DocumentChunkSummaryDto[]>([]);
  const [chunksLoading, setChunksLoading] = useState(false);
  const [chunksError, setChunksError] = useState<string | null>(null);

  const modalContainerRef = useModalFocus({
    isOpen: !!document,
    onClose,
    initialFocusRef: closeBtnRef,
  });

  useEffect(() => {
    if (!document) {
      setChunks([]);
      setChunksError(null);
      setChunksLoading(false);
      return;
    }
    if (document.indexingStatus !== 'indexed' && (document.chunkCount ?? 0) === 0) {
      setChunks([]);
      setChunksError(null);
      setChunksLoading(false);
      return;
    }

    const controller = new AbortController();
    setChunksLoading(true);
    setChunksError(null);
    fetchDocumentDetail(document.id, controller.signal)
      .then((res) => {
        if (!controller.signal.aborted) {
          setChunks(res.chunks);
        }
      })
      .catch((err) => {
        if ((err instanceof DOMException && err.name === 'AbortError') || controller.signal.aborted) {
          return;
        }
        setChunksError(
          err instanceof Error ? err.message : 'Unable to load stored document chunks.'
        );
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setChunksLoading(false);
        }
      });

    return () => controller.abort();
  }, [document]);

  if (!document) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/40 backdrop-blur-[1px]"
      role="dialog"
      aria-modal="true"
      aria-labelledby="doc-modal-title"
      onClick={onClose}
    >
      <div
        ref={modalContainerRef}
        className="bg-white border border-[#E7E7E2] rounded-xl max-w-2xl w-full shadow-2xl overflow-hidden animate-in fade-in zoom-in-95 duration-150"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="px-6 py-4 border-b border-[#E7E7E2] flex items-center justify-between bg-[#F5F5F2]">
          <div className="flex items-center gap-3">
            <div className="p-2 rounded-lg bg-[#111111] text-[#D9F83F]">
              <FileText className="w-5 h-5" />
            </div>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h2 id="doc-modal-title" className="text-base font-bold text-[#111111]">
                  {document.name}
                </h2>
                <StatusBadge status={document.status} />
                {document.indexingStatus && (
                  <span className="px-2 py-0.5 rounded-full text-[10px] font-semibold bg-white border border-[#E7E7E2] text-[#111111]">
                    {document.indexingStatus === 'indexed'
                      ? `RAG Indexed (${chunks.length || document.chunkCount || 0} chunks)`
                      : document.indexingStatus === 'needs_ocr'
                        ? 'Needs OCR'
                        : 'Metadata Only'}
                  </span>
                )}
              </div>
              <p className="text-xs text-[#8B8D86] mt-0.5">
                Type: {document.type} • Shipment Ref: {document.shipmentRef}
                {document.sourceFilename ? ` • File: ${document.sourceFilename}` : ''}
                {document.pageCount ? ` • ${document.pageCount} page(s)` : ''}
              </p>
            </div>
          </div>
          <button
            ref={closeBtnRef}
            onClick={onClose}
            className="text-[#8B8D86] hover:text-[#111111] p-1.5 rounded-lg hover:bg-[#EBEBE6] transition-colors focus-visible:ring-2 focus-visible:ring-[#111111]"
            aria-label="Close modal (Esc)"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Body */}
        <div className="p-6 space-y-4 max-h-[75vh] overflow-y-auto text-xs">
          {/* Metadata Grid */}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 p-4 rounded-xl bg-[#F5F5F2] border border-[#E7E7E2]">
            <div>
              <span className="text-[11px] font-medium text-[#8B8D86] block">Related Customer</span>
              <span className="font-bold text-sm text-[#111111] flex items-center gap-1.5 mt-0.5">
                <Building className="w-3.5 h-3.5 text-[#111111]" />
                {document.customer}
              </span>
            </div>
            <div>
              <span className="text-[11px] font-medium text-[#8B8D86] block">Issuing Authority</span>
              <span className="font-bold text-sm text-[#111111] block mt-0.5">
                {document.issuingAuthority}
              </span>
            </div>
            <div>
              <span className="text-[11px] font-medium text-[#8B8D86] block">Trade Transit Route</span>
              <span className="text-xs text-[#111111] flex items-center gap-1.5 mt-0.5">
                <Anchor className="w-3.5 h-3.5 text-[#111111]" />
                {document.originPort} → {document.destinationPort}
              </span>
            </div>
            <div>
              <span className="text-[11px] font-medium text-[#8B8D86] block">Required Deadline</span>
              <span className="font-bold text-xs text-[#111111] block mt-0.5">
                {document.deadlineDate}{' '}
                <span className="text-[#8B8D86] font-normal">(Updated: {document.lastUpdated})</span>
              </span>
            </div>
          </div>

          {/* Needs OCR Warning */}
          {document.indexingStatus === 'needs_ocr' && document.indexingError && (
            <div className="p-3 bg-amber-50 border border-amber-200 rounded-xl text-[11px] text-amber-900 flex items-start gap-2">
              <AlertTriangle className="w-4 h-4 text-amber-700 shrink-0 mt-0.5" />
              <span>{document.indexingError}</span>
            </div>
          )}

          {/* Operational Notes */}
          <div className="p-4 rounded-xl bg-white border border-[#E7E7E2] space-y-1">
            <span className="font-bold text-xs text-[#111111] block">Shipment Compliance Context</span>
            <p className="text-[#8B8D86] leading-relaxed">{document.notes}</p>
          </div>

          {/* Indexed Chunks Preview */}
          {(chunksLoading || chunks.length > 0 || chunksError) && (
            <div className="p-4 rounded-xl bg-[#F5F5F2] border border-[#E7E7E2] space-y-2.5">
              <div className="flex items-center justify-between">
                <span className="font-bold text-xs text-[#111111] flex items-center gap-1.5">
                  <Database className="w-3.5 h-3.5" />
                  Indexed Semantic Passages ({chunks.length})
                </span>
                {document.isDemoDocument && (
                  <span className="px-2 py-0.5 rounded bg-[#ECF9A8] border border-[#D9F83F] text-[10px] font-semibold">
                    Demo Document
                  </span>
                )}
              </div>

              {chunksLoading && (
                <p className="text-[11px] text-[#8B8D86]">Loading chunks from PostgreSQL...</p>
              )}
              {chunksError && (
                <p className="text-[11px] text-[#B94A48]">{chunksError}</p>
              )}
              {!chunksLoading && chunks.length > 0 && (
                <div className="space-y-2 max-h-48 overflow-y-auto pr-1">
                  {chunks.map((chunk) => (
                    <div
                      key={chunk.id}
                      className="p-2.5 rounded-lg bg-white border border-[#E7E7E2] text-[11px] space-y-1"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2 text-[10px] text-[#8B8D86]">
                        <span className="font-semibold text-[#111111]">
                          Chunk #{chunk.chunk_index + 1}
                          {chunk.page_number ? ` • Page ${chunk.page_number}` : ''}
                          {chunk.section_title ? ` • ${chunk.section_title}` : ''}
                        </span>
                        <span>{chunk.embedding_model}</span>
                      </div>
                      <p className="text-[#111111] whitespace-pre-wrap leading-relaxed">
                        {chunk.chunk_text}
                      </p>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          {/* Explanatory Notice */}
          <div className="p-3 bg-[#ECF9A8] border border-[#D9F83F] rounded-xl text-[11px] text-[#111111] flex items-start gap-2">
            <Info className="w-4 h-4 text-[#111111] shrink-0 mt-0.5" />
            <div>
              <strong>Compliance &amp; RAG Workflow:</strong> Tracks customs paperwork in PostgreSQL and indexes uploaded synthetic trade files locally via Ollama <code>nomic-embed-text</code>.
            </div>
          </div>
        </div>

        {/* Footer */}
        <div className="px-6 py-4 bg-[#F5F5F2] border-t border-[#E7E7E2] flex items-center justify-between">
          <div className="text-[11px] text-[#8B8D86]">
            Press <kbd className="px-1.5 py-0.5 bg-white rounded border border-[#E7E7E2] font-mono text-[10px]">Esc</kbd> to dismiss
          </div>
          <div className="flex items-center gap-2">
            <button
              onClick={onClose}
              className="px-4 py-2 text-xs font-semibold text-[#111111] bg-white border border-[#E7E7E2] hover:bg-[#EBEBE6] rounded-lg transition-colors"
            >
              Close
            </button>
            {document.status !== 'Complete' ? (
              <button
                onClick={() => {
                  onUpdateStatus(document.id, 'Complete');
                  onClose();
                }}
                className="px-4 py-2 text-xs font-bold text-[#111111] bg-[#D9F83F] hover:bg-[#c8ea2e] rounded-lg transition-colors flex items-center gap-1.5 shadow-sm"
              >
                <CheckCircle2 className="w-4 h-4 text-[#111111]" />
                <span>Mark Received & Verified</span>
              </button>
            ) : (
              <button
                onClick={() => {
                  onUpdateStatus(document.id, 'Pending');
                  onClose();
                }}
                className="px-4 py-2 text-xs font-semibold text-[#A87524] bg-[#FEF8EC] border border-[#F5DCB2] hover:bg-[#fdedcb] rounded-lg transition-colors flex items-center gap-1.5"
              >
                <Clock className="w-4 h-4" />
                <span>Revert to Pending</span>
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
