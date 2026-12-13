"""Application factory and the ``sitwell-server`` command line."""

from __future__ import annotations

import argparse
import logging
from collections.abc import Callable
from datetime import datetime

from fastapi import FastAPI

from sitwell_protocol import API_PREFIX, ErrorOut

from . import __version__
from .config import Settings, get_settings
from .db import make_engine, make_sessionmaker
from .errors import install_error_handlers
from .middleware import BodySizeLimitMiddleware
from .ratelimit import RateLimiter
from .routers import auth, breaks, devices, health, notifications, posture, reminders, reviews, state
from .timeutil import utcnow

_ERROR_RESPONSES: dict[int | str, dict[str, object]] = {
    code: {"model": ErrorOut} for code in (400, 401, 403, 404, 409, 413, 422, 429)
}


def create_app(settings: Settings | None = None, clock: Callable[[], datetime] = utcnow) -> FastAPI:
    settings = settings or get_settings()
    settings.check_production_safety()
    engine = make_engine(settings.database_url)

    app = FastAPI(
        title="SitWell Cloud API",
        version=__version__,
        description="坐伴 SitWell 云同步服务。语义说明见仓库 docs/api.md。",
        responses=_ERROR_RESPONSES,
    )
    app.state.settings = settings
    app.state.engine = engine
    app.state.sessionmaker = make_sessionmaker(engine)
    app.state.clock = clock
    app.state.rate_limiter = RateLimiter(settings.rate_limit_window_seconds)

    install_error_handlers(app)
    app.add_middleware(BodySizeLimitMiddleware, max_bytes=settings.max_body_bytes)
    for module in (health, auth, devices, reminders, notifications, posture, reviews, breaks, state):
        app.include_router(module.router, prefix=API_PREFIX)
    return app


def _serve(args: argparse.Namespace) -> None:
    import uvicorn

    uvicorn.run(
        "sitwell_server.main:create_app",
        factory=True,
        host=args.host,
        port=args.port,
        proxy_headers=args.proxy_headers,
        forwarded_allow_ips=args.forwarded_allow_ips,
        log_level="info",
    )


def _migrate(args: argparse.Namespace) -> None:
    from .migrations import upgrade

    settings = get_settings()
    upgrade(settings.database_url, args.revision)
    logging.getLogger("sitwell_server").info("database migrated to %s", args.revision)


def run(argv: list[str] | None = None) -> None:
    """Console entry point ``sitwell-server``."""
    parser = argparse.ArgumentParser(prog="sitwell-server", description="SitWell cloud sync server")
    sub = parser.add_subparsers(dest="command", required=True)

    serve = sub.add_parser("serve", help="run the HTTP server (uvicorn)")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8000)
    serve.add_argument("--proxy-headers", action="store_true", help="trust X-Forwarded-* (behind a reverse proxy)")
    serve.add_argument("--forwarded-allow-ips", default="127.0.0.1")
    serve.set_defaults(func=_serve)

    migrate = sub.add_parser("migrate", help="apply database migrations (alembic upgrade)")
    migrate.add_argument("revision", nargs="?", default="head")
    migrate.set_defaults(func=_migrate)

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    args = parser.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    run()
