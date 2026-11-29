import {
  AgentCurrencyBreakdown,
  AgentDocumentCitation,
  ChatMessage,
  Currency,
} from '../types';
import { ApiError, apiRequest } from './client';

export const AGENT_CONVERSATION_STORAGE_KEY = 'finora.copilot.conversation_id';
export const DEFAULT_AGENT_TIMEOUT_MS = 135_000;

const UUID_REGEX =
  /^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;

export interface AgentCurrencyBreakdownDto {
  currency: Currency;
  amount: string;
  invoice_count: number | null;
  rate_to_inr: string | null;
  rate_effective_date: string | null;
}

export interface AgentChatRequestDto {
  message: string;
  conversation_id?: string | null;
}

export interface AgentDocumentCitationDto {
  document_id: string;
  chunk_id: string;
  document_name: string;
  source_filename: string | null;
  doc_type: string;
  chunk_index: number;
  page_number: number | null;
  section_title: string | null;
  excerpt: string;
  similarity_score: number | null;
  is_demo_document: boolean;
}

export interface AgentChatResponseDto {
  conversation_id: string;
  answer: string;
  data_as_of: string;
  currency_breakdown: AgentCurrencyBreakdownDto[];
  citations?: AgentDocumentCitationDto[];
  tools_used: string[];
  warnings: string[];
  is_simulated_data: boolean;
  model: string;
  created_at: string;
}

export interface AgentStructuredPayloadDto {
  data_as_of?: string;
  currency_breakdown?: AgentCurrencyBreakdownDto[];
  citations?: AgentDocumentCitationDto[];
  tools_used?: string[];
  warnings?: string[];
  is_simulated_data?: boolean;
  model?: string;
}

export interface AgentConversationMessageDto {
  id: string;
  role: 'user' | 'assistant' | 'tool';
  content: string;
  tools_used: string[] | null;
  structured_payload: AgentStructuredPayloadDto | null;
  sequence_number: number;
  created_at: string;
}

export interface AgentConversationHistoryDto {
  conversation_id: string;
  title: string | null;
  created_at: string;
  updated_at: string;
  messages: AgentConversationMessageDto[];
}

export function isValidUuid(value: string | null | undefined): value is string {
  return typeof value === 'string' && UUID_REGEX.test(value.trim());
}

export function getStoredConversationId(): string | null {
  try {
    if (typeof window === 'undefined' || !window.sessionStorage) return null;
    const raw = window.sessionStorage.getItem(AGENT_CONVERSATION_STORAGE_KEY);
    if (!isValidUuid(raw)) {
      if (raw !== null) {
        window.sessionStorage.removeItem(AGENT_CONVERSATION_STORAGE_KEY);
      }
      return null;
    }
    return raw.trim();
  } catch {
    return null;
  }
}

export function setStoredConversationId(conversationId: string): void {
  try {
    if (typeof window === 'undefined' || !window.sessionStorage) return;
    if (isValidUuid(conversationId)) {
      window.sessionStorage.setItem(AGENT_CONVERSATION_STORAGE_KEY, conversationId);
    }
  } catch {
    // Ignore storage quota or security restrictions cleanly
  }
}

export function clearStoredConversationId(): void {
  try {
    if (typeof window === 'undefined' || !window.sessionStorage) return;
    window.sessionStorage.removeItem(AGENT_CONVERSATION_STORAGE_KEY);
  } catch {
    // Ignore storage failures cleanly
  }
}

/**
 * Format decimal strings into grouped financial text without floating-point arithmetic.
 */
export function formatDecimalCurrencyDisplay(currency: Currency, rawAmount: string): string {
  const cleaned = rawAmount.replace(/,/g, '').trim();
  if (!/^-?\d+(?:\.\d+)?$/.test(cleaned)) {
    return `${currency} ${rawAmount}`;
  }
  const negative = cleaned.startsWith('-');
  const unsigned = negative ? cleaned.slice(1) : cleaned;
  const [intPart, fracPart] = unsigned.split('.');
  const groupedInt = intPart.replace(/\B(?=(\d{3})+(?!\d))/g, ',');
  const paddedFrac = fracPart !== undefined ? `.${fracPart}` : '';
  return `${currency} ${negative ? '-' : ''}${groupedInt}${paddedFrac}`;
}

export function formatIsoTimestamp(isoString: string): string {
  const parsed = new Date(isoString);
  if (Number.isNaN(parsed.getTime())) {
    return isoString;
  }
  return parsed.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
}

function mapBreakdownDtos(
  dtos: AgentCurrencyBreakdownDto[] | undefined
): AgentCurrencyBreakdown[] {
  if (!Array.isArray(dtos)) return [];
  return dtos.map((item) => ({
    currency: item.currency,
    amount: item.amount,
    invoiceCount: item.invoice_count ?? null,
    rateToInr: item.rate_to_inr ?? null,
    rateEffectiveDate: item.rate_effective_date ?? null,
  }));
}

function mapCitationDtos(
  dtos: AgentDocumentCitationDto[] | undefined
): AgentDocumentCitation[] {
  if (!Array.isArray(dtos)) return [];
  return dtos.map((c) => ({
    documentId: c.document_id,
    chunkId: c.chunk_id,
    documentName: c.document_name,
    sourceFilename: c.source_filename ?? null,
    docType: c.doc_type,
    chunkIndex: c.chunk_index,
    pageNumber: c.page_number ?? null,
    sectionTitle: c.section_title ?? null,
    excerpt: c.excerpt,
    similarityScore: c.similarity_score ?? null,
    isDemoDocument: Boolean(c.is_demo_document),
  }));
}

export function mapAgentResponseToChatMessage(
  dto: AgentChatResponseDto,
  overrideId?: string
): ChatMessage {
  return {
    id: overrideId || `assistant-${dto.conversation_id}-${dto.created_at}`,
    sender: 'assistant',
    timestamp: formatIsoTimestamp(dto.created_at),
    text: dto.answer,
    dataAsOf: dto.data_as_of,
    currencyBreakdown: mapBreakdownDtos(dto.currency_breakdown),
    citations: mapCitationDtos(dto.citations),
    toolsUsed: Array.isArray(dto.tools_used) ? dto.tools_used : [],
    warnings: Array.isArray(dto.warnings) ? dto.warnings : [],
    isSimulatedData: dto.is_simulated_data,
    model: dto.model,
  };
}

export function mapHistoryDtoToChatMessages(
  history: AgentConversationHistoryDto
): ChatMessage[] {
  const sorted = [...history.messages].sort(
    (a, b) => a.sequence_number - b.sequence_number
  );

  return sorted
    .filter((m) => m.role === 'user' || m.role === 'assistant')
    .map((m) => {
      if (m.role === 'user') {
        return {
          id: m.id,
          sender: 'user',
          timestamp: formatIsoTimestamp(m.created_at),
          text: m.content,
        };
      }
      const payload = m.structured_payload || {};
      return {
        id: m.id,
        sender: 'assistant',
        timestamp: formatIsoTimestamp(m.created_at),
        text: m.content,
        dataAsOf: payload.data_as_of,
        currencyBreakdown: mapBreakdownDtos(payload.currency_breakdown),
        citations: mapCitationDtos(payload.citations),
        toolsUsed: Array.isArray(m.tools_used)
          ? m.tools_used
          : Array.isArray(payload.tools_used)
            ? payload.tools_used
            : [],
        warnings: Array.isArray(payload.warnings) ? payload.warnings : [],
        isSimulatedData: payload.is_simulated_data,
        model: payload.model,
      };
    });
}

export async function sendAgentChatMessage(
  params: { message: string; conversationId?: string | null },
  options?: { signal?: AbortSignal; timeoutMs?: number }
): Promise<AgentChatResponseDto> {
  const trimmed = params.message.trim();
  if (!trimmed) {
    throw new ApiError(422, 'Please enter a non-empty question for Finora.');
  }

  const requestBody: AgentChatRequestDto = {
    message: trimmed,
    ...(isValidUuid(params.conversationId)
      ? { conversation_id: params.conversationId }
      : {}),
  };

  const timeoutMs = options?.timeoutMs ?? DEFAULT_AGENT_TIMEOUT_MS;
  const controller = new AbortController();
  let timedOut = false;

  const onExternalAbort = () => controller.abort();
  if (options?.signal) {
    if (options.signal.aborted) {
      controller.abort();
    } else {
      options.signal.addEventListener('abort', onExternalAbort, { once: true });
    }
  }

  const timer = setTimeout(() => {
    timedOut = true;
    controller.abort();
  }, timeoutMs);

  try {
    return await apiRequest<AgentChatResponseDto>('/api/v1/agent/chat', {
      method: 'POST',
      body: JSON.stringify(requestBody),
      signal: controller.signal,
    });
  } catch (err) {
    if (timedOut) {
      throw new ApiError(
        408,
        `Local AI inference exceeded ${Math.round(timeoutMs / 1000)}s and timed out. Please retry.`
      );
    }
    throw err;
  } finally {
    clearTimeout(timer);
    if (options?.signal) {
      options.signal.removeEventListener('abort', onExternalAbort);
    }
  }
}

export async function fetchAgentConversationHistory(
  conversationId: string,
  signal?: AbortSignal
): Promise<AgentConversationHistoryDto> {
  if (!isValidUuid(conversationId)) {
    throw new ApiError(422, 'Invalid conversation identifier.');
  }
  return apiRequest<AgentConversationHistoryDto>(
    `/api/v1/agent/conversations/${conversationId}`,
    { method: 'GET', signal }
  );
}
