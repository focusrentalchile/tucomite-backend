"""ASGI entry point for the Tu Comité API."""

import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

from app.api.v1.router import api_router
from app.core.config import settings
from app.core.database import init_database
from app.core.logging import configure_logging
from app.services.blog_cover_storage import blog_cover_dir


@asynccontextmanager
async def lifespan(application: FastAPI):
    """Run the recurring-topic scheduler while the API is serving."""
    from app.services.recurring_topic_service import run_recurring_generation, start_recurring_scheduler

    stop = threading.Event()
    run_recurring_generation()
    start_recurring_scheduler(stop)
    try:
        yield
    finally:
        stop.set()


def create_app() -> FastAPI:
    """Build and configure the FastAPI application."""
    configure_logging()
    init_database()

    application = FastAPI(title=settings.app_name, lifespan=lifespan)
    application.add_middleware(
        SessionMiddleware,
        secret_key=settings.session_secret,
        session_cookie="tu_comite_session",
        same_site=settings.session_same_site,
        https_only=settings.session_https_only,
        max_age=60 * 60 * 12,
    )
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    application.include_router(api_router, prefix=settings.api_v1_prefix)
    # Fast static covers (admin upload stays dynamic; files land here on save).
    application.mount(
        "/media/blog-covers",
        StaticFiles(directory=str(blog_cover_dir())),
        name="blog-covers",
    )
    return application


app = create_app()
