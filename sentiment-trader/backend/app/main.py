import asyncio
import logging
import sys
from contextlib import asynccontextmanager

from pathlib import Path

# On Windows, uvicorn's --reload flag forces SelectorEventLoop, which can't
# spawn subprocesses. The Agent SDK needs subprocess support (ProactorEventLoop).
if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.config import get_settings
from app.database import init_db
from app.api import ideas, analyses, recommendations, market, system, agent
from app.tasks.scheduler import start_scheduler, stop_scheduler

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


_bot_task = None

@asynccontextmanager
async def lifespan(app: FastAPI):
    global _bot_task
    logger.info("Starting Cortex AI...")
    await init_db()
    start_scheduler()

    # Start Telegram bot in background
    from app.notifications.telegram_bot import run_telegram_bot
    _bot_task = asyncio.create_task(run_telegram_bot())

    yield

    # Shutdown
    if _bot_task:
        _bot_task.cancel()
    stop_scheduler()
    logger.info("Cortex AI stopped.")


app = FastAPI(
    title="Cortex AI",
    description="AI-powered trading intelligence with episodic memory",
    version="0.1.0",
    lifespan=lifespan,
)

settings = get_settings()
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins.split(","),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Serve chart screenshots as static files
screenshots_dir = Path("screenshots")
screenshots_dir.mkdir(exist_ok=True)
app.mount("/screenshots", StaticFiles(directory=str(screenshots_dir)), name="screenshots")

app.include_router(ideas.router, prefix="/api/v1")
app.include_router(analyses.router, prefix="/api/v1")
app.include_router(recommendations.router, prefix="/api/v1")
app.include_router(market.router, prefix="/api/v1")
app.include_router(system.router, prefix="/api/v1")
app.include_router(agent.router, prefix="/api/v1")
