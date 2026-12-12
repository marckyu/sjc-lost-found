import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .api.router import api_router
from .core.config import settings
from .core.realtime import hub
from .Exceptions.handlers import register_exception_handlers

logging.basicConfig(level=logging.INFO, format="[%(asctime)s] %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("sjc")

VERSION = "2.0.0"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    hub.loop = asyncio.get_running_loop()
    Path(settings.upload_dir).mkdir(parents=True, exist_ok=True)
    if settings.jwt_secret.startswith("dev-only") or len(settings.jwt_secret) < 32:
        log.warning("JWT_SECRET is weak or still the default. Set a long random value in .env before deploying.")
    if not settings.smtp_host:
        log.warning("SMTP is not configured: OTP and match emails will only be printed in this console.")
    yield


app = FastAPI(title="SJC Campus Lost & Found API", version=VERSION, lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_list,
    allow_credentials=False,  # we use Authorization headers, not cookies
    allow_methods=["*"],
    allow_headers=["*"],
)

register_exception_handlers(app)
app.include_router(api_router)


@app.get("/health", tags=["system"])
def health():
    return {"status": "ok", "service": "sjc-lost-found-api", "version": VERSION}


@app.get("/", tags=["system"])
def index():
    return {"service": "SJC Campus Lost & Found API", "version": VERSION, "docs": "/docs"}
