from fastapi import FastAPI
from contextlib import asynccontextmanager
from fastapi.middleware.cors import CORSMiddleware
from src.logger import logger
from src.endpoints.xianyu import router as xianyu_router, _handle_publish_command
from src.services.telegram_monitor import init_telegram_monitor, shutdown_telegram_monitor, get_telegram_monitor
from src.services.xianyu_publisher import shutdown_xianyu_publisher
from src.config import CONFIG


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Start Telegram (needed for Xianyu commands)
    bot_token = CONFIG.get("Telegram", "bot_token", fallback="")
    if bot_token:
        try:
            await init_telegram_monitor()
            get_telegram_monitor().set_publish_handler(_handle_publish_command)
            logger.info("Telegram + publish handler started")
        except Exception as e:
            logger.warning(f"Telegram init skipped: {e}")

    yield

    await shutdown_telegram_monitor()
    await shutdown_xianyu_publisher()
    logger.info("Shutdown complete")


app = FastAPI(lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])
app.include_router(xianyu_router)
