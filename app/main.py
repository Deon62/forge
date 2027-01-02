from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from pathlib import Path

from fastapi.staticfiles import StaticFiles

from .config import get_settings

from .routers import account, core, events, mpesa

app = FastAPI(title="Forge API", version="1.0.0", docs_url="/docs")
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().origins,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)
app.include_router(core.router)
app.include_router(events.router)
app.include_router(mpesa.router)
app.include_router(account.router)
app.mount("/static", StaticFiles(directory=Path(__file__).parent / "static"), name="static")
