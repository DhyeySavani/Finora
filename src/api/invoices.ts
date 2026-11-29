import { Invoice, InvoiceStatus } from '../types';
import { apiRequest } from './client';

export interface CustomerApiDto {
  id: string;
  name: string;
  country: string;
  contact_email: string;
  default_currency: 'USD' | 'EUR' | 'GBP' | 'INR';
  payment_terms: string;
}

export interface InvoiceApiDto {
  id: string;
  external_id: string;
  invoice_number: string;
  customer_id: string;
  customer: CustomerApiDto;
  currency: 'USD' | 'EUR' | 'GBP';
  amount: string;
  inr_equivalent_snapshot: string;
  issue_date: string;
  due_date: string;
  status: InvoiceStatus;
  is_past_due: boolean;
  is_overdue: boolean;
  days_past_due: number;
  reference_date: string;
  paid_at: string | null;
  payment_terms: string;
  description: string;
  shipping_reference: string;
  created_at: string;
  updated_at: string;
}

export interface InvoiceListApiResponse {
  items: InvoiceApiDto[];
  total: number;
  limit: number;
  offset: number;
  status_counts: Record<string, number>;
}

export interface InvoiceStatusUpdateApiResponse {
  invoice: InvoiceApiDto;
  previous_status: InvoiceStatus;
  simulation_notice: string;
}

export interface InvoiceQueryParams {
  status?: InvoiceStatus;
  customer?: string;
  currency?: 'USD' | 'EUR' | 'GBP';
  search?: string;
  sort_by?: 'due_date' | 'amount' | 'customer' | 'issue_date' | 'invoice_number' | 'status';
  sort_order?: 'asc' | 'desc';
  limit?: number;
  offset?: number;
}

export function mapInvoiceDtoToModel(dto: InvoiceApiDto): Invoice {
  return {
    id: dto.id,
    externalId: dto.external_id,
    invoiceNumber: dto.invoice_number,
    customer: dto.customer.name,
    country: dto.customer.country,
    currency: dto.currency,
    amount: Number(dto.amount),
    amountDecimal: dto.amount,
    inrEquivalent: Number(dto.inr_equivalent_snapshot),
    issueDate: dto.issue_date,
    dueDate: dto.due_date,
    status: dto.status,
    isPastDue: dto.is_past_due,
    isOverdueByDate: dto.is_overdue,
    daysPastDue: dto.days_past_due,
    referenceDate: dto.reference_date,
    paidAt: dto.paid_at,
    paymentTerms: dto.payment_terms,
    description: dto.description,
    shippingReference: dto.shipping_reference,
    contactEmail: dto.customer.contact_email,
  };
}

export async function fetchInvoices(
  params: InvoiceQueryParams = {},
  signal?: AbortSignal
): Promise<{
  items: Invoice[];
  total: number;
  statusCounts: Record<string, number>;
}> {
  const query = new URLSearchParams();
  if (params.status) query.set('status', params.status);
  if (params.customer) query.set('customer', params.customer);
  if (params.currency) query.set('currency', params.currency);
  if (params.search) query.set('search', params.search);
  if (params.sort_by) query.set('sort_by', params.sort_by);
  if (params.sort_order) query.set('sort_order', params.sort_order);
  if (params.limit !== undefined) query.set('limit', String(params.limit));
  if (params.offset !== undefined) query.set('offset', String(params.offset));

  const qs = query.toString();
  const data = await apiRequest<InvoiceListApiResponse>(
    `/api/v1/invoices${qs ? `?${qs}` : ''}`,
    { method: 'GET', signal }
  );

  return {
    items: data.items.map(mapInvoiceDtoToModel),
    total: data.total,
    statusCounts: data.status_counts,
  };
}

export async function fetchInvoiceById(
  invoiceId: string,
  signal?: AbortSignal
): Promise<Invoice> {
  const dto = await apiRequest<InvoiceApiDto>(`/api/v1/invoices/${invoiceId}`, {
    method: 'GET',
    signal,
  });
  return mapInvoiceDtoToModel(dto);
}

export async function updateInvoiceStatus(
  invoiceId: string,
  status: InvoiceStatus,
  authorizedDemoAction = true
): Promise<{
  invoice: Invoice;
  previousStatus: InvoiceStatus;
  simulationNotice: string;
}> {
  const data = await apiRequest<InvoiceStatusUpdateApiResponse>(
    `/api/v1/invoices/${invoiceId}/status`,
    {
      method: 'PATCH',
      body: JSON.stringify({
        status,
        authorized_demo_action: authorizedDemoAction,
      }),
    }
  );

  return {
    invoice: mapInvoiceDtoToModel(data.invoice),
    previousStatus: data.previous_status,
    simulationNotice: data.simulation_notice,
  };
}
