
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.routers import auth, boards, cards, events, projects, snapshots

app = FastAPI(
    title=settings.app_name,
    debug=settings.debug,
    description="Backend API for Kanban Research",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health", tags=["Health"])
def health_check():
    return {"status": "ok"}


for r in (auth, projects, snapshots, cards, boards, events):
    app.include_router(r.router, prefix="/api")
