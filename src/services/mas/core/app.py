"""FastAPI application factory for the MAS service.

``create_app_environment()`` returns a fully wired ``FastAPI`` instance:
middleware, routers, OpenTelemetry, Prometheus instrumentation, and the
lifespan that boots/teardown background tasks.
"""

import asyncio
from contextlib import asynccontextmanager

import admin.routes
import licensing.routes
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from licensing.lifecycle import initialize_license_state, refresh_license_state
from prometheus_fastapi_instrumentator import Instrumentator

import agents.routes
import analytics.routes
import chat.routes
import conversations.routes
import core.rabbitmq_tool
import system.routes
import tasks.routes
import users.routes
from agents.controller import check_agent_heartbeat
from auth.routes import router as auth_router
from core.ai_mode import start_probe_background_thread
from core.config import settings
from core.correlation_middleware import CorrelationIDMiddleware
from core.embedding_setup import start_embedding_preload_background_thread
from core.llm_setup import start_llm_preload_background_thread
from core.logger import get_logger, log_error, log_startup, log_success
from core.rabbitmq_tool import rabbitmq_instance
from core.tracing import init_tracing
from core.version import HORUS_VERSION
from db.database import engine
from db.init_setup import init_db
from tasks.controller import check_task_timeout, fail_interrupted_routing, run_task_heartbeats
from tasks.task_jobs import task_jobs

instrumentator = None

logger = get_logger("app")


def create_app_environment():
    """Build the configured ``FastAPI`` instance.

    Registers CORS, logging middleware, all routers (/agents, /chat,
    /conversations, /tasks, /auth, /users, /rabbitmq, and license management),
    tracing, and Prometheus instrumentation.
    """
    log_startup("APP", "Creating FastAPI application environment...")

    app = FastAPI(
        lifespan=lifespan,
        title="MAS - Multi-Agent System",
        description="""
        Multi-Agent System (MAS) API
        
        This API provides endpoints for:
        - **Authentication**: User login and registration
        - **Agents**: Management and orchestration of AI agents
        - **Tasks**: Task distribution and execution
        - **Chat**: Real-time communication
        - **Conversations**: History and management
        - **Users**: User administration
        - **License**: Installation license status and management
        """,
        version=HORUS_VERSION,
        openapi_tags=[
            {
                "name": "Health",
                "description": "Health check and system status endpoints",
            },
            {
                "name": "Authentication",
                "description": "Login, registration, and token management",
            },
            {
                "name": "Agents",
                "description": "Agent registration, heartbeat, and management",
            },
            {
                "name": "Tasks",
                "description": "Task creation, assignment, and status tracking",
            },
            {"name": "Chat", "description": "WebSocket chat endpoints"},
            {
                "name": "Conversations",
                "description": "Conversation history and management",
            },
            {"name": "Users", "description": "User management (Admin only)"},
            {
                "name": "License",
                "description": (
                    "Installation license status, verified claims, upload, and "
                    "clock-recovery workflow."
                ),
            },
            {"name": "RabbitMQ", "description": "Message queue management"},
            {"name": "System", "description": "Which AI answers: a language model or the mock"},
        ],
    )

    app.add_middleware(CorrelationIDMiddleware)
    app.state.settings = settings
    log_success("app", "Correlation middleware added")

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["Content-Disposition"],
    )
    log_success("app", "CORS middleware configured")

    routers = [
        (admin.routes.router, "Admin"),
        (agents.routes.router, "Agents"),
        (analytics.routes.router, "Analytics"),
        (chat.routes.router, "Chat"),
        (conversations.routes.router, "Conversations"),
        (tasks.routes.router, "Tasks"),
        (auth_router, "Authentication"),
        (users.routes.router, "Users"),
        (licensing.routes.router, "License"),
        (core.rabbitmq_tool.router, "RabbitMQ"),
        (system.routes.router, "System"),
    ]

    for router, name in routers:
        app.include_router(router)
        logger.info(f"{name} router included")

    if init_tracing(app):
        log_success("app", "OpenTelemetry tracing initialized")

    global instrumentator
    instrumentator = Instrumentator().instrument(app)
    instrumentator.expose(app)

    log_success("app", "FastAPI application environment created successfully")
    return app


@asynccontextmanager
async def lifespan(app: FastAPI):
    """FastAPI lifespan: init DB and background tasks at startup, cancel them cleanly on shutdown."""
    log_startup("LIFESPAN", "Starting application lifespan management...")

    try:
        # Note: Base.metadata.create_all() should NOT be called here
        # It's called in init_db() after migrations run, to avoid conflicts
        # with Alembic when running migrations
        # db.models.Base.metadata.create_all(bind=engine)
        # log_success("lifespan", "Database models created successfully")

        init_db()
        log_success("lifespan", "Database initialized successfully")

    except Exception as e:
        log_error("lifespan", f"Failed to initialize database: {str(e)}", exc_info=True)
        raise

    app.state.license = initialize_license_state()

    await fail_interrupted_routing()

    task = asyncio.create_task(check_agent_heartbeat())
    log_success("lifespan", "Agent heartbeat monitoring started")

    task_timeout_checker = asyncio.create_task(check_task_timeout())
    log_success("lifespan", "Task timeout monitoring started")

    try:
        rabbitmq_instance.connect()
        log_success("lifespan", "RabbitMQ connection established")
    except Exception as e:
        log_error("lifespan", f"Failed to connect to RabbitMQ: {str(e)}", exc_info=True)
        raise

    start_llm_preload_background_thread()
    log_success("lifespan", "LLM background preload started (if LLM_AUTOINIT=1)")

    start_probe_background_thread()
    log_success("lifespan", "AI mode probe started (asks the model server what it serves)")

    start_embedding_preload_background_thread()
    log_success(
        "lifespan",
        "Sentence-embedding model background preload started (warms skill cache)",
    )

    task_heartbeats = asyncio.create_task(run_task_heartbeats())
    log_success("lifespan", "Task heartbeats started")

    license_checker = asyncio.create_task(refresh_license_state(app))
    log_success("lifespan", "Hourly license verification started")

    yield
    logger.info("Shutting down application...")
    task.cancel()
    license_checker.cancel()
    task_timeout_checker.cancel()
    task_heartbeats.cancel()
    await task_jobs.shutdown()
    try:
        await task
    except asyncio.CancelledError:
        pass
    try:
        await license_checker
    except asyncio.CancelledError:
        pass
    if rabbitmq_instance:
        rabbitmq_instance.close()
    engine.dispose()
    log_success("lifespan", "Application shutdown completed")
