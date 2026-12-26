import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from starlette.middleware.base import RequestResponseEndpoint

from app.api import auth, detections, health, images, inventory, recipes
from app.core.config import get_settings
from app.core.rate_limit import InMemoryRateLimiter
from app.services.detection import preload_detection_backend
from app.services.images import cleanup_expired_images_with_own_session


logger = logging.getLogger(__name__)


async def image_retention_worker(interval_seconds: int, batch_limit: int, stop_event: asyncio.Event) -> None:
    while True:
        deleted_count = await asyncio.to_thread(
            cleanup_expired_images_with_own_session,
            limit=batch_limit,
        )
        if deleted_count:
            logger.info("Image retention cleanup removed %s expired image(s).", deleted_count)

        try:
            await asyncio.wait_for(stop_event.wait(), timeout=interval_seconds)
            break
        except TimeoutError:
            continue


### This function defines the lifespan of the FastAPI application, including startup and shutdown events.
@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()

    for warning in settings.deployment_warnings():
        logger.warning("Deployment configuration warning: %s", warning)

    logger.info("Startup: assuming database schema is already provisioned via Alembic.")
    logger.info("Startup: running expired image cleanup.")
    cleanup_expired_images_with_own_session(limit=settings.image_cleanup_batch_limit)
    logger.info("Startup: expired image cleanup complete.")
    try:
        logger.info("Startup: preloading detection backend.")
        await asyncio.to_thread(preload_detection_backend)
        logger.info("Startup: detection backend preload complete.")
    except Exception:
        logger.exception("Detection backend warmup failed; first detection request may be slower.")

    stop_event = asyncio.Event()
    worker_task: asyncio.Task[None] | None = None
    if settings.image_cleanup_interval_minutes > 0:
        worker_task = asyncio.create_task(
            image_retention_worker(
                interval_seconds=max(settings.image_cleanup_interval_minutes, 1) * 60,
                batch_limit=max(settings.image_cleanup_batch_limit, 1),
                stop_event=stop_event,
            )
        )

    try:
        yield
    finally:
        if worker_task is not None:
            stop_event.set()
            await worker_task

### This function creates the FastAPI application, sets up rate-limiting middleware, and includes API routers.
def create_app() -> FastAPI:
    settings = get_settings()

    app = FastAPI(
        title="SmartPantry API",
        description="AI-powered kitchen inventory and recipe recommendations",
        version="0.1.0",
        lifespan=lifespan,
    )
    app.state.rate_limiter = InMemoryRateLimiter(settings)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def rate_limit_middleware(request: Request, call_next: RequestResponseEndpoint) -> Response:
        limiter = app.state.rate_limiter
        limit_result = limiter.check(request)
        if limit_result is not None:
            rule, retry_after = limit_result
            return JSONResponse(
                status_code=429,
                content={
                    "detail": f"Rate limit exceeded for {rule.name}. Please try again later."
                },
                headers={"Retry-After": str(retry_after)},
            )
        return await call_next(request)

    app.include_router(health.router, prefix="/health", tags=["health"])
    app.include_router(auth.router, prefix="/auth", tags=["auth"])
    app.include_router(inventory.router, prefix="/inventory", tags=["inventory"])
    app.include_router(images.router, prefix="/images", tags=["images"])
    app.include_router(detections.router, prefix="/detections", tags=["detections"])
    app.include_router(recipes.router, prefix="/recipes", tags=["recipes"])

    @app.get("/")
    async def root():
        return {"service": "SmartPantry API", "docs": "/docs"}

    return app


app = create_app()
