from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, PlainSerializer

from app.schemas.invoice import CurrencyLiteral, DecimalMoney, InvoiceResponse

DecimalRate = Annotated[
    Decimal,
    PlainSerializer(lambda v: f"{Decimal(v):.6f}", return_type=str, when_used="json"),
]


class CurrencyConvertedBucket(BaseModel):
    """Single-currency total with explicit FX conversion rate and effective date."""

    currency: CurrencyLiteral
    invoice_count: int
    total_amount: DecimalMoney
    target_currency: CurrencyLiteral
    rate_used: DecimalRate
    rate_effective_date: date
    converted_amount: DecimalMoney


class ConvertedTotalSummary(BaseModel):
    """Multi-currency converted aggregate with explicit rate provenance."""

    target_currency: CurrencyLiteral
    total_amount: DecimalMoney
    total_amount_lakhs: str
    conversion_date: date
    is_illustrative: bool
    rates_used: dict[str, DecimalRate]
    breakdown: list[CurrencyConvertedBucket]


class FXExposureItemResponse(BaseModel):
    """Stored FX exposure snapshot from PostgreSQL."""

    currency: Literal["USD", "EUR", "GBP"]
    symbol: str
    exposure_amount: DecimalMoney
    previous_exposure_amount: DecimalMoney
    change_percent: str
    illustrative_rate: DecimalRate
    inr_equivalent: DecimalMoney
    inr_lakhs: str
    share_percent: str
    as_of_date: date


class OverviewResponse(BaseModel):
    """Database-backed Overview KPIs, breakdowns, FX snapshot, and top invoices."""

    as_of_date: date
    is_simulated_data: bool
    data_notice: str
    total_invoices: int
    outstanding_invoice_count: int
    paid_invoice_count: int
    overdue_invoice_count: int
    due_soon_invoice_count: int
    upcoming_invoice_count: int
    status_distribution: dict[str, int]
    outstanding_by_currency: list[CurrencyConvertedBucket]
    converted_outstanding: ConvertedTotalSummary
    overdue_by_currency: list[CurrencyConvertedBucket]
    converted_overdue: ConvertedTotalSummary
    fx_exposures: list[FXExposureItemResponse]
    fx_portfolio_total_inr: DecimalMoney
    fx_portfolio_total_lakhs: str
    fx_portfolio_change_percent: str
    cash_flow_opening_balance: DecimalMoney
    cash_flow_opening_balance_lakhs: str
    top_overdue_invoice: InvoiceResponse | None
    recent_invoices: list[InvoiceResponse]


class CashFlowMonthResponse(BaseModel):
    """Monthly projected inflows, outflows, net change, and running balance."""

    month_code: str
    period_start: date
    label: str
    short_label: str
    currency: Literal["INR"]
    opening_balance: DecimalMoney
    inflows: DecimalMoney
    outflows: DecimalMoney
    net_change: DecimalMoney
    closing_balance: DecimalMoney
    opening_balance_lakhs: str
    inflows_lakhs: str
    outflows_lakhs: str
    net_change_lakhs: str
    closing_balance_lakhs: str
    is_deficit: bool
    notes: str | None


class CashFlowResponse(BaseModel):
    """Deterministic cash-flow aggregation derived from PostgreSQL cash_flow_entries."""

    currency: Literal["INR"]
    is_simulated_forecast: bool
    forecast_notice: str
    months_requested: int | None
    opening_balance: DecimalMoney
    total_inflows: DecimalMoney
    total_outflows: DecimalMoney
    total_net_change: DecimalMoney
    closing_balance: DecimalMoney
    opening_balance_lakhs: str
    total_inflows_lakhs: str
    total_outflows_lakhs: str
    total_net_change_lakhs: str
    closing_balance_lakhs: str
    deficit_months: list[str]
    months: list[CashFlowMonthResponse]
