"""
MARKETMIND AI - Autonomous Market Intelligence & Decision Engine
FastAPI Application Entrypoint
"""

import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse, FileResponse
from starlette.staticfiles import StaticFiles
from marketmind.core.config import settings
from marketmind.core.database import init_db
from marketmind.core.logging import setup_logging, logger, correlation_id_ctx
from marketmind.core.exceptions import (
    MarketMindException,
    RiskViolationException,
    KillSwitchActiveException,
    ApprovalExpiredException,
    PriceDriftException,
)
from marketmind.api.v1.router import api_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    setup_logging(debug=settings.DEBUG)
    logger.info(f"Starting {settings.PROJECT_NAME} v{settings.VERSION} [{settings.ENVIRONMENT.value}]...")
    await init_db()
    logger.info("MARKETMIND AI startup sequence completed successfully.")
    yield
    # Shutdown
    logger.info("MARKETMIND AI shutting down gracefully...")


app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.VERSION,
    description=(
        "Autonomous Market Intelligence and Decision Engine combining Agentic RAG, "
        "deterministic quantitative analysis, news intelligence, and human-in-the-loop trading controls."
    ),
    openapi_url=f"{settings.API_V1_STR}/openapi.json",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def correlation_id_middleware(request: Request, call_next):
    corr_id = request.headers.get("X-Correlation-ID", str(uuid.uuid4()))
    token = correlation_id_ctx.set(corr_id)
    try:
        response = await call_next(request)
        response.headers["X-Correlation-ID"] = corr_id
        return response
    finally:
        correlation_id_ctx.reset(token)


# Exception Handlers
@app.exception_handler(RiskViolationException)
async def risk_violation_handler(request: Request, exc: RiskViolationException):
    logger.warning(f"Risk violation blocked: {exc.message}")
    return JSONResponse(
        status_code=status.HTTP_400_BAD_REQUEST,
        content={"error": exc.code, "message": exc.message, "details": exc.details},
    )


@app.exception_handler(KillSwitchActiveException)
async def kill_switch_handler(request: Request, exc: KillSwitchActiveException):
    logger.critical(f"Attempted operation while kill switch is active: {exc.message}")
    return JSONResponse(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        content={"error": exc.code, "message": exc.message},
    )


@app.exception_handler(ApprovalExpiredException)
async def approval_expired_handler(request: Request, exc: ApprovalExpiredException):
    return JSONResponse(
        status_code=status.HTTP_400_BAD_REQUEST,
        content={"error": exc.code, "message": exc.message, "details": exc.details},
    )


@app.exception_handler(PriceDriftException)
async def price_drift_handler(request: Request, exc: PriceDriftException):
    return JSONResponse(
        status_code=status.HTTP_400_BAD_REQUEST,
        content={"error": exc.code, "message": exc.message, "details": exc.details},
    )


@app.exception_handler(MarketMindException)
async def general_marketmind_handler(request: Request, exc: MarketMindException):
    return JSONResponse(
        status_code=status.HTTP_400_BAD_REQUEST,
        content={"error": exc.code, "message": exc.message, "details": exc.details},
    )


STATIC_DIR = Path(__file__).resolve().parent / "static"
if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


# Interactive Landing Page (/) & Dashboard UI (/dashboard)
@app.get("/", include_in_schema=False)
async def root():
    index_path = STATIC_DIR / "index.html"
    if index_path.exists():
        return FileResponse(index_path)
    return RedirectResponse(url="/docs")


@app.get("/dashboard", include_in_schema=False)
@app.get("/dashboard.html", include_in_schema=False)
async def dashboard_ui():
    dashboard_path = STATIC_DIR / "dashboard.html"
    if dashboard_path.exists():
        return FileResponse(dashboard_path)
    index_path = STATIC_DIR / "index.html"
    if index_path.exists():
        return FileResponse(index_path)
    return RedirectResponse(url="/docs")


# Register API v1 Router
app.include_router(api_router, prefix=settings.API_V1_STR)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("marketmind.main:app", host="0.0.0.0", port=8000, reload=True)
