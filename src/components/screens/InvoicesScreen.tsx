import React, { useState, useEffect, useCallback } from 'react';
import { 
  Search, 
  X, 
  Eye, 
  CheckCircle2,
  ArrowUpDown,
  AlertCircle,
  Loader2,
  RefreshCw
} from 'lucide-react';
import { Invoice, InvoiceStatus } from '../../types';
import { StatusBadge } from '../common/Badge';
import { EXCHANGE_RATES } from '../../data/mockData';
import { fetchInvoices } from '../../api/invoices';

interface InvoicesScreenProps {
  refreshTrigger: number;
  isUpdatingStatus?: boolean;
  onSelectInvoice: (invoice: Invoice) => void;
  onRequestMarkAsPaid: (invoice: Invoice) => void;
}

export const InvoicesScreen: React.FC<InvoicesScreenProps> = ({
  refreshTrigger,
  isUpdatingStatus = false,
  onSelectInvoice,
  onRequestMarkAsPaid,
}) => {
  const [searchTerm, setSearchTerm] = useState('');
  const [debouncedSearch, setDebouncedSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState<string>('All');
  const [currencyFilter, setCurrencyFilter] = useState<string>('All');
  const [sortBy, setSortBy] = useState<'due_date' | 'amount' | 'customer'>('due_date');
  const [sortOrder, setSortOrder] = useState<'asc' | 'desc'>('asc');

  const [invoices, setInvoices] = useState<Invoice[]>([]);
  const [totalMatching, setTotalMatching] = useState<number>(0);
  const [statusCounts, setStatusCounts] = useState<Record<string, number>>({
    Overdue: 0,
    'Due soon': 0,
    Upcoming: 0,
    Paid: 0,
  });
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const timer = setTimeout(() => {
      setDebouncedSearch(searchTerm.trim());
    }, 200);
    return () => clearTimeout(timer);
  }, [searchTerm]);

  const loadFilteredInvoices = useCallback(
    async (signal?: AbortSignal) => {
      setLoading(true);
      setError(null);
      try {
        const result = await fetchInvoices(
          {
            status: statusFilter !== 'All' ? (statusFilter as InvoiceStatus) : undefined,
            currency:
              currencyFilter !== 'All'
                ? (currencyFilter as 'USD' | 'EUR' | 'GBP')
                : undefined,
            search: debouncedSearch || undefined,
            sort_by: sortBy,
            sort_order: sortOrder,
            limit: 100,
            offset: 0,
          },
          signal
        );
        setInvoices(result.items);
        setTotalMatching(result.total);
        setStatusCounts(result.statusCounts);
      } catch (err) {
        if ((err instanceof DOMException && err.name === 'AbortError') || signal?.aborted) return;
        const message =
          err instanceof Error
            ? err.message
            : 'Unable to load invoices from the Finora API.';
        setError(message);
        setInvoices([]);
        setTotalMatching(0);
      } finally {
        if (!signal?.aborted) {
          setLoading(false);
        }
      }
    },
    [statusFilter, currencyFilter, debouncedSearch, sortBy, sortOrder]
  );

  useEffect(() => {
    const controller = new AbortController();
    loadFilteredInvoices(controller.signal);
    return () => controller.abort();
  }, [loadFilteredInvoices, refreshTrigger]);

  const overdueCount = statusCounts.Overdue ?? 0;
  const dueSoonCount = statusCounts['Due soon'] ?? 0;
  const upcomingCount = statusCounts.Upcoming ?? 0;
  const paidCount = statusCounts.Paid ?? 0;
  const totalCount = overdueCount + dueSoonCount + upcomingCount + paidCount;

  const handleClearFilters = () => {
    setSearchTerm('');
    setDebouncedSearch('');
    setStatusFilter('All');
    setCurrencyFilter('All');
  };

  const getCurrencySymbol = (curr: string) => {
    switch (curr) {
      case 'USD': return '$';
      case 'EUR': return '€';
      case 'GBP': return '£';
      default: return '₹';
    }
  };

  return (
    <div className="space-y-6">
      {/* Header & Status Buttons */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 pb-2 border-b border-[#E7E7E2]">
        <div>
          <h2 className="text-xl lg:text-2xl font-bold text-[#111111] tracking-tight">Invoices & Payments</h2>
          <p className="text-xs text-[#8B8D86] mt-1">
            Manage international export trade invoices, track payment status, and record settlement.
          </p>
        </div>

        {/* Status Count Badges */}
        <div className="flex items-center gap-2 text-xs flex-wrap">
          <button
            onClick={() => setStatusFilter('All')}
            className={`px-3 py-1.5 rounded-lg border text-xs font-semibold transition-colors ${
              statusFilter === 'All'
                ? 'bg-[#111111] text-white border-[#111111]'
                : 'bg-white text-[#8B8D86] border-[#E7E7E2] hover:bg-[#F5F5F2] hover:text-[#111111]'
            }`}
          >
            All ({totalCount})
          </button>
          <button
            onClick={() => setStatusFilter('Overdue')}
            className={`px-3 py-1.5 rounded-lg border text-xs font-semibold transition-colors ${
              statusFilter === 'Overdue'
                ? 'bg-[#B94A48] text-white border-[#B94A48]'
                : 'bg-[#FDF2F2] text-[#B94A48] border-[#F6CECE] hover:bg-[#FBE4E4]'
            }`}
          >
            Overdue ({overdueCount})
          </button>
          <button
            onClick={() => setStatusFilter('Due soon')}
            className={`px-3 py-1.5 rounded-lg border text-xs font-semibold transition-colors ${
              statusFilter === 'Due soon'
                ? 'bg-[#A87524] text-white border-[#A87524]'
                : 'bg-[#FEF8EC] text-[#A87524] border-[#F5DCB2] hover:bg-[#FDF0D5]'
            }`}
          >
            Due Soon ({dueSoonCount})
          </button>
          <button
            onClick={() => setStatusFilter('Upcoming')}
            className={`px-3 py-1.5 rounded-lg border text-xs font-semibold transition-colors ${
              statusFilter === 'Upcoming'
                ? 'bg-[#111111] text-white border-[#111111]'
                : 'bg-white text-[#8B8D86] border-[#E7E7E2] hover:bg-[#F5F5F2]'
            }`}
          >
            Upcoming ({upcomingCount})
          </button>
          <button
            onClick={() => setStatusFilter('Paid')}
            className={`px-3 py-1.5 rounded-lg border text-xs font-semibold transition-colors ${
              statusFilter === 'Paid'
                ? 'bg-[#39765A] text-white border-[#39765A]'
                : 'bg-[#EDF7F2] text-[#39765A] border-[#BDE3D1] hover:bg-[#DCF1E6]'
            }`}
          >
            Paid ({paidCount})
          </button>
        </div>
      </div>

      {/* Filter and Search Bar */}
      <div className="bg-white p-4 rounded-xl border border-[#E7E7E2] shadow-xs space-y-3">
        <div className="grid grid-cols-1 sm:grid-cols-12 gap-3 items-center">
          {/* Search Box */}
          <div className="sm:col-span-5 relative">
            <Search className="w-4 h-4 text-[#8B8D86] absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              aria-label="Search invoices by customer, invoice ID, or shipment"
              placeholder="Search by customer, invoice ID, or shipment..."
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

          {/* Status Dropdown */}
          <div className="sm:col-span-3 flex items-center gap-2">
            <label htmlFor="invoice-status-filter" className="text-xs text-[#8B8D86] shrink-0 font-medium">
              Status:
            </label>
            <select
              id="invoice-status-filter"
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="w-full py-2 px-2.5 text-xs bg-[#F5F5F2] border border-[#E7E7E2] rounded-lg text-[#111111] focus:bg-white focus:border-[#111111] transition-colors"
            >
              <option value="All">All Statuses</option>
              <option value="Overdue">Overdue</option>
              <option value="Due soon">Due soon</option>
              <option value="Upcoming">Upcoming</option>
              <option value="Paid">Paid</option>
            </select>
          </div>

          {/* Currency Dropdown */}
          <div className="sm:col-span-2 flex items-center gap-2">
            <label htmlFor="invoice-currency-filter" className="text-xs text-[#8B8D86] shrink-0 font-medium">
              Currency:
            </label>
            <select
              id="invoice-currency-filter"
              value={currencyFilter}
              onChange={(e) => setCurrencyFilter(e.target.value)}
              className="w-full py-2 px-2.5 text-xs bg-[#F5F5F2] border border-[#E7E7E2] rounded-lg text-[#111111] focus:bg-white focus:border-[#111111] transition-colors"
            >
              <option value="All">All Currencies</option>
              <option value="USD">USD ($)</option>
              <option value="EUR">EUR (€)</option>
              <option value="GBP">GBP (£)</option>
            </select>
          </div>

          {/* Reset Filters / Result count */}
          <div className="sm:col-span-2 flex items-center justify-end gap-2 text-xs">
            {(searchTerm || statusFilter !== 'All' || currencyFilter !== 'All') ? (
              <button
                onClick={handleClearFilters}
                className="text-xs text-[#B94A48] hover:underline font-semibold flex items-center gap-1"
              >
                <X className="w-3.5 h-3.5" />
                Reset filters
              </button>
            ) : (
              <span className="text-[11px] text-[#8B8D86]">
                {totalMatching} results
              </span>
            )}
          </div>
        </div>
      </div>

      {/* Main Table */}
      <div className="bg-white rounded-xl border border-[#E7E7E2] shadow-xs overflow-hidden">
        {loading ? (
          <div className="p-12 text-center">
            <div className="w-10 h-10 rounded-full bg-[#F5F5F2] text-[#111111] flex items-center justify-center mx-auto mb-3">
              <Loader2 className="w-5 h-5 animate-spin" />
            </div>
            <h3 className="text-sm font-bold text-[#111111]">Loading invoices from PostgreSQL</h3>
            <p className="text-xs text-[#8B8D86] mt-1">
              Fetching live receivables via FastAPI...
            </p>
          </div>
        ) : error ? (
          <div className="p-10 text-center">
            <div className="w-12 h-12 rounded-full bg-[#FDF2F2] text-[#B94A48] border border-[#F6CECE] flex items-center justify-center mx-auto mb-3">
              <AlertCircle className="w-5 h-5" />
            </div>
            <h3 className="text-sm font-bold text-[#B94A48]">Failed to load invoices</h3>
            <p className="text-xs text-[#8B8D86] max-w-md mx-auto mt-1">
              {error}
            </p>
            <button
              onClick={() => loadFilteredInvoices()}
              className="mt-4 px-4 py-2 text-xs font-bold text-[#111111] bg-[#D9F83F] hover:bg-[#c8ea2e] rounded-lg transition-colors inline-flex items-center gap-1.5"
            >
              <RefreshCw className="w-3.5 h-3.5" />
              <span>Retry</span>
            </button>
          </div>
        ) : invoices.length > 0 ? (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs border-collapse">
              <thead>
                <tr className="border-b border-[#E7E7E2] text-[#8B8D86] text-[11px] font-semibold bg-[#F5F5F2]">
                  <th
                    className="py-3 px-4"
                    aria-sort={
                      sortBy === 'customer'
                        ? sortOrder === 'asc'
                          ? 'ascending'
                          : 'descending'
                        : 'none'
                    }
                  >
                    <button
                      type="button"
                      onClick={() => {
                        if (sortBy === 'customer') {
                          setSortOrder(sortOrder === 'asc' ? 'desc' : 'asc');
                        } else {
                          setSortBy('customer');
                          setSortOrder('asc');
                        }
                      }}
                      className="flex items-center gap-1.5 hover:text-[#111111] transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#111111] rounded"
                    >
                      <span>Customer / Destination</span>
                      <ArrowUpDown className="w-3 h-3 text-[#111111]" />
                    </button>
                  </th>
                  <th className="py-3 px-4">Invoice #</th>
                  <th
                    className="py-3 px-4 text-right"
                    aria-sort={
                      sortBy === 'amount'
                        ? sortOrder === 'asc'
                          ? 'ascending'
                          : 'descending'
                        : 'none'
                    }
                  >
                    <button
                      type="button"
                      onClick={() => {
                        if (sortBy === 'amount') {
                          setSortOrder(sortOrder === 'asc' ? 'desc' : 'asc');
                        } else {
                          setSortBy('amount');
                          setSortOrder('desc');
                        }
                      }}
                      className="inline-flex items-center justify-end gap-1.5 hover:text-[#111111] transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#111111] rounded"
                    >
                      <span>Amount</span>
                      <ArrowUpDown className="w-3 h-3 text-[#111111]" />
                    </button>
                  </th>
                  <th className="py-3 px-4 text-right">Base INR (₹)</th>
                  <th className="py-3 px-4">Issue Date</th>
                  <th
                    className="py-3 px-4"
                    aria-sort={
                      sortBy === 'due_date'
                        ? sortOrder === 'asc'
                          ? 'ascending'
                          : 'descending'
                        : 'none'
                    }
                  >
                    <button
                      type="button"
                      onClick={() => {
                        if (sortBy === 'due_date') {
                          setSortOrder(sortOrder === 'asc' ? 'desc' : 'asc');
                        } else {
                          setSortBy('due_date');
                          setSortOrder('asc');
                        }
                      }}
                      className="flex items-center gap-1.5 hover:text-[#111111] transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#111111] rounded"
                    >
                      <span>Due Date</span>
                      <ArrowUpDown className="w-3 h-3 text-[#111111]" />
                    </button>
                  </th>
                  <th className="py-3 px-4">Status</th>
                  <th className="py-3 px-4 text-center">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#F5F5F2]">
                {invoices.map((inv) => {
                  const inrAmount =
                    Number.isFinite(inv.inrEquivalent) && inv.inrEquivalent > 0
                      ? inv.inrEquivalent
                      : inv.amount * (EXCHANGE_RATES[inv.currency] || 85);
                  const inrValueLakh = (inrAmount / 100000).toFixed(2);
                  return (
                    <tr
                      key={inv.id}
                      className="hover:bg-[#F5F5F2] transition-colors group"
                    >
                      <td className="py-3.5 px-4">
                        <span className="font-bold text-[#111111] block">
                          {inv.customer}
                        </span>
                        <span className="text-[11px] text-[#8B8D86]">
                          {inv.country} • {inv.paymentTerms}
                        </span>
                      </td>

                      <td className="py-3.5 px-4 font-mono text-[11px] text-[#8B8D86]">
                        {inv.invoiceNumber}
                      </td>

                      <td className="py-3.5 px-4 text-right font-bold text-[#111111]">
                        {getCurrencySymbol(inv.currency)}
                        {inv.amount.toLocaleString()} {inv.currency}
                      </td>

                      <td className="py-3.5 px-4 text-right text-[#111111] font-semibold">
                        ₹{inrValueLakh} L
                      </td>

                      <td className="py-3.5 px-4 text-[#8B8D86]">
                        {inv.issueDate}
                      </td>

                      <td className="py-3.5 px-4">
                        <span
                          className={`font-semibold ${
                            inv.status === 'Overdue'
                              ? 'text-[#B94A48] font-bold'
                              : inv.status === 'Due soon'
                              ? 'text-[#A87524]'
                              : 'text-[#111111]'
                          }`}
                        >
                          {inv.dueDate}
                        </span>
                      </td>

                      <td className="py-3.5 px-4">
                        <StatusBadge status={inv.status} size="sm" />
                      </td>

                      <td className="py-3.5 px-4 text-center">
                        <div className="flex items-center justify-center gap-1.5">
                          <button
                            onClick={() => onSelectInvoice(inv)}
                            className="px-2.5 py-1 text-[11px] font-bold text-[#111111] bg-white hover:bg-[#F5F5F2] rounded-lg border border-[#E7E7E2] transition-colors inline-flex items-center gap-1"
                            title="View Invoice Details"
                          >
                            <Eye className="w-3 h-3 text-[#111111]" />
                            <span>Details</span>
                          </button>
                          {inv.status !== 'Paid' && (
                            <button
                              disabled={isUpdatingStatus}
                              onClick={() => onRequestMarkAsPaid(inv)}
                              className="px-2.5 py-1 text-[11px] font-bold text-[#111111] bg-[#D9F83F] hover:bg-[#c8ea2e] disabled:opacity-50 rounded-lg border border-[#D9F83F] transition-colors inline-flex items-center gap-1 shadow-xs"
                              title="Mark as Paid"
                            >
                              <CheckCircle2 className="w-3 h-3 text-[#111111]" />
                              <span>Pay</span>
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="p-12 text-center">
            <div className="w-12 h-12 rounded-full bg-[#F5F5F2] text-[#8B8D86] flex items-center justify-center mx-auto mb-3">
              <Search className="w-5 h-5" />
            </div>
            <h3 className="text-sm font-bold text-[#111111]">No invoices found</h3>
            <p className="text-xs text-[#8B8D86] max-w-sm mx-auto mt-1">
              No invoice records matched &apos;{searchTerm}&apos; with current filters.
            </p>
            <button
              onClick={handleClearFilters}
              className="mt-4 px-4 py-2 text-xs font-bold text-[#111111] bg-[#D9F83F] hover:bg-[#c8ea2e] rounded-lg transition-colors"
            >
              Reset Filters
            </button>
          </div>
        )}

        <div className="px-4 py-3 bg-[#F5F5F2] border-t border-[#E7E7E2] flex flex-col sm:flex-row items-center justify-between text-[11px] text-[#8B8D86] gap-2">
          <span>
            Showing {invoices.length} of {totalCount} recorded invoices • PostgreSQL via FastAPI (USD: ₹85, EUR: ₹99, GBP: ₹113)
          </span>
          <span className="text-[#111111] font-semibold">
            Simulated status updates persist in PostgreSQL
          </span>
        </div>
      </div>
    </div>
  );
};
