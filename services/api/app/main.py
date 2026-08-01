import asyncio
import logging
from contextlib import asynccontextmanager, suppress
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pathlib import Path
from app.api.v1.router import api_router
from app.core.config import settings
from app.middleware.request_id import RequestIdMiddleware
from app.middleware.security import ProductionSecurityMiddleware
from app.database.session import SessionLocal
from app.services.attempts import process_overdue

async def expiry_worker():
    while True:
        try:
            async with SessionLocal() as db:await process_overdue(db)
        except Exception:
            pass
        await asyncio.sleep(max(5,settings.attempt_expiry_scan_seconds))

@asynccontextmanager
async def lifespan(_app:FastAPI):
    if settings.environment=="production" and settings.secret_key=="development-secret-key-change-me-123456":raise RuntimeError("MCQ_SECRET_KEY must be replaced in production")
    task=asyncio.create_task(expiry_worker()) if settings.run_embedded_worker else None
    yield
    if task:
        task.cancel()
        with suppress(asyncio.CancelledError):await task

app = FastAPI(title=settings.app_name, version="1.0.0", debug=settings.debug, docs_url=f"{settings.api_v1_prefix}/docs",lifespan=lifespan)
logging.basicConfig(level=getattr(logging,settings.log_level.upper(),"INFO"),format="%(message)s")
if settings.sentry_dsn:
    import sentry_sdk
    sentry_sdk.init(dsn=settings.sentry_dsn,environment=settings.environment,send_default_pii=False,traces_sample_rate=0.05)
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_credentials=True, allow_methods=["*"], allow_headers=["*"])
app.add_middleware(ProductionSecurityMiddleware)
app.add_middleware(RequestIdMiddleware)
app.include_router(api_router, prefix=settings.api_v1_prefix)
Path(settings.media_storage_path).mkdir(parents=True, exist_ok=True)
app.mount("/media-files", StaticFiles(directory=settings.media_storage_path), name="media-files")

@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    details = [{key: value for key, value in item.items() if key not in {"input", "ctx"}} for item in exc.errors()]
    return JSONResponse(status_code=422, content={"success": False, "message": "Validation failed", "data": None, "error": {"code": "validation_error", "details": details}, "request_id": getattr(request.state, "request_id", "unknown")})

@app.exception_handler(HTTPException)
async def http_error(request: Request, exc: HTTPException):
    return JSONResponse(status_code=exc.status_code, headers=exc.headers, content={"success": False, "message": str(exc.detail), "data": None, "error": {"code": "request_error"}, "request_id": getattr(request.state, "request_id", "unknown")})

@app.exception_handler(Exception)
async def unhandled_error(request: Request, exc: Exception):
    return JSONResponse(status_code=500, content={"success": False, "message": "An unexpected error occurred", "data": None, "error": {"code": "internal_error"}, "request_id": getattr(request.state, "request_id", "unknown")})
