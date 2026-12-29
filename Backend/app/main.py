"""FastAPI application entrypoint for Pukku AI Browser Agent."""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.database.database import init_db
from app.routes.auth_routes import router as auth_router
from app.routes.browser_routes import router as browser_router
from app.routes.extension_routes import router as extension_router
from app.routes.task_routes import router as task_router
from app.services.task_service import task_service
from app.utils.logger import get_logger

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize Neon PostgreSQL schema on startup if DATABASE_URL is configured."""
    settings = get_settings()
    if not settings.GROQ_API_KEY or not settings.GROQ_API_KEY.strip():
        logger.warning("GROQ_API_KEY is missing. Set it in Backend/.env before running tasks.")
    if settings.DATABASE_URL and "USER:PASSWORD@" not in settings.DATABASE_URL:
        try:
            await init_db()
            cleaned = await task_service.cleanup_stale_tasks()
            if cleaned:
                logger.info("Marked %d interrupted task(s) from prior session as aborted.", cleaned)
        except Exception as exc:
            logger.error("Failed to initialize database on startup: %s", exc)
    else:
        logger.warning(
            "DATABASE_URL is using placeholder values. Update Backend/.env with your Neon URL."
        )
    yield


def create_app() -> FastAPI:
    """Create and configure the FastAPI application instance."""
    settings = get_settings()
    app = FastAPI(
        title=settings.APP_NAME,
        version="1.0.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(auth_router)
    app.include_router(task_router)
    app.include_router(browser_router)
    app.include_router(extension_router)

    @app.get("/health", tags=["Health"])
    async def health_check() -> dict:
        """Simple health check endpoint."""
        return {"status": "ok", "app": settings.APP_NAME}

    return app


app = create_app()
