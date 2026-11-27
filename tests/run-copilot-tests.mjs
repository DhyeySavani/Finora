import assert from 'node:assert/strict';
import { mkdirSync, mkdtempSync, rmSync } from 'node:fs';
import { join } from 'node:path';
import test from 'node:test';
import { pathToFileURL } from 'node:url';
import esbuild from 'esbuild';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';

const cacheParent = join(process.cwd(), 'node_modules', '.cache');
mkdirSync(cacheParent, { recursive: true });
const tempDir = mkdtempSync(join(cacheParent, 'finora-fe-test-'));

await esbuild.build({
  entryPoints: [
    'src/api/agent.ts',
    'src/api/documents.ts',
    'src/components/screens/CopilotScreen.tsx',
    'src/components/screens/DocumentsScreen.tsx',
    'src/components/screens/FXRiskScreen.tsx',
    'src/components/screens/InvoicesScreen.tsx',
  ],
  outdir: tempDir,
  bundle: true,
  platform: 'node',
  packages: 'external',
  format: 'esm',
  define: {
    'import.meta.env.VITE_API_BASE_URL': JSON.stringify('http://127.0.0.1:8000'),
  },
});

const agentMod = await import(pathToFileURL(join(tempDir, 'api/agent.js')).href);
const documentsMod = await import(pathToFileURL(join(tempDir, 'api/documents.js')).href);
const copilotMod = await import(
  pathToFileURL(join(tempDir, 'components/screens/CopilotScreen.js')).href
);
const documentsScreenMod = await import(
  pathToFileURL(join(tempDir, 'components/screens/DocumentsScreen.js')).href
);
const fxRiskScreenMod = await import(
  pathToFileURL(join(tempDir, 'components/screens/FXRiskScreen.js')).href
);
const invoicesScreenMod = await import(
  pathToFileURL(join(tempDir, 'components/screens/InvoicesScreen.js')).href
);

test.after(() => {
  rmSync(tempDir, { recursive: true, force: true });
});

function installMockSessionStorage() {
  const store = new Map();
  globalThis.window = {
    sessionStorage: {
      getItem: (k) => (store.has(k) ? store.get(k) : null),
      setItem: (k, v) => {
        store.set(k, String(v));
      },
      removeItem: (k) => {
        store.delete(k);
      },
    },
  };
  return store;
}

test('formatDecimalCurrencyDisplay preserves arbitrary precision without float drift', () => {
  assert.equal(agentMod.formatDecimalCurrencyDisplay('USD', '18600.00'), 'USD 18,600.00');
  assert.equal(agentMod.formatDecimalCurrencyDisplay('INR', '1581000.00'), 'INR 1,581,000.00');
  assert.equal(
    agentMod.formatDecimalCurrencyDisplay('USD', '10000000000000000.55'),
    'USD 10,000,000,000,000,000.55'
  );
});

test('sessionStorage rejects malformed conversation IDs and keeps valid UUIDs', () => {
  const store = installMockSessionStorage();
  const validId = '92469063-0fa1-447d-9494-dbfbe74a19ff';

  store.set(agentMod.AGENT_CONVERSATION_STORAGE_KEY, 'not-a-uuid');
  assert.equal(agentMod.getStoredConversationId(), null);
  assert.equal(store.has(agentMod.AGENT_CONVERSATION_STORAGE_KEY), false);

  agentMod.setStoredConversationId(validId);
  assert.equal(agentMod.getStoredConversationId(), validId);

  agentMod.clearStoredConversationId();
  assert.equal(agentMod.getStoredConversationId(), null);
});

test('sendAgentChatMessage sends typed POST /chat payload and reuses conversation_id', async () => {
  const calls = [];
  const origFetch = globalThis.fetch;
  const convId = '92469063-0fa1-447d-9494-dbfbe74a19ff';

  globalThis.fetch = async (url, init) => {
    calls.push({ url, method: init.method, body: JSON.parse(init.body) });
    return new Response(
      JSON.stringify({
        conversation_id: convId,
        answer: 'There are 3 overdue invoices.',
        data_as_of: '2026-10-26',
        currency_breakdown: [
          {
            currency: 'USD',
            amount: '18600.00',
            invoice_count: 3,
            rate_to_inr: '85.000000',
            rate_effective_date: '2026-10-26',
          },
        ],
        tools_used: ['get_overdue_invoices'],
        warnings: [],
        is_simulated_data: true,
        model: 'qwen3:4b-instruct',
        created_at: '2026-11-26T18:35:56.746276Z',
      }),
      { status: 200, headers: { 'Content-Type': 'application/json' } }
    );
  };

  try {
    const res1 = await agentMod.sendAgentChatMessage({
      message: 'How many overdue invoices are there?',
      conversationId: null,
    });
    assert.equal(res1.conversation_id, convId);
    assert.equal(calls[0].url, 'http://127.0.0.1:8000/api/v1/agent/chat');
    assert.deepEqual(calls[0].body, { message: 'How many overdue invoices are there?' });

    await agentMod.sendAgentChatMessage({
      message: 'What is their total?',
      conversationId: convId,
    });
    assert.deepEqual(calls[1].body, {
      message: 'What is their total?',
      conversation_id: convId,
    });
  } finally {
    globalThis.fetch = origFetch;
  }
});

test('fetchAgentConversationHistory validates UUID and sorts persisted turns chronologically', async () => {
  await assert.rejects(
    () => agentMod.fetchAgentConversationHistory('malformed-id'),
    (err) => err.status === 422
  );

  const origFetch = globalThis.fetch;
  const convId = '92469063-0fa1-447d-9494-dbfbe74a19ff';
  globalThis.fetch = async (url) => {
    assert.equal(url, `http://127.0.0.1:8000/api/v1/agent/conversations/${convId}`);
    return new Response(
      JSON.stringify({
        conversation_id: convId,
        title: 'Overdue check',
        created_at: '2026-11-26T18:35:56Z',
        updated_at: '2026-11-26T18:36:30Z',
        messages: [
          {
            id: 'm2',
            role: 'assistant',
            content: 'There are 3 overdue invoices.',
            tools_used: ['get_overdue_invoices'],
            structured_payload: {
              data_as_of: '2026-10-26',
              currency_breakdown: [
                {
                  currency: 'USD',
                  amount: '18600.00',
                  invoice_count: 3,
                  rate_to_inr: null,
                  rate_effective_date: null,
                },
              ],
              warnings: ['Test warning'],
              is_simulated_data: true,
              model: 'qwen3:4b-instruct',
            },
            sequence_number: 2,
            created_at: '2026-11-26T18:35:58Z',
          },
          {
            id: 'm1',
            role: 'user',
            content: 'How many overdue invoices are there?',
            tools_used: null,
            structured_payload: null,
            sequence_number: 1,
            created_at: '2026-11-26T18:35:56Z',
          },
        ],
      }),
      { status: 200, headers: { 'Content-Type': 'application/json' } }
    );
  };

  try {
    const history = await agentMod.fetchAgentConversationHistory(convId);
    const mapped = agentMod.mapHistoryDtoToChatMessages(history);
    assert.equal(mapped.length, 2);
    assert.equal(mapped[0].sender, 'user');
    assert.equal(mapped[1].sender, 'assistant');
    assert.equal(mapped[1].dataAsOf, '2026-10-26');
    assert.equal(mapped[1].currencyBreakdown[0].currency, 'USD');
    assert.equal(mapped[1].currencyBreakdown[0].rateToInr, null);
    assert.deepEqual(mapped[1].warnings, ['Test warning']);
  } finally {
    globalThis.fetch = origFetch;
  }
});

test('sendAgentChatMessage handles CPU timeouts and HTTP failures cleanly', async () => {
  const origFetch = globalThis.fetch;

  // Timeout simulation via AbortSignal listener
  globalThis.fetch = (_url, init) =>
    new Promise((_resolve, reject) => {
      init.signal.addEventListener('abort', () => {
        const err = new Error('Aborted');
        err.name = 'AbortError';
        reject(err);
      });
    });

  try {
    await assert.rejects(
      () => agentMod.sendAgentChatMessage({ message: 'Slow prompt' }, { timeoutMs: 25 }),
      (err) => err.status === 408 && err.message.includes('timed out')
    );

    // Backend 503 Unavailable
    globalThis.fetch = async () =>
      new Response(JSON.stringify({ detail: 'Local Ollama service is unavailable.' }), {
        status: 503,
        headers: { 'Content-Type': 'application/json' },
      });

    await assert.rejects(
      () => agentMod.sendAgentChatMessage({ message: 'Check balances' }),
      (err) => err.status === 503 && err.message.includes('unavailable')
    );
  } finally {
    globalThis.fetch = origFetch;
  }
});

test('CopilotScreen renders validated figures, loading guard, warnings, and error retry state', () => {
  const CopilotScreen = copilotMod.CopilotScreen;

  // 1. Validated financial card + active sending lock against duplicate submissions
  const loadingHtml = renderToStaticMarkup(
    React.createElement(CopilotScreen, {
      chat: {
        conversationId: '92469063-0fa1-447d-9494-dbfbe74a19ff',
        messages: [
          {
            id: 'u1',
            sender: 'user',
            timestamp: '10:00 AM',
            text: 'How many overdue invoices are there?',
          },
          {
            id: 'a1',
            sender: 'assistant',
            timestamp: '10:01 AM',
            text: 'Verified financial summary: Overdue invoices: 3 totaling USD 18,600.00.',
            dataAsOf: '2026-10-26',
            isSimulatedData: true,
            toolsUsed: ['get_overdue_invoices'],
            model: 'qwen3:4b-instruct',
            warnings: ['Narrative currency label sanitized against PostgreSQL records.'],
            currencyBreakdown: [
              {
                currency: 'USD',
                amount: '18600.00',
                invoiceCount: 3,
                rateToInr: '85.000000',
                rateEffectiveDate: '2026-10-26',
              },
            ],
          },
        ],
        inputQuery: '',
        setInputQuery: () => {},
        isSending: true,
        isLoadingHistory: false,
        errorState: null,
        historyNotice: null,
        sendMessage: async () => {},
        retryFailedMessage: async () => {},
        dismissError: () => {},
        startNewConversation: () => {},
      },
    })
  );

  assert.match(loadingHtml, /USD 18,600\.00/);
  assert.match(loadingHtml, /As of 2026-10-26/);
  assert.match(loadingHtml, /Simulated Snapshot/);
  assert.match(loadingHtml, /get_overdue_invoices/);
  assert.match(loadingHtml, /FX Rate: 1 USD = 85\.000000 INR \(2026-10-26\)/);
  assert.match(loadingHtml, /Narrative currency label sanitized/);
  assert.match(loadingHtml, /Waiting for local Ollama AI response/);
  assert.match(loadingHtml, />Waiting\.\.\.</);
  assert.doesNotMatch(loadingHtml, /Prototype Assistant/);

  // 2. Failed request renders preserved query + Retry Question action
  const errorHtml = renderToStaticMarkup(
    React.createElement(CopilotScreen, {
      chat: {
        conversationId: null,
        messages: [
          {
            id: 'u2',
            sender: 'user',
            timestamp: '10:02 AM',
            text: 'Summarize cash flow forecast',
          },
        ],
        inputQuery: '',
        setInputQuery: () => {},
        isSending: false,
        isLoadingHistory: false,
        errorState: {
          message: 'Local AI inference exceeded 135s and timed out. Please retry.',
          failedQuery: 'Summarize cash flow forecast',
        },
        historyNotice: null,
        sendMessage: async () => {},
        retryFailedMessage: async () => {},
        dismissError: () => {},
        startNewConversation: () => {},
      },
    })
  );

  assert.match(errorHtml, /Local AI Request Failed/);
  assert.match(errorHtml, /Retry Question/);
  assert.match(errorHtml, /Summarize cash flow forecast/);
});

test('validateLocalDocumentFile, uploadTradeDocument, searchTradeDocuments, and citation mapping work properly', async () => {
  // 1. File validation (extension, empty, max bytes)
  assert.equal(
    documentsMod.validateLocalDocumentFile({ name: 'guide.pdf', size: 2048 }),
    null
  );
  assert.equal(
    documentsMod.validateLocalDocumentFile({ name: 'notes.md', size: 120 }),
    null
  );
  assert.match(
    documentsMod.validateLocalDocumentFile({ name: 'bad.exe', size: 128 }),
    /Unsupported file format/
  );
  assert.match(
    documentsMod.validateLocalDocumentFile({ name: 'empty.txt', size: 0 }),
    /Selected file is empty/
  );
  assert.match(
    documentsMod.validateLocalDocumentFile({
      name: 'huge.pdf',
      size: documentsMod.MAX_DOCUMENT_UPLOAD_BYTES + 1,
    }),
    /5 MB upload limit/
  );

  // 2. uploadTradeDocument uses FormData and does NOT force Content-Type: application/json
  const origFetch = globalThis.fetch;
  const requests = [];
  const docId = '11111111-1111-4111-8111-111111111111';
  const chunkId = '22222222-2222-4222-8222-222222222222';

  globalThis.fetch = async (url, init) => {
    requests.push({ url, init });
    if (url.endsWith('/api/v1/documents/upload')) {
      return new Response(
        JSON.stringify({
          document: {
            id: docId,
            external_id: 'upl-01',
            name: 'Meridian Export Guide',
            doc_type: 'Policy Guide',
            customer_id: null,
            customer_name: 'Meridian Textiles',
            shipment_ref: 'ALL-EXPORT',
            origin_port: 'Mumbai',
            destination_port: 'Rotterdam',
            status: 'Complete',
            last_updated: '2026-10-26',
            deadline_date: '2026-12-31',
            issuing_authority: 'Finora Desk',
            notes: 'Demo doc',
            source_filename: '01_meridian_export_payment_terms_guide.pdf',
            mime_type: 'application/pdf',
            file_size_bytes: 1234,
            content_hash: 'abc123',
            indexing_status: 'indexed',
            indexing_error: null,
            page_count: 2,
            chunk_count: 4,
            is_demo_document: true,
            indexed_at: '2026-11-26T19:00:00Z',
          },
          chunks_created: 4,
          duplicate_skipped: false,
          embedding_model: 'nomic-embed-text',
          embedding_dimensions: 768,
          message: 'Uploaded and indexed successfully.',
        }),
        { status: 201, headers: { 'Content-Type': 'application/json' } }
      );
    }
    return new Response(
      JSON.stringify({
        query: 'Meridian overdue escalation',
        embedding_model: 'nomic-embed-text',
        total_hits: 1,
        hits: [
          {
            chunk_id: chunkId,
            document_id: docId,
            document_name: 'Meridian Export Guide',
            source_filename: '01_meridian_export_payment_terms_guide.pdf',
            doc_type: 'Policy Guide',
            customer_id: null,
            customer_name: 'Meridian Textiles',
            shipment_ref: 'ALL-EXPORT',
            chunk_index: 1,
            page_number: 2,
            section_title: 'Overdue Payment Escalation',
            chunk_text: 'Invoices overdue past 15 days trigger second notice.',
            excerpt: 'Invoices overdue past 15 days trigger second notice.',
            similarity_score: 0.87,
            is_demo_document: true,
          },
        ],
      }),
      { status: 200, headers: { 'Content-Type': 'application/json' } }
    );
  };

  try {
    const file = new File(['hello policy'], '01_meridian_export_payment_terms_guide.pdf', {
      type: 'application/pdf',
    });
    const uploaded = await documentsMod.uploadTradeDocument({
      file,
      docType: 'Policy Guide',
    });
    assert.equal(uploaded.chunksCreated, 4);
    assert.equal(uploaded.document.indexingStatus, 'indexed');
    assert.ok(requests[0].init.body instanceof FormData);
    const hdrs = new Headers(requests[0].init.headers);
    assert.equal(hdrs.has('Content-Type'), false);

    const searched = await documentsMod.searchTradeDocuments({
      query: 'Meridian overdue escalation',
      topK: 4,
    });
    assert.equal(searched.total_hits, 1);
    assert.equal(searched.hits[0].page_number, 2);
  } finally {
    globalThis.fetch = origFetch;
  }

  // 3. Agent citation mapping in mapAgentResponseToChatMessage
  const mappedMsg = agentMod.mapAgentResponseToChatMessage({
    conversation_id: '92469063-0fa1-447d-9494-dbfbe74a19ff',
    answer: 'Overdue invoices trigger escalation at 15 and 30 days.',
    data_as_of: '2026-10-26',
    currency_breakdown: [],
    citations: [
      {
        document_id: docId,
        chunk_id: chunkId,
        document_name: 'Meridian Export Guide',
        source_filename: '01_meridian_export_payment_terms_guide.pdf',
        doc_type: 'Policy Guide',
        chunk_index: 1,
        page_number: 2,
        section_title: 'Overdue Payment Escalation',
        excerpt: 'Invoices overdue past 15 days trigger second notice.',
        similarity_score: 0.87,
        is_demo_document: true,
      },
    ],
    tools_used: ['search_trade_documents'],
    warnings: [],
    is_simulated_data: true,
    model: 'qwen3:4b-instruct',
    created_at: '2026-11-26T19:00:00Z',
  });
  assert.equal(mappedMsg.citations.length, 1);
  assert.equal(mappedMsg.citations[0].sourceFilename, '01_meridian_export_payment_terms_guide.pdf');
  assert.equal(mappedMsg.citations[0].pageNumber, 2);
});

test('CopilotScreen renders Verified Document Sources and View Document in Finora action', () => {
  const CopilotScreen = copilotMod.CopilotScreen;
  const ragHtml = renderToStaticMarkup(
    React.createElement(CopilotScreen, {
      chat: {
        conversationId: '92469063-0fa1-447d-9494-dbfbe74a19ff',
        messages: [
          {
            id: 'a-rag',
            sender: 'assistant',
            timestamp: '10:05 AM',
            text: 'Meridian Textiles escalates at 15 and 30 days overdue.',
            dataAsOf: '2026-10-26',
            isSimulatedData: true,
            toolsUsed: ['search_trade_documents'],
            model: 'qwen3:4b-instruct',
            warnings: [],
            currencyBreakdown: [],
            citations: [
              {
                documentId: '11111111-1111-4111-8111-111111111111',
                chunkId: '22222222-2222-4222-8222-222222222222',
                documentName: 'Meridian Export Guide',
                sourceFilename: '01_meridian_export_payment_terms_guide.pdf',
                docType: 'Policy Guide',
                chunkIndex: 1,
                pageNumber: 2,
                sectionTitle: 'Overdue Payment Escalation',
                excerpt: 'Past 30 days overdue triggers credit hold review.',
                similarityScore: 0.88,
                isDemoDocument: true,
              },
            ],
          },
        ],
        inputQuery: '',
        setInputQuery: () => {},
        isSending: false,
        isLoadingHistory: false,
        errorState: null,
        historyNotice: null,
        sendMessage: async () => {},
        retryFailedMessage: async () => {},
        dismissError: () => {},
        startNewConversation: () => {},
      },
      onNavigate: () => {},
    })
  );

  assert.match(ragHtml, /Verified Document Sources/);
  assert.match(ragHtml, /01_meridian_export_payment_terms_guide\.pdf/);
  assert.match(ragHtml, /Page 2/);
  assert.match(ragHtml, /Overdue Payment Escalation/);
  assert.match(ragHtml, /View Document in Finora/);
  assert.match(ragHtml, /Demo Doc/);
});

test('DocumentsScreen renders real indexing badges, API error Retry state, and no static fallback on failure', () => {
  const DocumentsScreen = documentsScreenMod.DocumentsScreen;

  // Error state without seeded fake fallback
  const errHtml = renderToStaticMarkup(
    React.createElement(DocumentsScreen, {
      documents: [],
      isLoading: false,
      error: 'Database API unreachable on port 8000',
      onRefreshDocuments: () => {},
      onSelectDocument: () => {},
      onUpdateStatus: () => {},
    })
  );
  assert.match(errHtml, /Unable to Load Trade Documents from PostgreSQL/);
  assert.match(errHtml, /Retry/);

  // Real indexed + needs_ocr document states
  const docsHtml = renderToStaticMarkup(
    React.createElement(DocumentsScreen, {
      documents: [
        {
          id: 'doc-uuid-1',
          name: 'Meridian Export Payment Guide',
          type: 'Policy Guide',
          shipmentRef: 'ALL-EXPORT',
          originPort: 'Mumbai',
          destinationPort: 'Rotterdam',
          status: 'Complete',
          lastUpdated: '2026-10-26',
          deadlineDate: '2026-12-31',
          issuingAuthority: 'Finora Trade Desk',
          notes: 'Synthetic demo document',
          indexingStatus: 'indexed',
          chunkCount: 4,
          sourceFilename: '01_meridian_export_payment_terms_guide.pdf',
          isDemoDocument: true,
        },
        {
          id: 'doc-uuid-2',
          name: 'Scanned Packing List',
          type: 'Packing List',
          shipmentRef: 'SHP-900',
          originPort: 'Mumbai',
          destinationPort: 'Hamburg',
          status: 'Pending',
          lastUpdated: '2026-10-26',
          deadlineDate: '2026-11-15',
          issuingAuthority: 'Port Customs',
          notes: 'Scanned image PDF',
          indexingStatus: 'needs_ocr',
          chunkCount: 0,
          sourceFilename: 'scanned.pdf',
          isDemoDocument: false,
        },
      ],
      isLoading: false,
      error: null,
      onRefreshDocuments: () => {},
      onSelectDocument: () => {},
      onUpdateStatus: () => {},
    })
  );
  assert.match(docsHtml, /Indexed \(4 chunks\)/);
  assert.match(docsHtml, /Needs OCR/);
  assert.match(docsHtml, /Upload Demo Document for Local RAG/);
  assert.match(docsHtml, /Semantic Document Search/);
});

test('FXRiskScreen renders PostgreSQL exposure data, error state retry, and empty guard safely', () => {
  const FXRiskScreen = fxRiskScreenMod.FXRiskScreen;

  const errHtml = renderToStaticMarkup(
    React.createElement(FXRiskScreen, {
      fxRecords: [],
      isLoading: false,
      error: 'Unable to reach Finora backend API',
      asOfDate: null,
      onRetry: () => {},
    })
  );
  assert.match(errHtml, /Unable to Load FX Exposure Data from PostgreSQL/);
  assert.match(errHtml, /Retry Load/);

  const emptyHtml = renderToStaticMarkup(
    React.createElement(FXRiskScreen, {
      fxRecords: [],
      isLoading: false,
      error: null,
      asOfDate: '2026-10-26',
    })
  );
  assert.match(emptyHtml, /No FX exposure records available/);

  const liveHtml = renderToStaticMarkup(
    React.createElement(FXRiskScreen, {
      fxRecords: [
        {
          currency: 'USD',
          symbol: '$',
          exposureAmount: 58000,
          illustrativeRate: 85,
          inrEquivalent: 4930000,
          inrLakh: 49.3,
          previousExposureAmount: 0,
          sharePercent: 60.7,
        },
      ],
      isLoading: false,
      error: null,
      asOfDate: '2026-10-26',
    })
  );
  assert.match(liveHtml, /PostgreSQL Live • As of 2026-10-26/);
  assert.doesNotMatch(liveHtml, /Infinity|NaN/);
  assert.match(liveHtml, /Sensitivity Projection Results/);
});

test('InvoicesScreen uses semantic sort buttons and accessible filter labels', () => {
  const InvoicesScreen = invoicesScreenMod.InvoicesScreen;
  const html = renderToStaticMarkup(
    React.createElement(InvoicesScreen, {
      refreshTrigger: 0,
      isUpdatingStatus: false,
      onSelectInvoice: () => {},
      onRequestMarkAsPaid: () => {},
    })
  );
  assert.match(html, /aria-label="Search invoices by customer, invoice ID, or shipment"/);
  assert.match(html, /id="invoice-status-filter"/);
  assert.match(html, /id="invoice-currency-filter"/);
});
