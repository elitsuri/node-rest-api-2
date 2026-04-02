from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI, Depends, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession

from .database import init_db, get_db
from .routers import auth, items
from .auth import create_access_token, create_refresh_token, get_current_user
from .models import User
from .schemas import Token

@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    # Startup
    print("Starting up...")
    await init_db()
    print("Database initialized.")
    yield
    # Shutdown
    print("Shutting down...")

app = FastAPI(
    title="Node REST API Backend",
    description="A robust RESTful API with FastAPI, JWT authentication, and PostgreSQL.",
    version="1.0.0",
    lifespan=lifespan
)

# CORS configuration
origins = [
    "http://localhost:5173",  # Frontend development server
    "http://localhost",
    "http://127.0.0.1",
    "*" # Allow all for now, tighten in production
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(auth.router, prefix="/api/auth", tags=["Authentication"])
app.include_router(items.router, prefix="/api/items", tags=["Items"])

@app.get("/", include_in_schema=False)
async def root():
    return RedirectResponse(url="/docs")

@app.get("/health", summary="Health Check", response_model=dict)
async def health_check():
    """Checks the health of the API."""
    return {"status": "ok", "message": "API is running smoothly!"}

@app.get("/api/stats", summary="Get API Statistics", response_model=dict)
async def get_api_stats(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user) # Requires authentication
):
    """Retrieves various statistics about the API usage and data.

    Requires authentication.
    """
    # Placeholder for actual stats logic
    # In a real application, this would query the database for counts, recent activities, etc.
    # For example:
    # total_users = await db.scalar(select(func.count(User.id)))
    # total_items = await db.scalar(select(func.count(Item.id)))
    # active_sessions = await db.scalar(select(func.count(Session.id).where(Session.expires_at > datetime.utcnow())))

    return {
        "total_users": 100, # Mock data
        "total_items": 500, # Mock data
        "active_sessions": 25, # Mock data
        "last_updated": "2023-10-27T10:00:00Z"
    }