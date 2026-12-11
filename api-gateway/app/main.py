import logging
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Optional

import httpx
import jwt
import redis.asyncio as aioredis
from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .config import settings

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger("api-gateway")

PUBLIC_PATHS = {
    "/api/v1/auth/register",
    "/api/v1/auth/login",
    "/api/v1/auth/verify-otp",
    "/api/v1/auth/resend-otp",
    "/actuator/health",
    "/actuator/info",
    "/health",
}

STRIPPED_HEADERS = {
    "host",
    "content-length",
    "x-internal-secret",
    "x-service-name",
    "x-user-id",
    "x-username",
    "x-user-role",
    "x-account-number",
    "x-token-jti",
    "x-token-exp",
}

JWT_BLACKLIST_PREFIX = "jwt:blacklist:"


def error_response(status_code: int, error: str, message: str, path: str) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "status": status_code,
            "error": error,
            "message": message,
            "path": path,
        },
    )


def resolve_upstream(path: str) -> Optional[str]:
    if (
        path.startswith("/api/v1/auth")
        or path.startswith("/api/v1/accounts")
        or path.startswith("/api/v1/admin/users")
        or path.startswith("/api/v1/admin/accounts")
        or path == "/api/v1/admin/stats/accounts"
    ):
        return settings.account_service_url
    if (
        path.startswith("/api/v1/transactions")
        or path.startswith("/api/v1/admin/transactions")
        or path == "/api/v1/admin/stats/transactions"
    ):
        return settings.transaction_service_url
    return None


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.redis = aioredis.Redis(
        host=settings.spring_data_redis_host,
        port=settings.spring_data_redis_port,
        decode_responses=True,
    )
    app.state.http = httpx.AsyncClient(timeout=30.0)
    logger.info("API Gateway started on port 8080")
    yield
    await app.state.http.aclose()
    await app.state.redis.aclose()


app = FastAPI(title="Banking API Gateway", version="2.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)


@app.get("/health")
@app.get("/actuator/health")
async def health():
    return {"status": "UP", "service": "api-gateway"}


@app.api_route(
    "/api/v1/{full_path:path}",
    methods=["GET", "POST", "PUT", "DELETE", "PATCH", "OPTIONS"],
)
async def gateway_proxy(request: Request, full_path: str):
    path = request.url.path

    # Basic Redis IP rate limiter
    client_ip = request.client.host if request.client else "unknown"
    try:
        epoch_sec = int(datetime.now(timezone.utc).timestamp())
        rate_key = f"gateway:ratelimit:{client_ip}:{epoch_sec}"
        count = await app.state.redis.incr(rate_key)
        if count == 1:
            await app.state.redis.expire(rate_key, 2)
        if count > settings.rate_limit_per_second:
            return error_response(429, "Too Many Requests", "Rate limit exceeded. Please slow down.", path)
    except Exception as exc:
        logger.warning("Rate limiter Redis check skipped: %s", exc)

    upstream_base = resolve_upstream(path)
    if not upstream_base:
        return error_response(404, "Not Found", "Route not found.", path)

    forwarded_headers = {
        k: v for k, v in request.headers.items() if k.lower() not in STRIPPED_HEADERS
    }

    if path not in PUBLIC_PATHS:
        auth_header = request.headers.get("authorization", "")
        if not auth_header.startswith("Bearer "):
            logger.warning("Unauthorized request to %s %s: missing Bearer token", request.method, path)
            return error_response(401, "Unauthorized", "Authentication is required. Please log in.", path)

        token = auth_header[7:].strip()
        try:
            claims = jwt.decode(token, settings.jwt_secret, algorithms=["HS256"])
        except jwt.ExpiredSignatureError:
            logger.warning("Expired JWT on %s %s", request.method, path)
            return error_response(401, "Unauthorized", "Your session has expired. Please log in again.", path)
        except jwt.InvalidTokenError as exc:
            logger.warning("Invalid JWT on %s %s: %s", request.method, path, exc)
            return error_response(401, "Unauthorized", "Invalid authentication token. Please log in again.", path)

        jti = claims.get("jti", "")
        username = claims.get("sub", "")
        user_id = claims.get("userId", "")
        role = claims.get("role", "")
        account_number = claims.get("accountNumber", "")
        exp_epoch = claims.get("exp", 0)

        if path.startswith("/api/v1/admin") and str(role).upper() != "ADMIN":
            logger.warning("RBAC denied: user '%s' with role '%s' attempted %s %s", username, role, request.method, path)
            return error_response(403, "Forbidden", "You are not authorized to access this resource.", path)

        if jti:
            is_blacklisted = await app.state.redis.exists(f"{JWT_BLACKLIST_PREFIX}{jti}")
            if is_blacklisted:
                logger.warning("Blacklisted JWT rejected for user '%s' on %s %s", username, request.method, path)
                return error_response(401, "Unauthorized", "Your session has expired. Please log in again.", path)

        forwarded_headers["X-Internal-Secret"] = settings.internal_gateway_secret
        forwarded_headers["X-User-Id"] = str(user_id or "")
        forwarded_headers["X-Username"] = str(username or "")
        forwarded_headers["X-User-Role"] = str(role or "")
        forwarded_headers["X-Account-Number"] = str(account_number or "")
        forwarded_headers["X-Token-Jti"] = str(jti or "")
        forwarded_headers["X-Token-Exp"] = str(exp_epoch or 0)
        logger.info("Gateway authenticated %s %s | user=%s | role=%s", request.method, path, username, role)

    target_url = f"{upstream_base}{path}"
    if request.url.query:
        target_url = f"{target_url}?{request.url.query}"

    body = await request.body()
    try:
        upstream_resp = await app.state.http.request(
            method=request.method,
            url=target_url,
            headers=forwarded_headers,
            content=body,
        )
    except httpx.RequestError as exc:
        logger.error("Upstream service unreachable (%s): %s", target_url, exc)
        return error_response(503, "Service Unavailable", "Downstream banking service is unavailable.", path)

    resp_headers = {
        k: v
        for k, v in upstream_resp.headers.items()
        if k.lower() not in {"content-encoding", "transfer-encoding", "connection"}
    }
    return Response(
        content=upstream_resp.content,
        status_code=upstream_resp.status_code,
        headers=resp_headers,
        media_type=upstream_resp.headers.get("content-type"),
    )
