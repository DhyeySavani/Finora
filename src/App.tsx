import React, { useState, useEffect, useCallback } from 'react';
import { 
  NavigationTab, 
  Invoice, 
  InvoiceStatus,
  TradeDocument, 
  AlertItem, 
  FXExposureRecord
} from './types';
import { 
  INITIAL_ALERTS
} from './data/mockData';
import { fetchInvoices, fetchInvoiceById, updateInvoiceStatus } from './api/invoices';
import { fetchOverview } from './api/dashboard';
import { fetchDocumentDetail, fetchDocuments } from './api/documents';
import { useCopilotChat } from './hooks/useCopilotChat';
import { Sidebar } from './components/common/Sidebar';
import { Header } from './components/common/Header';
import { ToastContainer, ToastMessage } from './components/common/Toast';
import { ConfirmationModal } from './components/common/ConfirmationModal';
import { InvoiceDetailModal } from './components/screens/InvoiceDetailModal';
import { DocumentDetailModal } from './components/screens/DocumentDetailModal';

// Screens
import { OverviewScreen } from './components/screens/OverviewScreen';
import { InvoicesScreen } from './components/screens/InvoicesScreen';
import { FXRiskScreen } from './components/screens/FXRiskScreen';
import { CashFlowScreen } from './components/screens/CashFlowScreen';
import { DocumentsScreen } from './components/screens/DocumentsScreen';
import { CopilotScreen } from './components/screens/CopilotScreen';

export function App() {
  const [currentTab, setCurrentTab] = useState<NavigationTab>('overview');
  const [invoices, setInvoices] = useState<Invoice[]>([]);
  const [invoicesLoading, setInvoicesLoading] = useState<boolean>(true);
  const [invoicesError, setInvoicesError] = useState<string | null>(null);
  const [invoiceRefreshKey, setInvoiceRefreshKey] = useState<number>(0);
  const [isUpdatingInvoiceStatus, setIsUpdatingInvoiceStatus] = useState<boolean>(false);
  const [documents, setDocuments] = useState<TradeDocument[]>([]);
  const [documentsLoading, setDocumentsLoading] = useState<boolean>(true);
  const [documentsError, setDocumentsError] = useState<string | null>(null);
  const [alerts, setAlerts] = useState<AlertItem[]>(INITIAL_ALERTS);
  const [toasts, setToasts] = useState<ToastMessage[]>([]);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  // Modal states
  const [selectedInvoice, setSelectedInvoice] = useState<Invoice | null>(null);
  const [selectedDocument, setSelectedDocument] = useState<TradeDocument | null>(null);
  const [invoiceToConfirmPay, setInvoiceToConfirmPay] = useState<Invoice | null>(null);
  const [fxExposures, setFxExposures] = useState<FXExposureRecord[]>([]);
  const [fxLoading, setFxLoading] = useState<boolean>(true);
  const [fxError, setFxError] = useState<string | null>(null);
  const [fxAsOfDate, setFxAsOfDate] = useState<string | null>(null);
  const copilotChat = useCopilotChat();

  // Overdue and missing counts for badges
  const overdueCount = invoices.filter((i) => i.status === 'Overdue').length;
  const missingDocsCount = documents.filter((d) => d.status === 'Missing').length;

  const addToast = useCallback((
    type: 'success' | 'warning' | 'info' | 'error',
    title: string,
    message: string,
    onUndo?: () => void,
    undoLabel?: string
  ) => {
    const newToast: ToastMessage = {
      id: `toast-${Date.now()}-${Math.random()}`,
      type,
      title,
      message,
      onUndo,
      undoLabel,
    };
    setToasts((prev) => [...prev, newToast]);
  }, []);

  const syncOverdueAlertWithInvoices = useCallback((latestInvoices: Invoice[]) => {
    const northstar = latestInvoices.find(
      (inv) => inv.externalId === 'inv-1' || inv.invoiceNumber === 'INV-2026-089'
    );
    if (!northstar) return;
    if (northstar.status === 'Paid') {
      setAlerts((prev) => prev.filter((a) => a.id !== 'alert-1'));
    } else {
      const originalAlert = INITIAL_ALERTS.find((a) => a.id === 'alert-1');
      if (originalAlert) {
        setAlerts((prev) => (prev.some((a) => a.id === 'alert-1') ? prev : [originalAlert, ...prev]));
      }
    }
  }, []);

  const loadInvoices = useCallback(async (signal?: AbortSignal) => {
    setInvoicesLoading(true);
    setInvoicesError(null);
    try {
      const result = await fetchInvoices({ limit: 200 }, signal);
      setInvoices(result.items);
      syncOverdueAlertWithInvoices(result.items);
    } catch (err) {
      if ((err instanceof DOMException && err.name === 'AbortError') || signal?.aborted) return;
      const message =
        err instanceof Error ? err.message : 'Failed to load invoices from the backend API.';
      setInvoicesError(message);
    } finally {
      if (!signal?.aborted) {
        setInvoicesLoading(false);
      }
    }
  }, [syncOverdueAlertWithInvoices]);

  const syncDocumentsAlert = useCallback((latestDocs: TradeDocument[]) => {
    const certDoc = latestDocs.find((d) => d.externalId === 'doc-1' || d.id === 'doc-1');
    if (!certDoc) return;
    if (certDoc.status === 'Complete') {
      setAlerts((prev) => prev.filter((a) => a.id !== 'alert-3'));
    } else {
      const originalAlert = INITIAL_ALERTS.find((a) => a.id === 'alert-3');
      if (originalAlert) {
        setAlerts((prev) => (prev.some((a) => a.id === 'alert-3') ? prev : [...prev, originalAlert]));
      }
    }
  }, []);

  const loadDocuments = useCallback(async (signal?: AbortSignal) => {
    setDocumentsLoading(true);
    setDocumentsError(null);
    try {
      const result = await fetchDocuments(undefined, signal);
      setDocuments(result.items);
      syncDocumentsAlert(result.items);
    } catch (err) {
      if ((err instanceof DOMException && err.name === 'AbortError') || signal?.aborted) return;
      const message =
        err instanceof Error ? err.message : 'Failed to load trade documents from PostgreSQL.';
      setDocuments([]);
      setDocumentsError(message);
    } finally {
      if (!signal?.aborted) {
        setDocumentsLoading(false);
      }
    }
  }, [syncDocumentsAlert]);

  const loadFxOverview = useCallback(async (signal?: AbortSignal) => {
    setFxLoading(true);
    setFxError(null);
    try {
      const overview = await fetchOverview({}, signal);
      setFxExposures(overview.fxExposures);
      setFxAsOfDate(overview.convertedOutstanding?.conversion_date || overview.asOfDate);
    } catch (err) {
      if ((err instanceof DOMException && err.name === 'AbortError') || signal?.aborted) return;
      const message =
        err instanceof Error ? err.message : 'Failed to load FX exposure records from PostgreSQL.';
      setFxExposures([]);
      setFxError(message);
    } finally {
      if (!signal?.aborted) {
        setFxLoading(false);
      }
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    loadInvoices(controller.signal);
    loadDocuments(controller.signal);
    return () => controller.abort();
  }, [loadInvoices, loadDocuments]);

  useEffect(() => {
    const controller = new AbortController();
    loadFxOverview(controller.signal);
    return () => controller.abort();
  }, [loadFxOverview, invoiceRefreshKey]);

  const removeToast = (id: string) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
  };

  const handleSelectInvoice = useCallback(async (invoice: Invoice) => {
    setSelectedInvoice(invoice);
    try {
      const fresh = await fetchInvoiceById(invoice.id);
      setSelectedInvoice((current) => (current && current.id === fresh.id ? fresh : current));
    } catch (err) {
      const message = err instanceof Error ? err.message : 'Unable to refresh invoice details.';
      addToast('error', 'Failed to Refresh Invoice', message);
    }
  }, [addToast]);

  const handleNavigate = (tab: NavigationTab, relatedId?: string) => {
    setCurrentTab(tab);
    setMobileMenuOpen(false);
    if (tab === 'invoices' && relatedId) {
      const targetInvoice = invoices.find(
        (inv) => inv.id === relatedId || inv.externalId === relatedId
      );
      if (targetInvoice) {
        handleSelectInvoice(targetInvoice);
      }
    } else if (tab === 'documents' && relatedId) {
      const targetDoc = documents.find(
        (doc) => doc.id === relatedId || doc.externalId === relatedId
      );
      if (targetDoc) {
        setSelectedDocument(targetDoc);
      } else {
        fetchDocumentDetail(relatedId)
          .then((res) => {
            setSelectedDocument(res.document);
            setDocuments((prev) =>
              prev.some((d) => d.id === res.document.id) ? prev : [res.document, ...prev]
            );
          })
          .catch((err) => {
            const message =
              err instanceof Error ? err.message : 'Unable to load referenced document details.';
            addToast('error', 'Document Lookup Failed', message);
          });
      }
    }
  };

  // Mark as Paid Workflow with Confirmation, PostgreSQL Persistence & Undo (Rules 4, 5, 6)
  const handleRequestMarkAsPaid = (invoice: Invoice) => {
    setInvoiceToConfirmPay(invoice);
  };

  const handleUndoMarkAsPaid = async (
    invoiceId: string,
    revertToStatus: InvoiceStatus,
    invNumber: string,
    customer: string
  ) => {
    setIsUpdatingInvoiceStatus(true);
    try {
      const result = await updateInvoiceStatus(invoiceId, revertToStatus, true);
      if (selectedInvoice && selectedInvoice.id === invoiceId) {
        setSelectedInvoice(result.invoice);
      }
      await loadInvoices();
      setInvoiceRefreshKey((k) => k + 1);
      addToast(
        'info',
        'Action Undone',
        `Invoice ${invNumber} for ${customer} restored to ${revertToStatus} in PostgreSQL.`
      );
    } catch (err) {
      const message = err instanceof Error ? err.message : 'Unable to undo invoice settlement.';
      addToast('error', 'Undo Failed', message);
    } finally {
      setIsUpdatingInvoiceStatus(false);
    }
  };

  const handleConfirmMarkAsPaid = async () => {
    if (!invoiceToConfirmPay || isUpdatingInvoiceStatus) return;

    const targetInvoice = invoiceToConfirmPay;
    const targetId = targetInvoice.id;
    const invNumber = targetInvoice.invoiceNumber;
    const customer = targetInvoice.customer;
    const originalStatus = targetInvoice.status;

    setIsUpdatingInvoiceStatus(true);
    try {
      const result = await updateInvoiceStatus(targetId, 'Paid', true);
      if (selectedInvoice && selectedInvoice.id === targetId) {
        setSelectedInvoice(result.invoice);
      }
      setInvoiceToConfirmPay(null);
      await loadInvoices();
      setInvoiceRefreshKey((k) => k + 1);

      addToast(
        'success',
        'Invoice Reconciled as Paid',
        `Invoice ${invNumber} for ${customer} was updated to Paid in PostgreSQL (simulated demo action).`,
        () => handleUndoMarkAsPaid(targetId, originalStatus, invNumber, customer),
        'Undo Settlement'
      );
    } catch (err) {
      const message = err instanceof Error ? err.message : 'Failed to update invoice status.';
      addToast('error', 'Status Update Failed', message);
    } finally {
      setIsUpdatingInvoiceStatus(false);
    }
  };

  const handleRevertInvoiceStatus = async (invoice: Invoice) => {
    if (isUpdatingInvoiceStatus) return;

    const refDate = invoice.referenceDate || fxAsOfDate || '2026-10-26';
    const targetStatus: InvoiceStatus =
      invoice.externalId === 'inv-4'
        ? 'Due soon'
        : invoice.isPastDue || invoice.isOverdueByDate || invoice.dueDate < refDate
        ? 'Overdue'
        : 'Upcoming';

    setIsUpdatingInvoiceStatus(true);
    try {
      const result = await updateInvoiceStatus(invoice.id, targetStatus, true);
      if (selectedInvoice && selectedInvoice.id === invoice.id) {
        setSelectedInvoice(result.invoice);
      }
      await loadInvoices();
      setInvoiceRefreshKey((k) => k + 1);
      addToast(
        'info',
        'Invoice Status Reverted',
        `Invoice ${invoice.invoiceNumber} reverted from Paid to ${targetStatus} in PostgreSQL.`
      );
    } catch (err) {
      const message = err instanceof Error ? err.message : 'Failed to revert invoice status.';
      addToast('error', 'Revert Failed', message);
    } finally {
      setIsUpdatingInvoiceStatus(false);
    }
  };

  // Update Document Status Workflow with Undo (Rule 6)
  const handleUpdateDocumentStatus = (docId: string, newStatus: 'Complete' | 'Pending' | 'Missing') => {
    const targetDoc = documents.find((d) => d.id === docId);
    if (!targetDoc) return;
    const previousStatus = targetDoc.status;

    setDocuments((prev) =>
      prev.map((doc) =>
        doc.id === docId ? { ...doc, status: newStatus, lastUpdated: '2026-10-26' } : doc
      )
    );

    // If doc-1 was marked as complete, clear the missing doc alert; if reverted back, restore it
    if (docId === 'doc-1' || targetDoc.externalId === 'doc-1') {
      if (newStatus === 'Complete') {
        setAlerts((prev) => prev.filter((a) => a.id !== 'alert-3'));
      } else {
        const originalAlert = INITIAL_ALERTS.find((a) => a.id === 'alert-3');
        if (originalAlert) {
          setAlerts((prev) => {
            if (prev.some((a) => a.id === 'alert-3')) return prev;
            return [...prev, originalAlert];
          });
        }
      }
    }

    // Update selected document if open
    if (selectedDocument && selectedDocument.id === docId) {
      setSelectedDocument((prev) =>
        prev ? { ...prev, status: newStatus, lastUpdated: '2026-10-26' } : null
      );
    }

    addToast(
      'info',
      'Document Status Updated',
      `"${targetDoc.name}" status updated to ${newStatus}.`,
      () => handleUpdateDocumentStatus(docId, previousStatus),
      'Undo Status Change'
    );
  };

  return (
    <div className="min-h-screen bg-[#F5F5F2] flex text-[#111111]">
      {/* Sidebar Navigation */}
      <Sidebar
        currentTab={currentTab}
        onNavigate={handleNavigate}
        overdueCount={overdueCount}
        missingDocsCount={missingDocsCount}
        mobileOpen={mobileMenuOpen}
        onCloseMobile={() => setMobileMenuOpen(false)}
      />

      {/* Main Content Area */}
      <div className="flex-1 flex flex-col min-w-0">
        <Header
          currentTab={currentTab}
          alerts={alerts}
          onNavigate={handleNavigate}
          onToggleMobileMenu={() => setMobileMenuOpen(!mobileMenuOpen)}
        />

        <main className="flex-1 p-4 sm:p-6 lg:p-8 max-w-7xl w-full mx-auto">
          {currentTab === 'overview' && (
            <OverviewScreen
              refreshTrigger={invoiceRefreshKey}
              alerts={alerts}
              onNavigate={handleNavigate}
              onSelectInvoice={handleSelectInvoice}
            />
          )}

          {currentTab === 'invoices' && (
            <InvoicesScreen
              refreshTrigger={invoiceRefreshKey}
              isUpdatingStatus={isUpdatingInvoiceStatus}
              onSelectInvoice={handleSelectInvoice}
              onRequestMarkAsPaid={handleRequestMarkAsPaid}
            />
          )}

          {currentTab === 'fx-risk' && (
            <FXRiskScreen
              fxRecords={fxExposures}
              isLoading={fxLoading}
              error={fxError}
              asOfDate={fxAsOfDate}
              onRetry={() => {
                void loadFxOverview();
              }}
            />
          )}

          {currentTab === 'cash-flow' && (
            <CashFlowScreen />
          )}

          {currentTab === 'documents' && (
            <DocumentsScreen
              documents={documents}
              isLoading={documentsLoading}
              error={documentsError}
              onRefreshDocuments={() => {
                void loadDocuments();
              }}
              onSelectDocument={(doc) => setSelectedDocument(doc)}
              onUpdateStatus={handleUpdateDocumentStatus}
              onNotify={addToast}
            />
          )}

          {currentTab === 'copilot' && (
            <CopilotScreen chat={copilotChat} onNavigate={handleNavigate} />
          )}
        </main>
      </div>

      {/* Invoice Detail Modal */}
      <InvoiceDetailModal
        invoice={selectedInvoice}
        isUpdatingStatus={isUpdatingInvoiceStatus}
        onClose={() => setSelectedInvoice(null)}
        onRequestMarkAsPaid={handleRequestMarkAsPaid}
        onRequestRevertStatus={handleRevertInvoiceStatus}
      />

      {/* Document Detail Modal */}
      <DocumentDetailModal
        document={selectedDocument}
        onClose={() => setSelectedDocument(null)}
        onUpdateStatus={handleUpdateDocumentStatus}
      />

      {/* Confirmation Modal for Error Prevention */}
      <ConfirmationModal
        isOpen={!!invoiceToConfirmPay}
        title="Confirm Invoice Settlement"
        description={
          invoiceToConfirmPay
            ? `Are you sure you want to mark Invoice ${invoiceToConfirmPay.invoiceNumber} (${invoiceToConfirmPay.customer} - ${invoiceToConfirmPay.currency} ${invoiceToConfirmPay.amount.toLocaleString()}) as Paid? This will persist the simulated status in PostgreSQL and recalculate overdue metrics.`
            : ''
        }
        confirmLabel="Mark as Paid"
        cancelLabel="Cancel"
        isSubmitting={isUpdatingInvoiceStatus}
        onConfirm={handleConfirmMarkAsPaid}
        onCancel={() => !isUpdatingInvoiceStatus && setInvoiceToConfirmPay(null)}
      />

      {/* Toast Notification Container */}
      <ToastContainer toasts={toasts} onDismiss={removeToast} />
    </div>
  );
}

export default App;
