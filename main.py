import logging

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
import os

from app.database.session import engine
from app.database.base import Base

from app.api.v1.router import api_router
from app.api_docs import register_docs
from app.core.logging import logger


# ----------------------------------
# Create tables & directories
# ----------------------------------

def ensure_schema_columns(target_engine) -> None:
    """Idempotently add new columns on existing PostgreSQL databases."""
    if target_engine.dialect.name != "postgresql":
        return
    ddl_statements = [
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS avatar_url VARCHAR",
        "ALTER TABLE family_members ADD COLUMN IF NOT EXISTS display_name VARCHAR",
        "ALTER TABLE family_members ADD COLUMN IF NOT EXISTS birthdate DATE",
        "ALTER TABLE family_members ADD COLUMN IF NOT EXISTS passport VARCHAR",
        "ALTER TABLE otp_codes ADD COLUMN IF NOT EXISTS purpose VARCHAR",
        "ALTER TABLE otp_codes ADD COLUMN IF NOT EXISTS attempts INTEGER NOT NULL DEFAULT 0",
        # Existing accounts count as verified; new ones start unverified.
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS email_verified BOOLEAN NOT NULL DEFAULT TRUE",
        "ALTER TABLE users ALTER COLUMN email_verified SET DEFAULT FALSE",
        # create_all makes chore_assignees; this carries over existing assignees.
        "INSERT INTO chore_assignees (chore_id, user_id) "
        "SELECT id, assignee_id FROM chores WHERE assignee_id IS NOT NULL ON CONFLICT DO NOTHING",
        "ALTER TABLE expenses ADD COLUMN IF NOT EXISTS paid_by INTEGER REFERENCES users(id) ON DELETE SET NULL",
        "ALTER TABLE expenses ADD COLUMN IF NOT EXISTS expense_time VARCHAR",
        "ALTER TABLE events ADD COLUMN IF NOT EXISTS end_time VARCHAR",
        "ALTER TABLE family_invites ADD COLUMN IF NOT EXISTS display_name VARCHAR",
        "ALTER TABLE family_invites ADD COLUMN IF NOT EXISTS birthdate DATE",
        "ALTER TABLE chat_channels ADD COLUMN IF NOT EXISTS image_url VARCHAR",
        "ALTER TABLE chat_channels ADD COLUMN IF NOT EXISTS is_default BOOLEAN NOT NULL DEFAULT FALSE",
        "ALTER TABLE expenses ADD COLUMN IF NOT EXISTS receipt_url VARCHAR",
        "ALTER TABLE chores ADD COLUMN IF NOT EXISTS completed_by INTEGER REFERENCES users(id) ON DELETE SET NULL",
        "ALTER TABLE chores ADD COLUMN IF NOT EXISTS awaiting_approval BOOLEAN NOT NULL DEFAULT FALSE",
        "UPDATE chat_channels SET is_default = TRUE WHERE id IN "
        "(SELECT MIN(id) FROM chat_channels WHERE name = 'Family' AND NOT is_direct GROUP BY space_id) "
        "AND space_id NOT IN (SELECT space_id FROM chat_channels WHERE is_default)",
    ]
    with target_engine.begin() as conn:
        for stmt in ddl_statements:
            conn.execute(text(stmt))


Base.metadata.create_all(bind=engine)
ensure_schema_columns(engine)
os.makedirs(os.path.join("static", "photos"), exist_ok=True)
os.makedirs(os.path.join("static", "avatars"), exist_ok=True)
os.makedirs(os.path.join("static", "uploads"), exist_ok=True)


# ----------------------------------
# FastAPI App
# ----------------------------------

app = FastAPI(title="Afamilia API", docs_url=None, redoc_url=None)
register_docs(app)

# Serve static files (Firebase uploads placeholder)
app.mount("/static", StaticFiles(directory="static"), name="static")


# Register routers

app.include_router(api_router)


# ----------------------------------
# Startup event
# ----------------------------------

@app.on_event("startup")
def startup():

    logger.info("🔄 Checking database connection...")

    try:
        with engine.connect() as connection:

            result = connection.execute(text("SELECT 1"))

            row = result.scalar()

            logger.info("✅ Database connection successful")
            logger.info(f"📦 Database test query result: {row}")

    except SQLAlchemyError as e:

        logger.error("❌ Database connection failed")
        logger.error(str(e))
