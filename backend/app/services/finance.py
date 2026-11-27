from dataclasses import dataclass
from datetime import date, datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
import uuid

from sqlalchemy import asc, desc, func, or_, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, joinedload

from app.models import CashFlowEntry, Customer, FXExposure, FXRate, Invoice

TWO_DP = Decimal("0.01")
LAKH_DIVISOR = Decimal("100000")

ALLOWED_INVOICE_STATUS_TRANSITIONS: dict[str, set[str]] = {
    "Upcoming": {"Due soon", "Overdue", "Paid"},
    "Due soon": {"Overdue", "Paid"},
    "Overdue": {"Paid"},
    "Paid": {"Overdue", "Due soon", "Upcoming"},
}


class MissingFXRateError(ValueError):
    """Raised when converting currencies without an explicit stored FX rate."""


class InvoiceNotFoundError(LookupError):
    """Raised when a requested invoice ID does not exist."""


class UnauthorizedDemoActionError(PermissionError):
    """Raised when a simulated status update lacks explicit authorization."""


class InvalidInvoiceTransitionError(ValueError):
    """Raised when an invoice status transition violates allowed state rules."""


@dataclass(frozen=True)
class CurrencyTotal:
    """Unmixed outstanding receivable total in a single currency."""

    currency: str
    invoice_count: int
    total_amount: Decimal


@dataclass(frozen=True)
class ConvertedCurrencyBreakdown:
    """Currency bucket converted using an explicit FX rate and effective date."""

    currency: str
    invoice_count: int
    original_amount: Decimal
    target_currency: str
    rate_used: Decimal
    rate_effective_date: date
    converted_amount: Decimal


@dataclass(frozen=True)
class ConvertedTotals:
    """Aggregated total across currencies with full conversion provenance."""

    target_currency: str
    total_amount: Decimal
    breakdown: list[ConvertedCurrencyBreakdown]


@dataclass(frozen=True)
class OverdueInvoiceItem:
    """Overdue invoice detail with days overdue relative to reference date."""

    invoice: Invoice
    days_overdue: int | None


@dataclass(frozen=True)
class CashFlowMonthProjection:
    """Single cash-flow period with deterministic net change and running balance."""

    month_code: str
    period_start: date
    label: str
    short_label: str
    currency: str
    opening_balance: Decimal
    inflows: Decimal
    outflows: Decimal
    net_change: Decimal
    closing_balance: Decimal
    is_deficit: bool
    notes: str | None


@dataclass(frozen=True)
class CashFlowSummary:
    """Aggregated cash-flow forecast derived from stored database rows."""

    currency: str
    opening_balance: Decimal
    total_inflows: Decimal
    total_outflows: Decimal
    total_net_change: Decimal
    closing_balance: Decimal
    deficit_months: list[str]
    months: list[CashFlowMonthProjection]


def _quantize_money(value: Decimal) -> Decimal:
    return value.quantize(TWO_DP, rounding=ROUND_HALF_UP)


def list_invoices(
    db: Session,
    *,
    status: str | None = None,
    customer_name: str | None = None,
    customer_id: uuid.UUID | None = None,
    currency: str | None = None,
    due_after: date | None = None,
    due_before: date | None = None,
) -> list[Invoice]:
    """Query invoices filtered by status, customer, currency, and due-date range."""
    stmt = (
        select(Invoice)
        .options(joinedload(Invoice.customer))
        .join(Invoice.customer)
        .order_by(asc(Invoice.due_date), asc(Invoice.invoice_number))
    )

    if status is not None:
        stmt = stmt.where(Invoice.status == status)
    if customer_id is not None:
        stmt = stmt.where(Invoice.customer_id == customer_id)
    if customer_name is not None:
        stmt = stmt.where(Customer.name.ilike(f"%{customer_name.strip()}%"))
    if currency is not None:
        stmt = stmt.where(Invoice.currency == currency.upper())
    if due_after is not None:
        stmt = stmt.where(Invoice.due_date >= due_after)
    if due_before is not None:
        stmt = stmt.where(Invoice.due_date <= due_before)

    return list(db.scalars(stmt).all())


def get_currency_wise_outstanding(db: Session) -> dict[str, CurrencyTotal]:
    """Return open (non-Paid) invoice totals grouped strictly by currency."""
    stmt = (
        select(
            Invoice.currency,
            func.count(Invoice.id),
            func.coalesce(func.sum(Invoice.amount), Decimal("0.00")),
        )
        .where(Invoice.status != "Paid")
        .group_by(Invoice.currency)
        .order_by(asc(Invoice.currency))
    )

    totals: dict[str, CurrencyTotal] = {}
    for currency, count, total in db.execute(stmt).all():
        totals[currency] = CurrencyTotal(
            currency=currency,
            invoice_count=int(count),
            total_amount=_quantize_money(Decimal(total)),
        )
    return totals


def get_fx_rate(
    db: Session,
    *,
    base_currency: str,
    quote_currency: str = "INR",
    as_of_date: date | None = None,
) -> FXRate:
    """Fetch the most recent explicit FX rate on or before `as_of_date`."""
    base = base_currency.upper()
    quote = quote_currency.upper()
    stmt = select(FXRate).where(
        FXRate.base_currency == base,
        FXRate.quote_currency == quote,
    )
    if as_of_date is not None:
        stmt = stmt.where(FXRate.effective_date <= as_of_date)
    stmt = stmt.order_by(desc(FXRate.effective_date), desc(FXRate.created_at)).limit(1)

    rate_record = db.scalar(stmt)
    if rate_record is None:
        date_hint = f" on or before {as_of_date.isoformat()}" if as_of_date else ""
        raise MissingFXRateError(
            f"No FX rate found in database for {base}/{quote}{date_hint}."
        )
    return rate_record


def convert_currency_totals(
    db: Session,
    *,
    currency_totals: dict[str, CurrencyTotal],
    target_currency: str = "INR",
    as_of_date: date | None = None,
) -> ConvertedTotals:
    """Convert currency-bucketed totals using explicit stored FX rates and effective dates."""
    target = target_currency.upper()
    breakdown: list[ConvertedCurrencyBreakdown] = []
    grand_total = Decimal("0.00")

    for currency, bucket in sorted(currency_totals.items()):
        if currency == target:
            effective_dt = as_of_date or date.today()
            rate_val = Decimal("1.000000")
            converted = _quantize_money(bucket.total_amount)
        else:
            fx_row = get_fx_rate(
                db,
                base_currency=currency,
                quote_currency=target,
                as_of_date=as_of_date,
            )
            effective_dt = fx_row.effective_date
            rate_val = Decimal(fx_row.rate)
            converted = _quantize_money(bucket.total_amount * rate_val)

        grand_total = _quantize_money(grand_total + converted)
        breakdown.append(
            ConvertedCurrencyBreakdown(
                currency=currency,
                invoice_count=bucket.invoice_count,
                original_amount=bucket.total_amount,
                target_currency=target,
                rate_used=rate_val,
                rate_effective_date=effective_dt,
                converted_amount=converted,
            )
        )

    return ConvertedTotals(
        target_currency=target,
        total_amount=grand_total,
        breakdown=breakdown,
    )


def get_outstanding_totals_converted(
    db: Session,
    *,
    target_currency: str = "INR",
    as_of_date: date | None = None,
) -> ConvertedTotals:
    """Compute outstanding receivables across currencies using explicit DB FX rates."""
    buckets = get_currency_wise_outstanding(db)
    return convert_currency_totals(
        db,
        currency_totals=buckets,
        target_currency=target_currency,
        as_of_date=as_of_date,
    )


def get_overdue_invoices(
    db: Session,
    *,
    reference_date: date | None = None,
) -> list[OverdueInvoiceItem]:
    """Identify overdue invoices by status or past-due date without including Paid invoices."""
    stmt = (
        select(Invoice)
        .options(joinedload(Invoice.customer))
        .where(Invoice.status != "Paid")
        .order_by(asc(Invoice.due_date), asc(Invoice.invoice_number))
    )

    if reference_date is None:
        stmt = stmt.where(Invoice.status == "Overdue")
    else:
        stmt = stmt.where(
            or_(Invoice.status == "Overdue", Invoice.due_date < reference_date)
        )

    invoices = list(db.scalars(stmt).all())
    return [
        OverdueInvoiceItem(
            invoice=inv,
            days_overdue=max(0, (reference_date - inv.due_date).days)
            if reference_date is not None
            else None,
        )
        for inv in invoices
    ]


def get_overdue_totals_by_currency(
    db: Session,
    *,
    reference_date: date | None = None,
) -> dict[str, CurrencyTotal]:
    """Aggregate overdue invoice totals grouped strictly by currency."""
    items = get_overdue_invoices(db, reference_date=reference_date)
    grouped: dict[str, list[Decimal]] = {}
    for item in items:
        grouped.setdefault(item.invoice.currency, []).append(Decimal(item.invoice.amount))

    return {
        currency: CurrencyTotal(
            currency=currency,
            invoice_count=len(amounts),
            total_amount=_quantize_money(sum(amounts, Decimal("0.00"))),
        )
        for currency, amounts in sorted(grouped.items())
    }


def get_cash_flow_summary(
    db: Session,
    *,
    months: int | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
) -> CashFlowSummary:
    """Aggregate projected monthly inflows, outflows, and cumulative balance from DB."""
    if start_date is not None and end_date is not None and end_date < start_date:
        raise ValueError("end_date must be on or after start_date.")

    stmt = select(CashFlowEntry)
    if start_date is not None:
        stmt = stmt.where(CashFlowEntry.period_start >= start_date)
    if end_date is not None:
        stmt = stmt.where(CashFlowEntry.period_start <= end_date)
    stmt = stmt.order_by(asc(CashFlowEntry.period_start))
    if months is not None:
        if months <= 0:
            raise ValueError("months must be a positive integer.")
        stmt = stmt.limit(months)

    rows = list(db.scalars(stmt).all())
    if not rows:
        zero = Decimal("0.00")
        return CashFlowSummary(
            currency="INR",
            opening_balance=zero,
            total_inflows=zero,
            total_outflows=zero,
            total_net_change=zero,
            closing_balance=zero,
            deficit_months=[],
            months=[],
        )

    initial_opening = _quantize_money(Decimal(rows[0].opening_balance))
    running_balance = initial_opening
    total_inflows = Decimal("0.00")
    total_outflows = Decimal("0.00")
    deficit_months: list[str] = []
    projections: list[CashFlowMonthProjection] = []

    for row in rows:
        period_opening = running_balance
        inflows = _quantize_money(Decimal(row.inflows))
        outflows = _quantize_money(Decimal(row.outflows))
        net_change = _quantize_money(inflows - outflows)
        running_balance = _quantize_money(period_opening + net_change)
        is_deficit = inflows < outflows
        if is_deficit:
            deficit_months.append(row.short_label)

        total_inflows = _quantize_money(total_inflows + inflows)
        total_outflows = _quantize_money(total_outflows + outflows)

        projections.append(
            CashFlowMonthProjection(
                month_code=row.month_code,
                period_start=row.period_start,
                label=row.label,
                short_label=row.short_label,
                currency=row.currency,
                opening_balance=period_opening,
                inflows=inflows,
                outflows=outflows,
                net_change=net_change,
                closing_balance=running_balance,
                is_deficit=is_deficit,
                notes=row.notes,
            )
        )

    return CashFlowSummary(
        currency=rows[0].currency,
        opening_balance=initial_opening,
        total_inflows=total_inflows,
        total_outflows=total_outflows,
        total_net_change=_quantize_money(total_inflows - total_outflows),
        closing_balance=running_balance,
        deficit_months=deficit_months,
        months=projections,
    )


def compute_overdue_metadata(
    invoice: Invoice,
    *,
    reference_date: date | None = None,
) -> tuple[bool, bool, int, date]:
    """Distinguish stored status from date-derived overdue state using reference_date."""
    effective_ref = reference_date or date.today()
    is_past_due = invoice.status != "Paid" and invoice.due_date < effective_ref
    days_past_due = max(0, (effective_ref - invoice.due_date).days) if is_past_due else 0
    is_overdue = invoice.status == "Overdue" or is_past_due
    return is_past_due, is_overdue, days_past_due, effective_ref


def query_invoices_paginated(
    db: Session,
    *,
    status: str | None = None,
    customer: str | None = None,
    currency: str | None = None,
    search: str | None = None,
    sort_by: str = "due_date",
    sort_order: str = "asc",
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[Invoice], int, dict[str, int]]:
    """Query invoices with filtering, search, sorting, pagination, and global status counts."""
    filters = []
    if status is not None:
        filters.append(Invoice.status == status)
    if customer is not None and customer.strip():
        filters.append(Customer.name.ilike(f"%{customer.strip()}%"))
    if currency is not None:
        filters.append(Invoice.currency == currency.upper())
    if search is not None and search.strip():
        term = f"%{search.strip()}%"
        filters.append(
            or_(
                Invoice.invoice_number.ilike(term),
                Customer.name.ilike(term),
                Invoice.shipping_reference.ilike(term),
            )
        )

    total_stmt = select(func.count(Invoice.id)).join(Invoice.customer)
    for condition in filters:
        total_stmt = total_stmt.where(condition)
    total = int(db.scalar(total_stmt) or 0)

    sort_column_map = {
        "due_date": Invoice.due_date,
        "amount": Invoice.amount,
        "customer": Customer.name,
        "issue_date": Invoice.issue_date,
        "invoice_number": Invoice.invoice_number,
        "status": Invoice.status,
    }
    sort_col = sort_column_map.get(sort_by, Invoice.due_date)
    primary_order = desc(sort_col) if sort_order == "desc" else asc(sort_col)

    items_stmt = (
        select(Invoice)
        .options(joinedload(Invoice.customer))
        .join(Invoice.customer)
    )
    for condition in filters:
        items_stmt = items_stmt.where(condition)
    items_stmt = (
        items_stmt.order_by(primary_order, asc(Invoice.invoice_number))
        .limit(limit)
        .offset(offset)
    )
    items = list(db.scalars(items_stmt).all())

    counts_rows = db.execute(
        select(Invoice.status, func.count(Invoice.id)).group_by(Invoice.status)
    ).all()
    status_counts = {"Overdue": 0, "Due soon": 0, "Upcoming": 0, "Paid": 0}
    for st, cnt in counts_rows:
        status_counts[str(st)] = int(cnt)

    return items, total, status_counts


def get_invoice_by_id(db: Session, invoice_id: uuid.UUID) -> Invoice:
    """Fetch a single invoice with customer details or raise InvoiceNotFoundError."""
    stmt = (
        select(Invoice)
        .options(joinedload(Invoice.customer))
        .where(Invoice.id == invoice_id)
    )
    invoice = db.scalar(stmt)
    if invoice is None:
        raise InvoiceNotFoundError(f"Invoice {invoice_id} was not found.")
    return invoice


def update_invoice_status(
    db: Session,
    *,
    invoice_id: uuid.UUID,
    new_status: str,
    authorized_demo_action: bool,
) -> tuple[Invoice, str]:
    """Persist an explicitly authorized simulated invoice status transition."""
    if not authorized_demo_action:
        raise UnauthorizedDemoActionError(
            "Simulated invoice status updates require authorized_demo_action=true."
        )

    invoice = get_invoice_by_id(db, invoice_id)
    previous_status = invoice.status

    if new_status == previous_status:
        raise InvalidInvoiceTransitionError(
            f"Invoice {invoice.invoice_number} is already in '{previous_status}' status."
        )

    allowed_targets = ALLOWED_INVOICE_STATUS_TRANSITIONS.get(previous_status, set())
    if new_status not in allowed_targets:
        raise InvalidInvoiceTransitionError(
            f"Transition from '{previous_status}' to '{new_status}' is not permitted."
        )

    invoice.status = new_status
    invoice.paid_at = datetime.now(timezone.utc) if new_status == "Paid" else None

    try:
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        raise exc

    db.refresh(invoice)
    # Ensure customer relationship remains loaded after refresh
    _ = invoice.customer
    return invoice, previous_status


def format_lakhs(amount_inr: Decimal, places: int = 1) -> str:
    """Convert exact INR Decimal to lakh string with deterministic HALF_UP rounding."""
    quant = Decimal("1") if places == 0 else Decimal(f"1.{'0' * places}")
    return f"{(amount_inr / LAKH_DIVISOR).quantize(quant, rounding=ROUND_HALF_UP)}"


def get_fx_exposures(
    db: Session,
    *,
    as_of_date: date | None = None,
) -> list[FXExposure]:
    """Fetch stored FX exposure snapshots for the latest or requested as_of_date."""
    target_date = as_of_date
    if target_date is None:
        target_date = db.scalar(select(func.max(FXExposure.as_of_date)))
    if target_date is None:
        return []

    stmt = (
        select(FXExposure)
        .where(FXExposure.as_of_date == target_date)
        .order_by(desc(FXExposure.exposure_amount))
    )
    return list(db.scalars(stmt).all())


@dataclass(frozen=True)
class OverviewMetrics:
    """Database-derived financial overview summary."""

    as_of_date: date
    total_invoices: int
    outstanding_invoice_count: int
    paid_invoice_count: int
    overdue_invoice_count: int
    due_soon_invoice_count: int
    upcoming_invoice_count: int
    status_distribution: dict[str, int]
    converted_outstanding: ConvertedTotals
    converted_overdue: ConvertedTotals
    fx_exposures: list[FXExposure]
    fx_portfolio_total_inr: Decimal
    fx_portfolio_change_percent: Decimal
    cash_flow_opening_balance: Decimal
    top_overdue_invoice: Invoice | None
    recent_invoices: list[Invoice]


def get_overview_metrics(
    db: Session,
    *,
    target_currency: str = "INR",
    fx_as_of_date: date | None = None,
    reference_date: date | None = None,
) -> OverviewMetrics:
    """Compute Overview KPIs and breakdowns strictly from PostgreSQL records."""
    effective_ref = reference_date or date.today()
    recent_invoices, total_invoices, status_counts = query_invoices_paginated(
        db,
        sort_by="due_date",
        sort_order="asc",
        limit=5,
        offset=0,
    )

    paid_count = status_counts.get("Paid", 0)
    overdue_count = status_counts.get("Overdue", 0)
    due_soon_count = status_counts.get("Due soon", 0)
    upcoming_count = status_counts.get("Upcoming", 0)
    outstanding_count = total_invoices - paid_count

    outstanding_buckets = get_currency_wise_outstanding(db)
    converted_outstanding = convert_currency_totals(
        db,
        currency_totals=outstanding_buckets,
        target_currency=target_currency,
        as_of_date=fx_as_of_date,
    )

    overdue_items = get_overdue_invoices(db, reference_date=None)
    overdue_buckets = get_overdue_totals_by_currency(db, reference_date=None)
    converted_overdue = convert_currency_totals(
        db,
        currency_totals=overdue_buckets,
        target_currency=target_currency,
        as_of_date=fx_as_of_date,
    )

    exposures = get_fx_exposures(db, as_of_date=fx_as_of_date)
    fx_total_inr = Decimal("0.00")
    prev_total_inr = Decimal("0.00")
    for exp in exposures:
        rate_val = Decimal(exp.illustrative_rate)
        fx_total_inr = _quantize_money(fx_total_inr + Decimal(exp.exposure_amount) * rate_val)
        prev_total_inr = _quantize_money(
            prev_total_inr + Decimal(exp.previous_exposure_amount) * rate_val
        )

    if prev_total_inr > Decimal("0.00"):
        fx_change_pct = (
            ((fx_total_inr - prev_total_inr) / prev_total_inr) * Decimal("100")
        ).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    else:
        fx_change_pct = Decimal("0.0")

    cash_summary = get_cash_flow_summary(db)

    return OverviewMetrics(
        as_of_date=fx_as_of_date or effective_ref,
        total_invoices=total_invoices,
        outstanding_invoice_count=outstanding_count,
        paid_invoice_count=paid_count,
        overdue_invoice_count=overdue_count,
        due_soon_invoice_count=due_soon_count,
        upcoming_invoice_count=upcoming_count,
        status_distribution=status_counts,
        converted_outstanding=converted_outstanding,
        converted_overdue=converted_overdue,
        fx_exposures=exposures,
        fx_portfolio_total_inr=fx_total_inr,
        fx_portfolio_change_percent=fx_change_pct,
        cash_flow_opening_balance=cash_summary.opening_balance,
        top_overdue_invoice=overdue_items[0].invoice if overdue_items else None,
        recent_invoices=recent_invoices,
    )
