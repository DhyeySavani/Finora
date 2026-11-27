import React, { useState, useEffect, useCallback } from 'react';
import { 
  DollarSign, 
  TrendingUp, 
  AlertCircle, 
  Wallet, 
  ChevronRight, 
  Bot, 
  Calendar,
  ExternalLink,
  Eye,
  Loader2,
  RefreshCw
} from 'lucide-react';
import { 
  ResponsiveContainer, 
  ComposedChart, 
  Bar, 
  Line, 
  XAxis, 
  YAxis, 
  CartesianGrid, 
  Tooltip, 
  Legend 
} from 'recharts';
import { Invoice, AlertItem, NavigationTab } from '../../types';
import { StatusBadge } from '../common/Badge';
import { AccessibleTooltip } from '../common/AccessibleTooltip';
import {
  CashFlowDashboardData,
  OverviewData,
  fetchCashFlow,
  fetchOverview,
} from '../../api/dashboard';

interface OverviewScreenProps {
  refreshTrigger?: number;
  alerts: AlertItem[];
  onNavigate: (tab: NavigationTab, relatedId?: string) => void;
  onSelectInvoice: (invoice: Invoice) => void;
}

const CURRENCY_SYMBOLS: Record<string, string> = {
  USD: '$',
  EUR: '€',
  GBP: '£',
  INR: '₹',
};

export const OverviewScreen: React.FC<OverviewScreenProps> = ({
  refreshTrigger = 0,
  alerts,
  onNavigate,
  onSelectInvoice,
}) => {
  const [reportingPeriod, setReportingPeriod] = useState<'3months' | '6months'>('6months');
  const [overview, setOverview] = useState<OverviewData | null>(null);
  const [cashFlow, setCashFlow] = useState<CashFlowDashboardData | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [chartLoading, setChartLoading] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  const loadOverviewAndCashFlow = useCallback(
    async (period: '3months' | '6months', signal?: AbortSignal) => {
      if (!overview) {
        setLoading(true);
      } else {
        setChartLoading(true);
      }
      setError(null);
      try {
        const months = period === '3months' ? 3 : 6;
        const [ovData, cfData] = await Promise.all([
          fetchOverview({}, signal),
          fetchCashFlow(months, signal),
        ]);
        setOverview(ovData);
        setCashFlow(cfData);
      } catch (err) {
        if ((err instanceof DOMException && err.name === 'AbortError') || signal?.aborted) {
          return;
        }
        const message =
          err instanceof Error
            ? err.message
            : 'Unable to load financial overview from FastAPI.';
        setError(message);
      } finally {
        if (!signal?.aborted) {
          setLoading(false);
          setChartLoading(false);
        }
      }
    },
    // eslint-disable-next-line react-hooks/exhaustive-deps
    []
  );

  useEffect(() => {
    const controller = new AbortController();
    loadOverviewAndCashFlow(reportingPeriod, controller.signal);
    return () => controller.abort();
  }, [reportingPeriod, refreshTrigger, loadOverviewAndCashFlow]);

  if (loading && !overview) {
    return (
      <div className="bg-white p-12 rounded-xl border border-[#E7E7E2] shadow-xs text-center">
        <div className="w-10 h-10 rounded-full bg-[#F5F5F2] text-[#111111] flex items-center justify-center mx-auto mb-3">
          <Loader2 className="w-5 h-5 animate-spin" />
        </div>
        <h3 className="text-sm font-bold text-[#111111]">Loading financial overview from PostgreSQL</h3>
        <p className="text-xs text-[#8B8D86] mt-1">
          Fetching live receivables, FX exposure, and cash-flow projections via FastAPI...
        </p>
      </div>
    );
  }

  if (error && !overview) {
    return (
      <div className="bg-white p-10 rounded-xl border border-[#F6CECE] shadow-xs text-center">
        <div className="w-12 h-12 rounded-full bg-[#FDF2F2] text-[#B94A48] border border-[#F6CECE] flex items-center justify-center mx-auto mb-3">
          <AlertCircle className="w-5 h-5" />
        </div>
        <h3 className="text-sm font-bold text-[#B94A48]">Failed to load financial overview</h3>
        <p className="text-xs text-[#8B8D86] max-w-md mx-auto mt-1">{error}</p>
        <button
          onClick={() => loadOverviewAndCashFlow(reportingPeriod)}
          className="mt-4 px-4 py-2 text-xs font-bold text-[#111111] bg-[#D9F83F] hover:bg-[#c8ea2e] rounded-lg transition-colors inline-flex items-center gap-1.5"
        >
          <RefreshCw className="w-3.5 h-3.5" />
          <span>Retry</span>
        </button>
      </div>
    );
  }

  if (!overview) return null;

  const sortedAlerts = [...alerts].sort((a, b) => {
    const weights: Record<string, number> = { high: 3, medium: 2, low: 1 };
    return (weights[b.urgency] || 0) - (weights[a.urgency] || 0);
  });

  const outstandingInrLakhs = overview.convertedOutstanding.total_amount_lakhs;
  const currencyBreakdownLabel =
    overview.outstandingByCurrency.length > 0
      ? overview.outstandingByCurrency
          .map(
            (b) =>
              `${CURRENCY_SYMBOLS[b.currency] || ''}${Number(b.total_amount).toLocaleString()} ${b.currency}`
          )
          .join(' · ')
      : 'No open currency balances';

  const overdueCount = overview.overdueInvoiceCount;
  const overdueSingleCurrency =
    overview.overdueByCurrency.length === 1 ? overview.overdueByCurrency[0] : null;
  const overdueConvertedLakhs = overview.convertedOverdue.total_amount_lakhs;

  const fxChangeNumeric = Number(overview.fxPortfolioChangePercent);
  const topOverdue = overview.topOverdueInvoice;
  const hasOverdue = overdueCount > 0 && !!topOverdue;

  const displayedCashFlow = cashFlow?.months ?? [];
  const currentFinalBalance = cashFlow ? cashFlow.closingBalanceLakhs : Number(overview.cashFlowOpeningBalanceLakhs);
  const openingCashLakhs = cashFlow ? cashFlow.openingBalanceLakhs.toFixed(1) : overview.cashFlowOpeningBalanceLakhs;
  const deficitMonths = cashFlow?.deficitMonths ?? [];
  const firstDeficitMonth = displayedCashFlow.find((m) => m.netChange < 0);

  return (
    <div className="space-y-6">
      {/* Inline refresh error banner if reload failed after initial load */}
      {error && (
        <div className="p-3.5 rounded-xl bg-[#FDF2F2] border border-[#F6CECE] text-xs flex items-center justify-between gap-3">
          <div className="flex items-center gap-2 text-[#B94A48]">
            <AlertCircle className="w-4 h-4 shrink-0" />
            <span>{error}</span>
          </div>
          <button
            onClick={() => loadOverviewAndCashFlow(reportingPeriod)}
            className="px-3 py-1 rounded-lg bg-white border border-[#F6CECE] font-bold text-[#111111] hover:bg-[#F5F5F2] shrink-0"
          >
            Retry
          </button>
        </div>
      )}

      {/* Page Heading & Period Selector */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 pb-2 border-b border-[#E7E7E2]">
        <div>
          <div className="flex flex-wrap items-center gap-2.5">
            <h2 className="text-xl lg:text-2xl font-bold text-[#111111] tracking-tight">Overview</h2>
            <span className="text-[11px] font-medium text-[#111111] bg-[#ECF9A8] px-2.5 py-0.5 rounded-full border border-[#D9F83F]">
              PostgreSQL Live • As of {overview.convertedOutstanding.conversion_date}
            </span>
          </div>
          <p className="text-xs text-[#8B8D86] mt-1">
            A summary of your international receivables, currency exposure and expected cash position.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <div className="flex items-center gap-2 px-3 py-1.5 bg-white border border-[#E7E7E2] rounded-lg text-xs font-semibold text-[#111111] shadow-xs">
            <Calendar className="w-3.5 h-3.5 text-[#111111]" />
            <span>{reportingPeriod === '3months' ? '3-Month Window (Nov 26 – Jan 27)' : '6-Month Cycle (Nov 26 – Apr 27)'}</span>
          </div>
        </div>
      </div>

      {/* KPI Cards Grid */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {/* KPI 1: Outstanding Receivables */}
        <div className="bg-white p-5 rounded-xl border border-[#E7E7E2] shadow-xs flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between text-xs text-[#8B8D86]">
              <span className="font-semibold uppercase tracking-wider text-[11px]">Outstanding Receivables</span>
              <div className="w-7 h-7 rounded-lg bg-[#F5F5F2] flex items-center justify-center text-[#111111]">
                <DollarSign className="w-4 h-4" />
              </div>
            </div>
            <div className="mt-3 flex items-baseline gap-2">
              <span className="text-2xl lg:text-3xl font-extrabold text-[#111111] tracking-tight">
                ₹{outstandingInrLakhs} L
              </span>
              <span className="text-xs font-medium text-[#8B8D86]">INR equiv.</span>
            </div>
            <p className="text-[10px] text-[#8B8D86] mt-1 truncate" title={currencyBreakdownLabel}>
              {currencyBreakdownLabel}
            </p>
          </div>
          <div className="mt-3 pt-3 border-t border-[#F5F5F2] flex items-center justify-between text-[11px] text-[#8B8D86]">
            <AccessibleTooltip
              content={`Converted from PostgreSQL open balances using illustrative rates on ${overview.convertedOutstanding.conversion_date}`}
            >
              <span className="cursor-help underline decoration-dotted text-[#111111] font-medium">
                {overview.outstandingInvoiceCount} active invoices
              </span>
            </AccessibleTooltip>
            <button
              onClick={() => onNavigate('invoices')}
              className="text-[#111111] hover:underline font-bold inline-flex items-center gap-0.5"
            >
              <span>View all</span>
              <ChevronRight className="w-3 h-3" />
            </button>
          </div>
        </div>

        {/* KPI 2: Foreign Exchange Exposure */}
        <div className="bg-white p-5 rounded-xl border border-[#E7E7E2] shadow-xs flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between text-xs text-[#8B8D86]">
              <span className="font-semibold uppercase tracking-wider text-[11px]">FX Exposure</span>
              <div className="w-7 h-7 rounded-lg bg-[#F5F5F2] flex items-center justify-center text-[#111111]">
                <TrendingUp className="w-4 h-4" />
              </div>
            </div>
            <div className="mt-3 flex items-baseline gap-2">
              <span className="text-2xl lg:text-3xl font-extrabold text-[#111111] tracking-tight">
                ₹{overview.fxPortfolioTotalLakhs} L
              </span>
              <span className="text-xs font-bold text-[#A87524] bg-[#FEF8EC] px-2 py-0.5 rounded-full border border-[#F5DCB2]">
                {fxChangeNumeric >= 0 ? `+${overview.fxPortfolioChangePercent}%` : `${overview.fxPortfolioChangePercent}%`}
              </span>
            </div>
            <p className="text-[10px] text-[#8B8D86] mt-1">
              Illustrative exposure snapshot ({overview.fxExposures.length} currencies)
            </p>
          </div>
          <div className="mt-3 pt-3 border-t border-[#F5F5F2] flex items-center justify-between text-[11px] text-[#8B8D86]">
            <AccessibleTooltip content="Illustrative unhedged foreign currency exposure snapshot stored in PostgreSQL">
              <span className="cursor-help underline decoration-dotted text-[#111111] font-medium">
                Illustrative rates
              </span>
            </AccessibleTooltip>
            <button
              onClick={() => onNavigate('fx-risk')}
              className="text-[#111111] hover:underline font-bold inline-flex items-center gap-0.5"
            >
              <span>FX Analysis</span>
              <ChevronRight className="w-3 h-3" />
            </button>
          </div>
        </div>

        {/* KPI 3: Overdue Invoices */}
        <div className="bg-white p-5 rounded-xl border border-[#E7E7E2] shadow-xs flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between text-xs text-[#8B8D86]">
              <span className="font-semibold uppercase tracking-wider text-[11px]">Overdue Invoices</span>
              <div className={`w-7 h-7 rounded-lg flex items-center justify-center ${
                overdueCount > 0 ? 'bg-[#FDF2F2] text-[#B94A48]' : 'bg-[#EDF7F2] text-[#39765A]'
              }`}>
                <AlertCircle className="w-4 h-4" />
              </div>
            </div>
            <div className="mt-3 flex items-baseline gap-2">
              <span className={`text-2xl lg:text-3xl font-extrabold tracking-tight ${
                overdueCount > 0 ? 'text-[#B94A48]' : 'text-[#39765A]'
              }`}>
                {overdueSingleCurrency
                  ? `${CURRENCY_SYMBOLS[overdueSingleCurrency.currency] || ''}${Number(overdueSingleCurrency.total_amount).toLocaleString()}`
                  : `₹${overdueConvertedLakhs} L`}
              </span>
              <span className="text-xs font-medium text-[#8B8D86]">
                {overdueSingleCurrency ? `${overdueSingleCurrency.currency} ` : ''}across {overdueCount} {overdueCount === 1 ? 'invoice' : 'invoices'}
              </span>
            </div>
            <p className="text-[10px] text-[#8B8D86] mt-1">
              {overdueCount > 0
                ? `≈ ₹${overdueConvertedLakhs} L INR (${overview.convertedOverdue.conversion_date} rates)`
                : 'All overdue invoices settled'}
            </p>
          </div>
          <div className="mt-3 pt-3 border-t border-[#F5F5F2] flex items-center justify-between text-[11px] text-[#8B8D86]">
            <span className={overdueCount > 0 ? 'text-[#B94A48] font-bold' : 'text-[#39765A]'}>
              {overdueCount > 0 ? 'Action required' : 'No overdue items'}
            </span>
            <button
              onClick={() => onNavigate('invoices')}
              className="text-[#111111] hover:underline font-bold inline-flex items-center gap-0.5"
            >
              <span>Follow up</span>
              <ChevronRight className="w-3 h-3" />
            </button>
          </div>
        </div>

        {/* KPI 4: Projected Available Cash Balance */}
        <div className="bg-white p-5 rounded-xl border border-[#E7E7E2] shadow-xs flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between text-xs text-[#8B8D86]">
              <span className="font-semibold uppercase tracking-wider text-[11px]">Opening Cash</span>
              <div className="w-7 h-7 rounded-lg bg-[#ECF9A8] flex items-center justify-center text-[#111111]">
                <Wallet className="w-4 h-4" />
              </div>
            </div>
            <div className="mt-3 flex items-baseline gap-2">
              <span className="text-2xl lg:text-3xl font-extrabold text-[#111111] tracking-tight">
                ₹{openingCashLakhs} lakh
              </span>
              <span className="text-xs font-bold text-[#111111] bg-[#D9F83F] px-2 py-0.5 rounded-full border border-[#D9F83F]">
                Liquid
              </span>
            </div>
            <p className="text-[10px] text-[#8B8D86] mt-1">
              Closing ({reportingPeriod === '3months' ? '3M' : '6M'}): ₹{currentFinalBalance.toFixed(1)} L simulated
            </p>
          </div>
          <div className="mt-3 pt-3 border-t border-[#F5F5F2] flex items-center justify-between text-[11px] text-[#8B8D86]">
            <AccessibleTooltip content="Baseline opening cash reserves stored in PostgreSQL cash_flow_entries">
              <span className="cursor-help underline decoration-dotted text-[#111111] font-medium">
                Opening reserves
              </span>
            </AccessibleTooltip>
            <button
              onClick={() => onNavigate('cash-flow')}
              className="text-[#111111] hover:underline font-bold inline-flex items-center gap-0.5"
            >
              <span>View Forecast</span>
              <ChevronRight className="w-3 h-3" />
            </button>
          </div>
        </div>
      </div>

      {/* Dark Highlight Panel: Contextual Co-Pilot Insight Card (Pro Finance style) */}
      <div className="rounded-xl bg-[#111111] text-white p-5 shadow-sm border border-[#222222]">
        <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
          <div className="flex items-start gap-3.5">
            <div className="w-9 h-9 rounded-lg bg-[#222222] border border-[#333333] text-[#D9F83F] flex items-center justify-center font-bold shrink-0 mt-0.5">
              <Bot className="w-5 h-5" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <span className="font-bold text-xs text-[#D9F83F] uppercase tracking-wider">
                  Co-Pilot Operational Insight
                </span>
                <span className="text-[10px] text-[#8B8D86] font-medium bg-[#222222] px-2 py-0.5 rounded-full">
                  PostgreSQL Telemetry
                </span>
              </div>
              <p className="text-xs text-[#E7E7E2] mt-1.5 leading-relaxed max-w-3xl">
                {hasOverdue && topOverdue ? (
                  <>
                    <strong className="text-white font-bold">{topOverdue.customer}&apos;s</strong> payment of{' '}
                    <strong className="text-[#D9F83F] font-bold">
                      {CURRENCY_SYMBOLS[topOverdue.currency] || ''}{topOverdue.amount.toLocaleString()} {topOverdue.currency}
                    </strong>{' '}
                    is overdue since {topOverdue.dueDate}. Reviewing the invoice and following up with the customer may help clarify the expected payment date and prevent cash flow delays.
                  </>
                ) : (
                  <>
                    All overdue items have been reconciled in PostgreSQL ({overview.paidInvoiceCount} of {overview.totalInvoices} invoices Paid).{' '}
                    {overview.dueSoonInvoiceCount > 0
                      ? `${overview.dueSoonInvoiceCount} invoice remains Due soon.`
                      : 'No immediate overdue alerts remain.'}
                  </>
                )}
              </p>
            </div>
          </div>

          <div className="shrink-0 self-end sm:self-center">
            {hasOverdue && topOverdue ? (
              <button
                onClick={() => onSelectInvoice(topOverdue)}
                className="px-4 py-2 text-xs font-bold text-[#111111] bg-[#D9F83F] hover:bg-[#c8ea2e] rounded-lg transition-colors shadow-sm"
              >
                Review Invoice
              </button>
            ) : (
              <button
                onClick={() => onNavigate('invoices')}
                className="px-4 py-2 text-xs font-bold text-[#111111] bg-[#D9F83F] hover:bg-[#c8ea2e] rounded-lg transition-colors shadow-sm"
              >
                View Invoices
              </button>
            )}
          </div>
        </div>
      </div>

      {/* Main Grid: Cash Flow Projections Chart + Priority Alerts */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Cash Flow Chart (2 Columns on large screens) */}
        <div className="lg:col-span-2 bg-white p-5 rounded-xl border border-[#E7E7E2] shadow-xs flex flex-col justify-between">
          <div>
            <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between pb-3 border-b border-[#F5F5F2] gap-2">
              <div>
                <div className="flex items-center gap-2">
                  <h3 className="font-bold text-sm text-[#111111]">
                    Projected Monthly Cash Flow & Closing Liquidity
                  </h3>
                  <span className="text-[10px] font-semibold px-2 py-0.5 rounded-full bg-[#F5F5F2] text-[#8B8D86] border border-[#E7E7E2]">
                    Simulated Forecast
                  </span>
                </div>
                <p className="text-xs text-[#8B8D86] mt-0.5">
                  PostgreSQL baseline trade receivables vs payables in ₹ lakh (deterministic cumulative line)
                </p>
              </div>

              {/* Working Reporting-Period Switcher */}
              <div className="flex items-center gap-2">
                <div className="flex items-center p-0.5 bg-[#F5F5F2] border border-[#E7E7E2] rounded-lg text-xs">
                  <button
                    onClick={() => setReportingPeriod('3months')}
                    className={`px-2.5 py-1 rounded-md text-xs font-semibold transition-colors ${
                      reportingPeriod === '3months'
                        ? 'bg-[#111111] text-white shadow-xs'
                        : 'text-[#8B8D86] hover:text-[#111111]'
                    }`}
                  >
                    3 Months
                  </button>
                  <button
                    onClick={() => setReportingPeriod('6months')}
                    className={`px-2.5 py-1 rounded-md text-xs font-semibold transition-colors ${
                      reportingPeriod === '6months'
                        ? 'bg-[#111111] text-white shadow-xs'
                        : 'text-[#8B8D86] hover:text-[#111111]'
                    }`}
                  >
                    6 Months
                  </button>
                </div>

                <button
                  onClick={() => onNavigate('cash-flow')}
                  className="text-xs font-bold text-[#111111] hover:underline inline-flex items-center gap-1"
                >
                  <span>Full Schedule</span>
                  <ChevronRight className="w-3.5 h-3.5" />
                </button>
              </div>
            </div>

            <div className="mt-4 h-64 w-full relative">
              {chartLoading && (
                <div className="absolute inset-0 bg-white/70 z-10 flex items-center justify-center">
                  <Loader2 className="w-5 h-5 animate-spin text-[#111111]" />
                </div>
              )}
              {displayedCashFlow.length > 0 ? (
                <ResponsiveContainer width="100%" height="100%">
                  <ComposedChart
                    data={displayedCashFlow}
                    margin={{ top: 10, right: 10, left: -10, bottom: 0 }}
                  >
                    <CartesianGrid strokeDasharray="3 3" stroke="#F0F0ED" vertical={false} />
                    <XAxis
                      dataKey="shortLabel"
                      tick={{ fill: '#8B8D86', fontSize: 11 }}
                      axisLine={{ stroke: '#E7E7E2' }}
                      tickLine={false}
                    />
                    <YAxis
                      tick={{ fill: '#8B8D86', fontSize: 11 }}
                      axisLine={{ stroke: '#E7E7E2' }}
                      tickLine={false}
                      unit="L"
                    />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: '#FFFFFF',
                        borderColor: '#E7E7E2',
                        borderRadius: '8px',
                        fontSize: '11px',
                        color: '#111111',
                        boxShadow: '0 2px 6px rgba(0, 0, 0, 0.05)',
                      }}
                      formatter={(value: unknown, name: unknown) => [`₹${value} Lakh`, String(name)]}
                    />
                    <Legend
                      wrapperStyle={{ fontSize: '11px', paddingTop: '10px' }}
                      iconType="circle"
                    />
                    <Bar dataKey="inflows" name="Export Inflows (₹L)" fill="#D9F83F" stroke="#B8D626" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="outflows" name="Trade Outflows (₹L)" fill="#111111" radius={[4, 4, 0, 0]} />
                    <Line
                      type="monotone"
                      dataKey="closingBalance"
                      name="Projected Balance (₹L)"
                      stroke="#111111"
                      strokeWidth={2.5}
                      strokeDasharray="4 4"
                      dot={{ fill: '#D9F83F', stroke: '#111111', strokeWidth: 2, r: 4 }}
                    />
                  </ComposedChart>
                </ResponsiveContainer>
              ) : (
                <div className="h-full flex items-center justify-center text-xs text-[#8B8D86]">
                  No cash-flow records found in PostgreSQL.
                </div>
              )}
            </div>
          </div>

          <div className="mt-3 pt-3 border-t border-[#F5F5F2] flex flex-col sm:flex-row items-start sm:items-center justify-between text-[11px] text-[#8B8D86] gap-1">
            <span>
              Opening Balance: ₹{openingCashLakhs}L • {reportingPeriod === '3months' ? '3-Month' : '6-Month'} Projected Closing: ₹{currentFinalBalance.toFixed(1)}L
            </span>
            {deficitMonths.length > 0 && firstDeficitMonth ? (
              <span className="font-bold text-[#A87524]">
                {firstDeficitMonth.shortLabel} net deficit of -₹{Math.abs(firstDeficitMonth.netChange).toFixed(1)}L
              </span>
            ) : (
              <span className="font-bold text-[#39765A]">All displayed periods net positive</span>
            )}
          </div>
        </div>

        {/* Priority Alerts List (1 Column) */}
        <div className="bg-white p-5 rounded-xl border border-[#E7E7E2] shadow-xs flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between pb-3 border-b border-[#F5F5F2]">
              <div>
                <h3 className="font-bold text-sm text-[#111111]">Priority Alerts</h3>
                <p className="text-xs text-[#8B8D86] mt-0.5">
                  Ordered by operational urgency
                </p>
              </div>
              <span className="text-[11px] font-bold text-[#111111] bg-[#F5F5F2] px-2 py-0.5 rounded-full border border-[#E7E7E2]">
                {alerts.length} Items
              </span>
            </div>

            <div className="mt-3.5 space-y-3">
              {sortedAlerts.map((alert) => (
                <div
                  key={alert.id}
                  onClick={() => onNavigate(alert.targetTab, alert.relatedEntityId)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' || e.key === ' ') {
                      e.preventDefault();
                      onNavigate(alert.targetTab, alert.relatedEntityId);
                    }
                  }}
                  role="button"
                  tabIndex={0}
                  className="p-3.5 rounded-xl border border-[#E7E7E2] bg-[#F5F5F2] hover:border-[#111111] hover:bg-white transition-all cursor-pointer group focus-visible:ring-2 focus-visible:ring-[#111111]"
                  title={`Click to open ${alert.title}`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-bold text-xs text-[#111111] line-clamp-1 group-hover:text-black">
                      {alert.title}
                    </span>
                    <span
                      className={`text-[10px] font-bold px-2 py-0.5 rounded-full uppercase ${
                        alert.urgency === 'high'
                          ? 'bg-[#FDF2F2] text-[#B94A48] border border-[#F6CECE]'
                          : 'bg-[#FEF8EC] text-[#A87524] border border-[#F5DCB2]'
                      }`}
                    >
                      {alert.urgency}
                    </span>
                  </div>

                  <p className="text-[11px] text-[#8B8D86] mt-1.5 line-clamp-2 leading-relaxed">
                    {alert.whatHappened}
                  </p>

                  <div className="mt-2.5 pt-2 border-t border-[#E7E7E2] flex items-center justify-between text-xs">
                    <span className="text-[10px] text-[#8B8D86]">
                      {alert.type === 'overdue' ? 'Receivables' : alert.type === 'fx' ? 'FX Exposure' : 'Shipping'}
                    </span>
                    <button
                      onClick={(e) => {
                        e.stopPropagation();
                        onNavigate(alert.targetTab, alert.relatedEntityId);
                      }}
                      className="font-bold text-[#111111] hover:underline inline-flex items-center gap-1 text-[11px]"
                    >
                      <span>{alert.actionLabel}</span>
                      <ExternalLink className="w-3 h-3 text-[#111111]" />
                    </button>
                  </div>
                </div>
              ))}
            </div>
          </div>

          <div className="mt-4 pt-3 border-t border-[#F5F5F2] text-center">
            <span className="text-[11px] text-[#8B8D86]">
              Alerts update automatically as invoices & documents change
            </span>
          </div>
        </div>
      </div>

      {/* Lower Section: FX Exposure Summary & Upcoming Payments Table */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* FX Exposure Summary (1 Column) */}
        <div className="bg-white p-5 rounded-xl border border-[#E7E7E2] shadow-xs">
          <div className="flex items-center justify-between pb-3 border-b border-[#F5F5F2]">
            <div>
              <h3 className="font-bold text-sm text-[#111111]">FX Exposure Breakdown</h3>
              <p className="text-xs text-[#8B8D86] mt-0.5">Stored snapshot across major currencies</p>
            </div>
            <button
              onClick={() => onNavigate('fx-risk')}
              className="text-xs font-bold text-[#111111] hover:underline"
            >
              Calculator
            </button>
          </div>

          <div className="mt-4 space-y-4">
            {overview.fxExposures.map((item) => (
              <div key={item.currency} className="space-y-1.5">
                <div className="flex items-center justify-between text-xs">
                  <div className="flex items-center gap-1.5">
                    <span className="font-bold text-[#111111]">{item.currency}</span>
                    <span className="text-[#8B8D86] text-[11px]">(@ ₹{item.illustrativeRate})</span>
                  </div>
                  <div className="text-right">
                    <span className="font-bold text-[#111111]">
                      {item.symbol}{item.exposureAmount.toLocaleString()}
                    </span>
                    <span className="text-[#8B8D86] text-[11px] block">
                      ≈ ₹{item.inrLakh.toFixed(2)} Lakh
                    </span>
                  </div>
                </div>

                {/* Progress bar */}
                <div className="w-full h-2 bg-[#F5F5F2] rounded-full overflow-hidden border border-[#E7E7E2]">
                  <div
                    className="h-full bg-[#D9F83F] rounded-full"
                    style={{ width: `${item.sharePercent}%` }}
                    title={`${item.currency}: ${item.sharePercent}% of exposure snapshot`}
                  />
                </div>

                <div className="flex items-center justify-between text-[10px] text-[#8B8D86]">
                  <span>Share: {item.sharePercent}%</span>
                  <span>Prev cycle: {item.symbol}{item.previousExposureAmount.toLocaleString()}</span>
                </div>
              </div>
            ))}
          </div>

          <div className="mt-5 p-3 rounded-xl bg-[#F5F5F2] border border-[#E7E7E2] text-[11px] text-[#8B8D86]">
            <p className="font-bold text-[#111111] mb-0.5">Illustrative Rate & Snapshot Notice</p>
            Open invoice receivables total ₹{outstandingInrLakhs} L INR using {overview.convertedOutstanding.conversion_date} illustrative rates, while the FX exposure snapshot reflects ₹{overview.fxPortfolioTotalLakhs} L across stored currency buckets.
          </div>
        </div>

        {/* Upcoming Payments Table (2 Columns) */}
        <div className="lg:col-span-2 bg-white p-5 rounded-xl border border-[#E7E7E2] shadow-xs flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between pb-3 border-b border-[#F5F5F2]">
              <div>
                <h3 className="font-bold text-sm text-[#111111]">Active & Upcoming Invoices</h3>
                <p className="text-xs text-[#8B8D86] mt-0.5">Current cycle receivables from PostgreSQL</p>
              </div>
              <button
                onClick={() => onNavigate('invoices')}
                className="text-xs font-bold text-[#111111] hover:underline inline-flex items-center gap-1"
              >
                <span>View All Invoices</span>
                <ChevronRight className="w-3.5 h-3.5" />
              </button>
            </div>

            <div className="mt-3.5 overflow-x-auto">
              <table className="w-full text-left text-xs border-collapse">
                <thead>
                  <tr className="border-b border-[#E7E7E2] text-[#8B8D86] text-[11px] font-semibold bg-[#F5F5F2]">
                    <th className="py-2.5 px-3">Customer</th>
                    <th className="py-2.5 px-3">Invoice #</th>
                    <th className="py-2.5 px-3 text-right">Amount</th>
                    <th className="py-2.5 px-3">Due Date</th>
                    <th className="py-2.5 px-3">Status</th>
                    <th className="py-2.5 px-3 text-center">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#F5F5F2]">
                  {overview.recentInvoices.map((inv) => (
                    <tr key={inv.id} className="hover:bg-[#F5F5F2] transition-colors">
                      <td className="py-3 px-3 font-bold text-[#111111]">
                        {inv.customer}
                        <span className="block text-[10px] text-[#8B8D86] font-normal">{inv.country}</span>
                      </td>
                      <td className="py-3 px-3 text-[#8B8D86] font-mono text-[11px]">
                        {inv.invoiceNumber}
                      </td>
                      <td className="py-3 px-3 text-right font-bold text-[#111111]">
                        {CURRENCY_SYMBOLS[inv.currency] || ''}
                        {inv.amount.toLocaleString()} {inv.currency}
                      </td>
                      <td className="py-3 px-3 text-[#8B8D86]">
                        {inv.dueDate}
                      </td>
                      <td className="py-3 px-3">
                        <StatusBadge status={inv.status} size="sm" />
                      </td>
                      <td className="py-3 px-3 text-center">
                        <button
                          onClick={() => onSelectInvoice(inv)}
                          className="px-2.5 py-1 text-[11px] font-bold text-[#111111] bg-white hover:bg-[#F5F5F2] rounded-lg border border-[#E7E7E2] transition-colors inline-flex items-center gap-1 shadow-2xs"
                          title="View Invoice Details"
                        >
                          <Eye className="w-3 h-3 text-[#111111]" />
                          <span>Details</span>
                        </button>
                      </td>
                    </tr>
                  ))}
                  {overview.recentInvoices.length === 0 && (
                    <tr>
                      <td colSpan={6} className="py-8 text-center text-xs text-[#8B8D86]">
                        No invoice records found in PostgreSQL.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>

          <div className="mt-3 pt-3 border-t border-[#F5F5F2] flex items-center justify-between text-[11px] text-[#8B8D86]">
            <span>Showing top {overview.recentInvoices.length} records. Total recorded invoices: {overview.totalInvoices}</span>
            <span>PostgreSQL via FastAPI</span>
          </div>
        </div>
      </div>
    </div>
  );
};
