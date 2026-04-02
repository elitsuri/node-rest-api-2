import os
from typing import AsyncGenerator

from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.sql import text

from .models import Base

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql+asyncpg://user:password@db:5432/mydatabase")

engine = create_async_engine(DATABASE_URL, echo=False, future=True)

AsyncSessionLocal = async_sessionmaker(autocommit=False, autoflush=False, bind=engine, expire_on_commit=False)

async def init_db():
    async with engine.begin() as conn:
        # Check if tables exist before creating
        # This is a simple check, for production Alembic is preferred.
        # For this project, we'll assume a fresh DB or handle creation gracefully.
        try:
            await conn.run_sync(Base.metadata.create_all)
            print("Tables created or already exist.")
        except SQLAlchemyError as e:
            print(f"Error creating tables: {e}")
            # If tables already exist, create_all might raise an error depending on DB state
            # We can ignore specific errors if we know they mean 'already exists'

async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        try:
            yield session
        except SQLAlchemyError as e:
            await session.rollback()
            raise e
        finally:
            await session.close()