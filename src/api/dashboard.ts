import { CashFlowMonth, FXExposureRecord, Invoice } from '../types';
import { apiRequest } from './client';
import { InvoiceApiDto, mapInvoiceDtoToModel } from './invoices';

export interface CurrencyConvertedBucketDto {
  currency: 'USD' | 'EUR' | 'GBP' | 'INR';
  invoice_count: number;
  total_amount: string;
  target_currency: 'USD' | 'EUR' | 'GBP' | 'INR';
  rate_used: string;
  rate_effective_date: string;
  converted_amount: string;
}

export interface ConvertedTotalSummaryDto {
  target_currency: 'USD' | 'EUR' | 'GBP' | 'INR';
  total_amount: string;
  total_amount_lakhs: string;
  conversion_date: string;
  is_illustrative: boolean;
  rates_used: Record<string, string>;
  breakdown: CurrencyConvertedBucketDto[];
}

export interface FXExposureItemDto {
  currency: 'USD' | 'EUR' | 'GBP';
  symbol: string;
  exposure_amount: string;
  previous_exposure_amount: string;
  change_percent: string;
  illustrative_rate: string;
  inr_equivalent: string;
  inr_lakhs: string;
  share_percent: string;
  as_of_date: string;
}

export interface OverviewApiDto {
  as_of_date: string;
  is_simulated_data: boolean;
  data_notice: string;
  total_invoices: number;
  outstanding_invoice_count: number;
  paid_invoice_count: number;
  overdue_invoice_count: number;
  due_soon_invoice_count: number;
  upcoming_invoice_count: number;
  status_distribution: Record<string, number>;
  outstanding_by_currency: CurrencyConvertedBucketDto[];
  converted_outstanding: ConvertedTotalSummaryDto;
  overdue_by_currency: CurrencyConvertedBucketDto[];
  converted_overdue: ConvertedTotalSummaryDto;
  fx_exposures: FXExposureItemDto[];
  fx_portfolio_total_inr: string;
  fx_portfolio_total_lakhs: string;
  fx_portfolio_change_percent: string;
  cash_flow_opening_balance: string;
  cash_flow_opening_balance_lakhs: string;
  top_overdue_invoice: InvoiceApiDto | null;
  recent_invoices: InvoiceApiDto[];
}

export interface CashFlowMonthApiDto {
  month_code: string;
  period_start: string;
  label: string;
  short_label: string;
  currency: 'INR';
  opening_balance: string;
  inflows: string;
  outflows: string;
  net_change: string;
  closing_balance: string;
  opening_balance_lakhs: string;
  inflows_lakhs: string;
  outflows_lakhs: string;
  net_change_lakhs: string;
  closing_balance_lakhs: string;
  is_deficit: boolean;
  notes: string | null;
}

export interface CashFlowApiDto {
  currency: 'INR';
  is_simulated_forecast: boolean;
  forecast_notice: string;
  months_requested: number | null;
  opening_balance: string;
  total_inflows: string;
  total_outflows: string;
  total_net_change: string;
  closing_balance: string;
  opening_balance_lakhs: string;
  total_inflows_lakhs: string;
  total_outflows_lakhs: string;
  total_net_change_lakhs: string;
  closing_balance_lakhs: string;
  deficit_months: string[];
  months: CashFlowMonthApiDto[];
}

export interface OverviewData {
  asOfDate: string;
  isSimulatedData: boolean;
  dataNotice: string;
  totalInvoices: number;
  outstandingInvoiceCount: number;
  paidInvoiceCount: number;
  overdueInvoiceCount: number;
  dueSoonInvoiceCount: number;
  upcomingInvoiceCount: number;
  statusDistribution: Record<string, number>;
  outstandingByCurrency: CurrencyConvertedBucketDto[];
  convertedOutstanding: ConvertedTotalSummaryDto;
  overdueByCurrency: CurrencyConvertedBucketDto[];
  convertedOverdue: ConvertedTotalSummaryDto;
  fxExposures: FXExposureRecord[];
  fxPortfolioTotalInr: number;
  fxPortfolioTotalLakhs: string;
  fxPortfolioChangePercent: string;
  cashFlowOpeningBalanceLakhs: string;
  topOverdueInvoice: Invoice | null;
  recentInvoices: Invoice[];
}

export interface CashFlowDashboardData {
  currency: 'INR';
  isSimulatedForecast: boolean;
  forecastNotice: string;
  openingBalanceInr: number;
  openingBalanceLakhs: number;
  totalInflowsLakhs: number;
  totalOutflowsLakhs: number;
  totalNetChangeLakhs: number;
  closingBalanceLakhs: number;
  deficitMonths: string[];
  months: CashFlowMonth[];
}

export async function fetchOverview(
  params: {
    targetCurrency?: 'INR' | 'USD' | 'EUR' | 'GBP';
    fxAsOfDate?: string;
    referenceDate?: string;
  } = {},
  signal?: AbortSignal
): Promise<OverviewData> {
  const query = new URLSearchParams();
  if (params.targetCurrency) query.set('target_currency', params.targetCurrency);
  if (params.fxAsOfDate) query.set('fx_as_of_date', params.fxAsOfDate);
  if (params.referenceDate) query.set('reference_date', params.referenceDate);

  const qs = query.toString();
  const dto = await apiRequest<OverviewApiDto>(
    `/api/v1/overview${qs ? `?${qs}` : ''}`,
    { method: 'GET', signal }
  );

  return {
    asOfDate: dto.as_of_date,
    isSimulatedData: dto.is_simulated_data,
    dataNotice: dto.data_notice,
    totalInvoices: dto.total_invoices,
    outstandingInvoiceCount: dto.outstanding_invoice_count,
    paidInvoiceCount: dto.paid_invoice_count,
    overdueInvoiceCount: dto.overdue_invoice_count,
    dueSoonInvoiceCount: dto.due_soon_invoice_count,
    upcomingInvoiceCount: dto.upcoming_invoice_count,
    statusDistribution: dto.status_distribution,
    outstandingByCurrency: dto.outstanding_by_currency,
    convertedOutstanding: dto.converted_outstanding,
    overdueByCurrency: dto.overdue_by_currency,
    convertedOverdue: dto.converted_overdue,
    fxExposures: dto.fx_exposures.map((item) => ({
      currency: item.currency,
      symbol: item.symbol,
      exposureAmount: Number(item.exposure_amount),
      illustrativeRate: Number(item.illustrative_rate),
      inrEquivalent: Number(item.inr_equivalent),
      inrLakh: Number(item.inr_lakhs),
      previousExposureAmount: Number(item.previous_exposure_amount),
      sharePercent: Number(item.share_percent),
    })),
    fxPortfolioTotalInr: Number(dto.fx_portfolio_total_inr),
    fxPortfolioTotalLakhs: dto.fx_portfolio_total_lakhs,
    fxPortfolioChangePercent: dto.fx_portfolio_change_percent,
    cashFlowOpeningBalanceLakhs: dto.cash_flow_opening_balance_lakhs,
    topOverdueInvoice: dto.top_overdue_invoice
      ? mapInvoiceDtoToModel(dto.top_overdue_invoice)
      : null,
    recentInvoices: dto.recent_invoices.map(mapInvoiceDtoToModel),
  };
}

export async function fetchCashFlow(
  months?: 3 | 6,
  signal?: AbortSignal
): Promise<CashFlowDashboardData> {
  const query = new URLSearchParams();
  if (months !== undefined) query.set('months', String(months));
  const qs = query.toString();

  const dto = await apiRequest<CashFlowApiDto>(
    `/api/v1/cash-flow${qs ? `?${qs}` : ''}`,
    { method: 'GET', signal }
  );

  return {
    currency: dto.currency,
    isSimulatedForecast: dto.is_simulated_forecast,
    forecastNotice: dto.forecast_notice,
    openingBalanceInr: Number(dto.opening_balance),
    openingBalanceLakhs: Number(dto.opening_balance_lakhs),
    totalInflowsLakhs: Number(dto.total_inflows_lakhs),
    totalOutflowsLakhs: Number(dto.total_outflows_lakhs),
    totalNetChangeLakhs: Number(dto.total_net_change_lakhs),
    closingBalanceLakhs: Number(dto.closing_balance_lakhs),
    deficitMonths: dto.deficit_months,
    months: dto.months.map((m) => ({
      monthId: m.month_code,
      label: m.label,
      shortLabel: m.short_label,
      inflows: Number(m.inflows_lakhs),
      outflows: Number(m.outflows_lakhs),
      netChange: Number(m.net_change_lakhs),
      closingBalance: Number(m.closing_balance_lakhs),
      notes: m.notes ?? undefined,
    })),
  };
}
