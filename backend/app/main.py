from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes.health import router as health_router
from app.api.v1.agent import router as v1_agent_router
from app.api.v1.cash_flow import router as v1_cash_flow_router
from app.api.v1.documents import router as v1_documents_router
from app.api.v1.invoices import router as v1_invoices_router
from app.api.v1.overview import router as v1_overview_router
from app.core.config import get_settings
from app.db.session import engine


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Manage application startup and clean database engine disposal."""
    yield
    engine.dispose()


def create_app() -> FastAPI:
    """Construct and configure the FastAPI application instance."""
    settings = get_settings()

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(health_router)
    app.include_router(v1_invoices_router)
    app.include_router(v1_overview_router)
    app.include_router(v1_cash_flow_router)
    app.include_router(v1_agent_router)
    app.include_router(v1_documents_router)
    return app


app = create_app()
