from contextlib import asynccontextmanager

from apscheduler.schedulers.background import BackgroundScheduler
from fastapi import FastAPI, Response
from starlette.responses import JSONResponse
import logging

from app.api.auth import router as auth_router
from app.api.household import router as household_router
from app.api.product import router as product_router
from app.api.inventory import router as inventory_router
from app.tasks.cleanup import cleanup_tokens_job
from app.api.tracked_product import router as tracked_product_router
from app.api.ocr import router as ocr_router


from app.storage.factory import storage_backend, storage_runtime


scheduler = BackgroundScheduler()


@asynccontextmanager
async def lifespan(app: FastAPI):
    runtime = storage_runtime()
    if hasattr(runtime, 'startup'):
        runtime.startup()
    scheduler.add_job(
        cleanup_tokens_job,
        "interval",
        days=1,
        id="refresh_token_cleanup",
        replace_existing=True,
    )

    scheduler.start()

    try:
        yield
    finally:
        scheduler.shutdown()
        if hasattr(runtime, 'shutdown'):
            runtime.shutdown()

# HTTP failures are printed by the middleware below.
logging.disable(logging.CRITICAL)

app = FastAPI(
    title="Smart Pantry API",
    version="0.1.0",
    lifespan=lifespan,
)


@app.middleware("http")
async def print_http_errors(request, call_next):
    try:
        response = await call_next(request)
    except Exception:
        response = JSONResponse(status_code=500, content={"detail": "Internal Server Error"})
    if response.status_code >= 400:
        print(f"HTTP {response.status_code} {request.method} {request.url.path}", flush=True)
    return response


app.include_router(auth_router)
app.include_router(household_router)
app.include_router(product_router)
app.include_router(inventory_router)
app.include_router(tracked_product_router)
app.include_router(ocr_router)


@app.get("/")
def root(response: Response):
    response.headers["X-Pantry-Storage"] = storage_backend()
    return {
        "message": "Smart Pantry API",
        "status": "OK",
    }
