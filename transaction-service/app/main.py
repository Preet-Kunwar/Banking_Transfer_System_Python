import logging
import threading
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from http import HTTPStatus

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from .database import Base, engine, ensure_database_exists
from .exceptions import ApiException
from .kafka_worker import start_consumer
from .routers import admin, transactions

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger("transaction-service")


@asynccontextmanager
async def lifespan(app: FastAPI):
    ensure_database_exists()
    Base.metadata.create_all(bind=engine)
    stop_event = threading.Event()
    start_consumer(stop_event)
    logger.info("Transaction Service started on port 8082")
    yield
    stop_event.set()


app = FastAPI(title="Transaction Service", version="2.0.0", lifespan=lifespan)


def _error_json(status_code: int, message: str, path: str) -> JSONResponse:
    phrase = HTTPStatus(status_code).phrase if status_code in HTTPStatus._value2member_map_ else "Error"
    return JSONResponse(
        status_code=status_code,
        content={
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "status": status_code,
            "error": phrase,
            "message": message,
            "path": path,
        },
    )


@app.exception_handler(ApiException)
async def api_exception_handler(request: Request, exc: ApiException):
    return _error_json(exc.status_code, exc.message, request.url.path)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    errors = exc.errors()
    msg = errors[0].get("msg", "Validation failed") if errors else "Validation failed"
    return _error_json(400, msg, request.url.path)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    logger.exception("Unexpected error on %s", request.url.path)
    return _error_json(500, "An unexpected error occurred. Please try again later.", request.url.path)


@app.get("/health")
@app.get("/actuator/health")
def health():
    return {"status": "UP", "service": "transaction-service"}


app.include_router(transactions.router)
app.include_router(admin.router)
