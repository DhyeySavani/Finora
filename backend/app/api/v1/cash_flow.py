from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.dashboard import CashFlowMonthResponse, CashFlowResponse
from app.services.finance import format_lakhs, get_cash_flow_summary

router = APIRouter(prefix="/api/v1/cash-flow", tags=["cash-flow"])


@router.get("", response_model=CashFlowResponse)
def get_cash_flow_endpoint(
    months: int | None = Query(default=None, ge=1, le=24),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    db: Session = Depends(get_db),
) -> CashFlowResponse:
    """Return deterministic monthly cash-flow projections from PostgreSQL."""
    try:
        summary = get_cash_flow_summary(
            db,
            months=months,
            start_date=start_date,
            end_date=end_date,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc

    month_items = [
        CashFlowMonthResponse(
            month_code=m.month_code,
            period_start=m.period_start,
            label=m.label,
            short_label=m.short_label,
            currency=m.currency,  # type: ignore[arg-type]
            opening_balance=m.opening_balance,
            inflows=m.inflows,
            outflows=m.outflows,
            net_change=m.net_change,
            closing_balance=m.closing_balance,
            opening_balance_lakhs=format_lakhs(m.opening_balance, places=1),
            inflows_lakhs=format_lakhs(m.inflows, places=1),
            outflows_lakhs=format_lakhs(m.outflows, places=1),
            net_change_lakhs=format_lakhs(m.net_change, places=1),
            closing_balance_lakhs=format_lakhs(m.closing_balance, places=1),
            is_deficit=m.is_deficit,
            notes=m.notes,
        )
        for m in summary.months
    ]

    return CashFlowResponse(
        currency=summary.currency,  # type: ignore[arg-type]
        is_simulated_forecast=True,
        forecast_notice=(
            "Simulated baseline cash-flow projection stored in PostgreSQL "
            "(deterministic arithmetic, not an ML forecasting model)."
        ),
        months_requested=months,
        opening_balance=summary.opening_balance,
        total_inflows=summary.total_inflows,
        total_outflows=summary.total_outflows,
        total_net_change=summary.total_net_change,
        closing_balance=summary.closing_balance,
        opening_balance_lakhs=format_lakhs(summary.opening_balance, places=1),
        total_inflows_lakhs=format_lakhs(summary.total_inflows, places=1),
        total_outflows_lakhs=format_lakhs(summary.total_outflows, places=1),
        total_net_change_lakhs=format_lakhs(summary.total_net_change, places=1),
        closing_balance_lakhs=format_lakhs(summary.closing_balance, places=1),
        deficit_months=summary.deficit_months,
        months=month_items,
    )
