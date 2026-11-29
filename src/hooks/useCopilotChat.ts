import { useCallback, useEffect, useRef, useState } from 'react';
import {
  clearStoredConversationId,
  fetchAgentConversationHistory,
  getStoredConversationId,
  mapAgentResponseToChatMessage,
  mapHistoryDtoToChatMessages,
  sendAgentChatMessage,
  setStoredConversationId,
} from '../api/agent';
import { ApiError } from '../api/client';
import { ChatMessage } from '../types';

export function buildWelcomeMessage(reset = false): ChatMessage {
  return {
    id: reset ? `welcome-reset-${Date.now()}` : 'welcome-1',
    sender: 'assistant',
    timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
    text: reset
      ? "Started a new conversation session. Ask any read-only question about Meridian Textiles' invoices, overdue balances, FX rates, or cash flow forecast."
      : "Hello Arjun. I am your Finora AI Co-Pilot powered locally by Ollama (qwen3:4b-instruct) over PostgreSQL snapshot records. What would you like to inspect today?",
  };
}

export interface CopilotErrorState {
  message: string;
  failedQuery: string;
}

export interface CopilotChatController {
  conversationId: string | null;
  messages: ChatMessage[];
  inputQuery: string;
  setInputQuery: (value: string) => void;
  isSending: boolean;
  isLoadingHistory: boolean;
  errorState: CopilotErrorState | null;
  historyNotice: string | null;
  sendMessage: (overrideText?: string) => Promise<void>;
  retryFailedMessage: () => Promise<void>;
  dismissError: () => void;
  startNewConversation: () => void;
}

export function useCopilotChat(): CopilotChatController {
  const [conversationId, setConversationId] = useState<string | null>(() =>
    getStoredConversationId()
  );
  const [messages, setMessages] = useState<ChatMessage[]>(() => [buildWelcomeMessage(false)]);
  const [inputQuery, setInputQuery] = useState<string>('');
  const [isSending, setIsSending] = useState<boolean>(false);
  const [isLoadingHistory, setIsLoadingHistory] = useState<boolean>(false);
  const [errorState, setErrorState] = useState<CopilotErrorState | null>(null);
  const [historyNotice, setHistoryNotice] = useState<string | null>(null);

  const isInFlightRef = useRef<boolean>(false);
  const requestAbortRef = useRef<AbortController | null>(null);
  const sessionEpochRef = useRef<number>(0);

  // Restore saved session conversation from PostgreSQL on initial mount (StrictMode safe)
  useEffect(() => {
    const savedId = getStoredConversationId();
    if (!savedId) return;

    const controller = new AbortController();
    const epochAtStart = sessionEpochRef.current;
    setIsLoadingHistory(true);
    setHistoryNotice(null);

    fetchAgentConversationHistory(savedId, controller.signal)
      .then((history) => {
        if (controller.signal.aborted || sessionEpochRef.current !== epochAtStart) return;
        const restored = mapHistoryDtoToChatMessages(history);
        setConversationId(history.conversation_id);
        setMessages(restored.length > 0 ? restored : [buildWelcomeMessage(false)]);
      })
      .catch((err) => {
        if (
          controller.signal.aborted ||
          (err instanceof DOMException && err.name === 'AbortError') ||
          sessionEpochRef.current !== epochAtStart
        ) {
          return;
        }
        if (err instanceof ApiError && (err.status === 404 || err.status === 422)) {
          clearStoredConversationId();
          setConversationId(null);
          setMessages([buildWelcomeMessage(false)]);
          setHistoryNotice(
            'Previous conversation session was not found on the server; started a fresh session.'
          );
          return;
        }
        const detail =
          err instanceof Error
            ? err.message
            : 'Unable to restore previous conversation history.';
        setHistoryNotice(detail);
      })
      .finally(() => {
        if (!controller.signal.aborted && sessionEpochRef.current === epochAtStart) {
          setIsLoadingHistory(false);
        }
      });

    return () => controller.abort();
  }, []);

  // Abort any active chat request only when the whole app unmounts
  useEffect(() => {
    return () => {
      requestAbortRef.current?.abort();
    };
  }, []);

  const executeSend = useCallback(
    async (rawText: string, appendUserBubble: boolean) => {
      const trimmed = rawText.trim();
      if (!trimmed || isInFlightRef.current) return;

      isInFlightRef.current = true;
      setIsSending(true);
      setErrorState(null);
      setHistoryNotice(null);

      const epochAtSend = sessionEpochRef.current;
      const targetConversationId = conversationId;
      const controller = new AbortController();
      requestAbortRef.current = controller;

      if (appendUserBubble) {
        const userMessage: ChatMessage = {
          id: `user-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
          sender: 'user',
          timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
          text: trimmed,
        };
        setMessages((prev) => [...prev, userMessage]);
        setInputQuery('');
      }

      try {
        const dto = await sendAgentChatMessage(
          { message: trimmed, conversationId: targetConversationId },
          { signal: controller.signal }
        );
        if (controller.signal.aborted || sessionEpochRef.current !== epochAtSend) {
          return;
        }
        setStoredConversationId(dto.conversation_id);
        setConversationId(dto.conversation_id);
        const assistantMessage = mapAgentResponseToChatMessage(dto);
        setMessages((prev) => [...prev, assistantMessage]);
      } catch (err) {
        if (
          controller.signal.aborted &&
          sessionEpochRef.current !== epochAtSend
        ) {
          return;
        }
        if (err instanceof ApiError && err.status === 404) {
          clearStoredConversationId();
          setConversationId(null);
          setErrorState({
            message:
              'The active conversation was not found on the server and has been reset. Click Retry Question to start a fresh thread.',
            failedQuery: trimmed,
          });
          return;
        }
        const friendlyMessage =
          err instanceof Error
            ? err.message
            : 'Unable to reach the local Ollama AI service. Please retry.';
        setErrorState({ message: friendlyMessage, failedQuery: trimmed });
      } finally {
        if (requestAbortRef.current === controller) {
          requestAbortRef.current = null;
        }
        if (sessionEpochRef.current === epochAtSend) {
          isInFlightRef.current = false;
          setIsSending(false);
        }
      }
    },
    [conversationId]
  );

  const sendMessage = useCallback(
    async (overrideText?: string) => {
      const candidate = overrideText ?? inputQuery;
      await executeSend(candidate, true);
    },
    [executeSend, inputQuery]
  );

  const retryFailedMessage = useCallback(async () => {
    if (!errorState || isInFlightRef.current) return;
    // Reuse the user bubble already displayed rather than duplicating it
    await executeSend(errorState.failedQuery, false);
  }, [errorState, executeSend]);

  const dismissError = useCallback(() => {
    setErrorState(null);
  }, []);

  const startNewConversation = useCallback(() => {
    sessionEpochRef.current += 1;
    requestAbortRef.current?.abort();
    requestAbortRef.current = null;
    isInFlightRef.current = false;

    clearStoredConversationId();
    setConversationId(null);
    setMessages([buildWelcomeMessage(true)]);
    setInputQuery('');
    setIsSending(false);
    setIsLoadingHistory(false);
    setErrorState(null);
    setHistoryNotice(null);
  }, []);

  return {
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
  };
}
