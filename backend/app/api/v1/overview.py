from datetime import date
from decimal import Decimal, ROUND_HALF_UP

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.v1.serializers import serialize_invoice
from app.db.session import get_db
from app.schemas.dashboard import (
    ConvertedTotalSummary,
    CurrencyConvertedBucket,
    FXExposureItemResponse,
    OverviewResponse,
)
from app.schemas.invoice import CurrencyLiteral
from app.services.finance import (
    ConvertedTotals,
    MissingFXRateError,
    format_lakhs,
    get_overview_metrics,
)

router = APIRouter(prefix="/api/v1/overview", tags=["overview"])


def _to_converted_summary(converted: ConvertedTotals) -> tuple[list[CurrencyConvertedBucket], ConvertedTotalSummary]:
    buckets = [
        CurrencyConvertedBucket(
            currency=item.currency,  # type: ignore[arg-type]
            invoice_count=item.invoice_count,
            total_amount=item.original_amount,
            target_currency=item.target_currency,  # type: ignore[arg-type]
            rate_used=item.rate_used,
            rate_effective_date=item.rate_effective_date,
            converted_amount=item.converted_amount,
        )
        for item in converted.breakdown
    ]
    conversion_date = (
        max(b.rate_effective_date for b in buckets) if buckets else date.today()
    )
    rates_used = {b.currency: b.rate_used for b in buckets}
    summary = ConvertedTotalSummary(
        target_currency=converted.target_currency,  # type: ignore[arg-type]
        total_amount=converted.total_amount,
        total_amount_lakhs=format_lakhs(converted.total_amount, places=2),
        conversion_date=conversion_date,
        is_illustrative=True,
        rates_used=rates_used,
        breakdown=buckets,
    )
    return buckets, summary


@router.get("", response_model=OverviewResponse)
def get_overview_endpoint(
    target_currency: CurrencyLiteral = Query(default="INR"),
    fx_as_of_date: date | None = Query(default=None),
    reference_date: date | None = Query(default=None),
    db: Session = Depends(get_db),
) -> OverviewResponse:
    """Return PostgreSQL-backed financial overview KPIs, currency breakdowns, and exposures."""
    try:
        metrics = get_overview_metrics(
            db,
            target_currency=target_currency,
            fx_as_of_date=fx_as_of_date,
            reference_date=reference_date,
        )
    except MissingFXRateError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc

    out_buckets, converted_out = _to_converted_summary(metrics.converted_outstanding)
    overdue_buckets, converted_overdue = _to_converted_summary(metrics.converted_overdue)

    fx_items: list[FXExposureItemResponse] = []
    for exp in metrics.fx_exposures:
        inr_eq = (Decimal(exp.exposure_amount) * Decimal(exp.illustrative_rate)).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        prev = Decimal(exp.previous_exposure_amount)
        if prev > Decimal("0.00"):
            pct = (((Decimal(exp.exposure_amount) - prev) / prev) * Decimal("100")).quantize(
                Decimal("0.1"), rounding=ROUND_HALF_UP
            )
        else:
            pct = Decimal("0.0")

        fx_items.append(
            FXExposureItemResponse(
                currency=exp.currency,  # type: ignore[arg-type]
                symbol=exp.symbol,
                exposure_amount=exp.exposure_amount,
                previous_exposure_amount=exp.previous_exposure_amount,
                change_percent=f"{pct}",
                illustrative_rate=exp.illustrative_rate,
                inr_equivalent=inr_eq,
                inr_lakhs=format_lakhs(inr_eq, places=2),
                share_percent=f"{Decimal(exp.share_percent):.1f}",
                as_of_date=exp.as_of_date,
            )
        )

    return OverviewResponse(
        as_of_date=metrics.as_of_date,
        is_simulated_data=True,
        data_notice=(
            "Receivable metrics are derived from PostgreSQL records; "
            "FX conversion rates and exposure snapshots are illustrative."
        ),
        total_invoices=metrics.total_invoices,
        outstanding_invoice_count=metrics.outstanding_invoice_count,
        paid_invoice_count=metrics.paid_invoice_count,
        overdue_invoice_count=metrics.overdue_invoice_count,
        due_soon_invoice_count=metrics.due_soon_invoice_count,
        upcoming_invoice_count=metrics.upcoming_invoice_count,
        status_distribution=metrics.status_distribution,
        outstanding_by_currency=out_buckets,
        converted_outstanding=converted_out,
        overdue_by_currency=overdue_buckets,
        converted_overdue=converted_overdue,
        fx_exposures=fx_items,
        fx_portfolio_total_inr=metrics.fx_portfolio_total_inr,
        fx_portfolio_total_lakhs=format_lakhs(metrics.fx_portfolio_total_inr, places=2),
        fx_portfolio_change_percent=f"{metrics.fx_portfolio_change_percent}",
        cash_flow_opening_balance=metrics.cash_flow_opening_balance,
        cash_flow_opening_balance_lakhs=format_lakhs(metrics.cash_flow_opening_balance, places=1),
        top_overdue_invoice=(
            serialize_invoice(metrics.top_overdue_invoice, reference_date=reference_date)
            if metrics.top_overdue_invoice
            else None
        ),
        recent_invoices=[
            serialize_invoice(inv, reference_date=reference_date)
            for inv in metrics.recent_invoices
        ],
    )
