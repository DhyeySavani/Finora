import React, { useRef, useEffect } from 'react';
import {
  Bot,
  Send,
  Clock,
  RotateCcw,
  Info,
  AlertTriangle,
  RefreshCw,
  X,
  Wrench,
  Database,
  FileText,
  ArrowRight,
} from 'lucide-react';
import { formatDecimalCurrencyDisplay } from '../../api/agent';
import { CopilotChatController } from '../../hooks/useCopilotChat';
import { NavigationTab } from '../../types';

interface CopilotScreenProps {
  chat: CopilotChatController;
  onNavigate?: (tab: NavigationTab, relatedId?: string) => void;
}

const SUGGESTED_READONLY_PROMPTS = [
  'How many overdue invoices are there?',
  "What are Meridian Textiles' overdue payment escalation rules according to the uploaded documents?",
  'What are our total outstanding balances across USD, EUR, and GBP?',
  'Summarize our 6-month cash flow forecast and highlight deficit months.',
  'What cargo insurance and Hamburg Certificate of Origin checks are documented?',
];

export const CopilotScreen: React.FC<CopilotScreenProps> = ({ chat, onNavigate }) => {
  const {
    conversationId,
    messages,
    inputQuery,
    setInputQuery,
    isSending,
    isLoadingHistory,
    errorState,
    historyNotice,
    sendMessage,
    retryFailedMessage,
    dismissError,
    startNewConversation,
  } = chat;

  const messagesEndRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, isSending, errorState]);

  const inputDisabled = isSending || isLoadingHistory;

  return (
    <div className="space-y-4">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 pb-2 border-b border-[#E7E7E2]">
        <div>
          <div className="flex flex-wrap items-center gap-2.5">
            <h2 className="text-xl lg:text-2xl font-bold text-[#111111] tracking-tight">
              AI Financial Co-Pilot
            </h2>
            <span className="px-2.5 py-0.5 rounded-full text-[11px] font-bold bg-[#ECF9A8] text-[#111111] border border-[#D9F83F]">
              Local Ollama AI — Simulated Snapshot &amp; Demo RAG
            </span>
            {conversationId && (
              <span
                className="px-2 py-0.5 rounded-full text-[10px] font-mono bg-[#F5F5F2] text-[#8B8D86] border border-[#E7E7E2]"
                title={`Persisted PostgreSQL conversation ${conversationId}`}
              >
                Session {conversationId.slice(0, 8)}
              </span>
            )}
          </div>
          <p className="text-xs text-[#8B8D86] mt-1">
            Read-only PostgreSQL financial queries and semantic trade document retrieval via Ollama (qwen3:4b-instruct &amp; nomic-embed-text).
          </p>
        </div>

        <button
          type="button"
          onClick={startNewConversation}
          disabled={isLoadingHistory}
          className="self-start sm:self-center px-3 py-1.5 text-xs text-[#8B8D86] hover:text-[#111111] hover:bg-white border border-[#E7E7E2] rounded-lg transition-colors flex items-center gap-1.5 disabled:opacity-50"
          title="Start a new PostgreSQL conversation session"
        >
          <RotateCcw className="w-3.5 h-3.5" />
          <span>New Conversation</span>
        </button>
      </div>

      {/* Notice Banner */}
      <div className="p-3.5 bg-white border border-[#E7E7E2] rounded-xl text-[11px] text-[#8B8D86] flex items-center gap-2.5 shadow-xs">
        <Info className="w-4 h-4 text-[#111111] shrink-0" />
        <span>
          <strong className="text-[#111111]">Read-Only Local Assistant:</strong> Backed by local
          Ollama (<code>qwen3:4b-instruct</code>) using verified PostgreSQL financial tools and pgvector
          trade document citations. Uses simulated demo data; cannot modify invoices or execute payments.
        </span>
      </div>

      {/* History Notice */}
      {historyNotice && (
        <div className="p-3 bg-amber-50 border border-amber-200 rounded-xl text-[11px] text-amber-900 flex items-center gap-2">
          <AlertTriangle className="w-4 h-4 text-amber-700 shrink-0" />
          <span>{historyNotice}</span>
        </div>
      )}

      {/* Main Chat Container */}
      <div className="bg-white rounded-xl border border-[#E7E7E2] shadow-xs flex flex-col h-[460px] sm:h-[540px] overflow-hidden">
        {/* Messages Stream */}
        <div className="flex-1 p-5 overflow-y-auto space-y-4">
          {isLoadingHistory && (
            <div className="p-3 bg-[#F5F5F2] border border-[#E7E7E2] rounded-lg text-[11px] text-[#8B8D86] flex items-center gap-2">
              <Database className="w-3.5 h-3.5 text-[#111111]" />
              <span>Restoring saved conversation history from PostgreSQL...</span>
            </div>
          )}

          {messages.map((msg) => {
            const isBot = msg.sender === 'assistant';
            const hasMetadata =
              isBot &&
              (msg.dataAsOf ||
                msg.isSimulatedData !== undefined ||
                (msg.toolsUsed && msg.toolsUsed.length > 0) ||
                msg.model);

            return (
              <div
                key={msg.id}
                className={`flex items-start gap-3 ${isBot ? 'justify-start' : 'justify-end'}`}
              >
                {isBot && (
                  <div className="w-8 h-8 rounded-lg bg-[#111111] text-[#D9F83F] font-bold flex items-center justify-center shrink-0 shadow-xs mt-0.5">
                    <Bot className="w-4 h-4" />
                  </div>
                )}

                <div
                  className={`max-w-[85%] sm:max-w-[78%] rounded-xl p-4 text-xs shadow-xs ${
                    isBot
                      ? 'bg-[#F5F5F2] border border-[#E7E7E2] text-[#111111]'
                      : 'bg-[#111111] text-white font-medium'
                  }`}
                >
                  <div className="flex items-center justify-between gap-4 mb-1.5">
                    <span
                      className={`font-bold text-[11px] ${isBot ? 'text-[#111111]' : 'text-[#D9F83F]'}`}
                    >
                      {isBot ? 'Finora AI Co-Pilot' : 'Arjun Mehta'}
                    </span>
                    <span
                      className={`text-[10px] flex items-center gap-1 ${isBot ? 'text-[#8B8D86]' : 'text-zinc-400'}`}
                    >
                      <Clock className="w-2.5 h-2.5" />
                      {msg.timestamp}
                    </span>
                  </div>

                  <p className="leading-relaxed whitespace-pre-wrap">{msg.text}</p>

                  {/* Validated Structured Currency Breakdown */}
                  {isBot && msg.currencyBreakdown && msg.currencyBreakdown.length > 0 && (
                    <div className="mt-3 p-2.5 bg-white border border-[#E7E7E2] rounded-lg space-y-1.5">
                      <span className="block text-[10px] font-bold uppercase tracking-wider text-[#8B8D86]">
                        Verified Currency Breakdown
                      </span>
                      <div className="flex flex-wrap gap-2">
                        {msg.currencyBreakdown.map((item, idx) => (
                          <div
                            key={`${msg.id}-curr-${idx}`}
                            className="px-2.5 py-1.5 rounded-md bg-[#F5F5F2] border border-[#E7E7E2] text-[11px]"
                          >
                            <div className="font-bold text-[#111111]">
                              {formatDecimalCurrencyDisplay(item.currency, item.amount)}
                              {item.invoiceCount !== null && (
                                <span className="ml-1.5 font-normal text-[#8B8D86]">
                                  ({item.invoiceCount}{' '}
                                  {item.invoiceCount === 1 ? 'invoice' : 'invoices'})
                                </span>
                              )}
                            </div>
                            {item.rateToInr && item.rateEffectiveDate && (
                              <div className="text-[10px] text-[#8B8D86] mt-0.5">
                                FX Rate: 1 {item.currency} = {item.rateToInr} INR (
                                {item.rateEffectiveDate})
                              </div>
                            )}
                          </div>
                        ))}
                      </div>
                    </div>
                  )}

                  {/* Grounded Trade Document Citations (PostgreSQL pgvector) */}
                  {isBot && msg.citations && msg.citations.length > 0 && (
                    <div className="mt-3 p-2.5 bg-white border border-[#E7E7E2] rounded-lg space-y-2">
                      <span className="block text-[10px] font-bold uppercase tracking-wider text-[#8B8D86]">
                        Verified Document Sources ({msg.citations.length})
                      </span>
                      <div className="space-y-2">
                        {msg.citations.map((cit, idx) => (
                          <div
                            key={`${msg.id}-cit-${cit.chunkId}-${idx}`}
                            className="p-2.5 rounded-md bg-[#F5F5F2] border border-[#E7E7E2] text-[11px] space-y-1"
                          >
                            <div className="flex flex-wrap items-center justify-between gap-2">
                              <div className="font-bold text-[#111111] flex items-center gap-1.5">
                                <FileText className="w-3.5 h-3.5 text-[#111111] shrink-0" />
                                <span>{cit.sourceFilename || cit.documentName}</span>
                              </div>
                              <div className="flex flex-wrap items-center gap-1 text-[10px] text-[#8B8D86]">
                                {cit.pageNumber && (
                                  <span className="px-1.5 py-0.5 rounded bg-white border border-[#E7E7E2] text-[#111111] font-medium">
                                    Page {cit.pageNumber}
                                  </span>
                                )}
                                {cit.sectionTitle && (
                                  <span className="px-1.5 py-0.5 rounded bg-white border border-[#E7E7E2] max-w-[180px] truncate">
                                    {cit.sectionTitle}
                                  </span>
                                )}
                                {cit.similarityScore !== null && (
                                  <span className="px-1.5 py-0.5 rounded bg-white border border-[#E7E7E2] font-mono">
                                    Sim {cit.similarityScore.toFixed(2)}
                                  </span>
                                )}
                                {cit.isDemoDocument && (
                                  <span className="px-1.5 py-0.5 rounded bg-[#ECF9A8] border border-[#D9F83F] text-[#111111] font-semibold">
                                    Demo Doc
                                  </span>
                                )}
                              </div>
                            </div>
                            <p className="text-[#8B8D86] whitespace-pre-wrap leading-relaxed">
                              {cit.excerpt}
                            </p>
                            {onNavigate && (
                              <button
                                type="button"
                                onClick={() => onNavigate('documents', cit.documentId)}
                                className="px-2.5 py-1 text-[10px] font-bold text-[#111111] bg-white hover:bg-[#D9F83F] border border-[#E7E7E2] rounded-md inline-flex items-center gap-1 transition-colors"
                              >
                                <span>View Document in Finora</span>
                                <ArrowRight className="w-3 h-3" />
                              </button>
                            )}
                          </div>
                        ))}
                      </div>
                    </div>
                  )}

                  {/* Diagnostic / Validation Warnings */}
                  {isBot && msg.warnings && msg.warnings.length > 0 && (
                    <div className="mt-2.5 p-2.5 bg-amber-50 border border-amber-200 rounded-lg text-[11px] text-amber-900 space-y-1">
                      {msg.warnings.map((warning, idx) => (
                        <div key={`${msg.id}-warn-${idx}`} className="flex items-start gap-1.5">
                          <AlertTriangle className="w-3.5 h-3.5 text-amber-700 shrink-0 mt-0.5" />
                          <span>{warning}</span>
                        </div>
                      ))}
                    </div>
                  )}

                  {/* Verified Provenance Strip */}
                  {hasMetadata && (
                    <div className="mt-3 pt-2 border-t border-[#E7E7E2] flex flex-wrap items-center gap-1.5 text-[10px] text-[#8B8D86]">
                      {msg.dataAsOf && (
                        <span className="px-2 py-0.5 rounded bg-white border border-[#E7E7E2] text-[#111111] font-medium">
                          As of {msg.dataAsOf}
                        </span>
                      )}
                      {msg.isSimulatedData && (
                        <span className="px-2 py-0.5 rounded bg-[#ECF9A8] border border-[#D9F83F] text-[#111111] font-semibold">
                          Simulated Snapshot
                        </span>
                      )}
                      {msg.toolsUsed && msg.toolsUsed.length > 0 && (
                        <span className="px-2 py-0.5 rounded bg-white border border-[#E7E7E2] inline-flex items-center gap-1">
                          <Wrench className="w-2.5 h-2.5" />
                          <span>Tools: {msg.toolsUsed.join(', ')}</span>
                        </span>
                      )}
                      {msg.model && (
                        <span className="px-2 py-0.5 rounded bg-white border border-[#E7E7E2]">
                          Model: {msg.model}
                        </span>
                      )}
                    </div>
                  )}
                </div>

                {!isBot && (
                  <div className="w-8 h-8 rounded-lg bg-[#F5F5F2] border border-[#E7E7E2] text-[#111111] font-bold text-xs flex items-center justify-center shrink-0 mt-0.5">
                    AM
                  </div>
                )}
              </div>
            );
          })}

          {/* Honest CPU AI Processing Indicator */}
          {isSending && (
            <div className="flex items-start gap-3" role="status" aria-live="polite">
              <div className="w-8 h-8 rounded-lg bg-[#111111] text-[#D9F83F] font-bold flex items-center justify-center shrink-0 shadow-xs mt-0.5">
                <Bot className="w-4 h-4" />
              </div>
              <div className="bg-[#F5F5F2] border border-[#E7E7E2] rounded-xl px-4 py-3 text-xs text-[#111111] space-y-1 max-w-[80%]">
                <div className="flex items-center gap-2 font-semibold">
                  <span className="inline-block w-2 h-2 bg-[#111111] rounded-full animate-ping" />
                  <span>Waiting for local Ollama AI response (qwen3:4b-instruct on CPU)...</span>
                </div>
                <p className="text-[11px] text-[#8B8D86]">
                  Local CPU inference with PostgreSQL financial or RAG retrieval typically takes
                  30–60 seconds. You can browse other tabs without losing this conversation.
                </p>
              </div>
            </div>
          )}

          {/* Friendly Timeout / Network / Backend Error Card */}
          {errorState && !isSending && (
            <div
              role="alert"
              className="p-3.5 bg-red-50 border border-red-200 rounded-xl text-xs text-red-900 space-y-2"
            >
              <div className="flex items-start justify-between gap-2">
                <div className="flex items-start gap-2">
                  <AlertTriangle className="w-4 h-4 text-red-700 shrink-0 mt-0.5" />
                  <div>
                    <div className="font-bold">Local AI Request Failed</div>
                    <p className="text-[11px] mt-0.5">{errorState.message}</p>
                    <p className="text-[10px] text-red-700 mt-1">
                      Failed question: &ldquo;{errorState.failedQuery}&rdquo;
                    </p>
                  </div>
                </div>
                <button
                  type="button"
                  onClick={dismissError}
                  aria-label="Dismiss error"
                  className="text-red-600 hover:text-red-900 p-0.5"
                >
                  <X className="w-3.5 h-3.5" />
                </button>
              </div>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={retryFailedMessage}
                  disabled={inputDisabled}
                  className="px-3 py-1.5 text-[11px] font-bold bg-white hover:bg-red-100 text-red-900 border border-red-300 rounded-lg inline-flex items-center gap-1.5 transition-colors disabled:opacity-50"
                >
                  <RefreshCw className="w-3 h-3" />
                  <span>Retry Question</span>
                </button>
              </div>
            </div>
          )}

          <div ref={messagesEndRef} />
        </div>

        {/* Suggested Read-Only Quick Questions */}
        <div className="p-3.5 bg-[#F5F5F2] border-t border-[#E7E7E2]">
          <span className="text-[10px] font-bold uppercase tracking-wider text-[#8B8D86] block mb-2">
            Read-Only Suggested Prompts (Click to Ask Local Ollama)
          </span>
          <div className="flex items-center gap-2 overflow-x-auto pb-1 text-xs">
            {SUGGESTED_READONLY_PROMPTS.map((q, idx) => (
              <button
                key={idx}
                type="button"
                onClick={() => sendMessage(q)}
                disabled={inputDisabled}
                className="shrink-0 px-3 py-1.5 text-[11px] font-semibold text-[#111111] bg-white hover:bg-[#D9F83F] border border-[#E7E7E2] rounded-full transition-colors disabled:opacity-50"
              >
                {q}
              </button>
            ))}
          </div>
        </div>

        {/* Input Bar */}
        <div className="p-3.5 bg-white border-t border-[#E7E7E2]">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              sendMessage();
            }}
            className="flex items-center gap-2.5"
          >
            <input
              type="text"
              aria-label="Ask Finora AI Co-Pilot"
              placeholder="Ask read-only questions about invoices, overdue rules, FX rates, cash flow, or trade docs..."
              value={inputQuery}
              onChange={(e) => setInputQuery(e.target.value)}
              disabled={inputDisabled}
              className="flex-1 py-2 px-3 text-xs bg-[#F5F5F2] text-[#111111] border border-[#E7E7E2] rounded-lg focus:bg-white focus:border-[#111111] transition-colors disabled:opacity-50"
            />
            <button
              type="submit"
              disabled={!inputQuery.trim() || inputDisabled}
              className="px-4 py-2 text-xs font-bold text-[#111111] bg-[#D9F83F] hover:bg-[#c8ea2e] disabled:bg-[#F5F5F2] disabled:text-[#8B8D86] rounded-lg transition-colors flex items-center gap-1.5 shadow-xs"
              aria-label="Send message to co-pilot"
            >
              <span>{isSending ? 'Waiting...' : 'Send'}</span>
              <Send className="w-3.5 h-3.5 text-[#111111]" />
            </button>
          </form>
        </div>
      </div>
    </div>
  );
};
