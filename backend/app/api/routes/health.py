from fastapi import APIRouter, status
from fastapi.responses import JSONResponse

from app.core.config import get_settings
from app.db.session import check_database_health

router = APIRouter(tags=["health"])


@router.get("/health")
def health_check() -> JSONResponse:
    """Report API and PostgreSQL/pgvector connectivity status."""
    settings = get_settings()
    db_status = check_database_health()
    is_healthy = bool(db_status.get("connected"))

    payload = {
        "status": "ok" if is_healthy else "degraded",
        "service": settings.app_name,
        "version": settings.app_version,
        "environment": settings.app_env,
        "database": db_status,
    }
    return JSONResponse(
        status_code=status.HTTP_200_OK if is_healthy else status.HTTP_503_SERVICE_UNAVAILABLE,
        content=payload,
    )
