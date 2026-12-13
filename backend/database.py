import os
import logging
from sqlalchemy import create_engine, event
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from config import DATABASE_URL, DEFAULT_SQLITE_PATH

logger = logging.getLogger(__name__)

SQLALCHEMY_DATABASE_URL = DATABASE_URL

engine_args = {}
if SQLALCHEMY_DATABASE_URL.startswith("sqlite"):
    engine_args["connect_args"] = {"check_same_thread": False, "timeout": 30}
else:
    # PostgreSQL connection pool configuration
    engine_args["pool_pre_ping"] = True
    engine_args["pool_size"] = 10
    engine_args["max_overflow"] = 20

try:
    engine = create_engine(SQLALCHEMY_DATABASE_URL, **engine_args)
except Exception as e:
    logger.warning(f"Could not initialize primary database engine ({SQLALCHEMY_DATABASE_URL}): {e}. Falling back to SQLite.")
    SQLALCHEMY_DATABASE_URL = f"sqlite:///{DEFAULT_SQLITE_PATH}"
    engine = create_engine(SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False, "timeout": 30})

if SQLALCHEMY_DATABASE_URL.startswith("sqlite"):
    @event.listens_for(engine, "connect")
    def set_sqlite_pragma(dbapi_connection, connection_record):
        try:
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA synchronous=NORMAL")
            cursor.close()
        except Exception:
            pass

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def upgrade_database_schema(db_engine):
    """Ensure newly introduced columns and tables exist in the active database engine."""
    from sqlalchemy import inspect, text
    try:
        # Create any newly defined tables (e.g. payment_requests, plans)
        Base.metadata.create_all(bind=db_engine)
        inspector = inspect(db_engine)
        tables = inspector.get_table_names()

        def _safe_add_col(conn, table_name: str, col_name: str, col_def: str, existing_cols: list):
            if col_name not in existing_cols:
                try:
                    logger.info(f"Migrating schema: adding {table_name}.{col_name}")
                    conn.execute(text(f"ALTER TABLE {table_name} ADD COLUMN {col_name} {col_def}"))
                except Exception as col_err:
                    logger.warning(f"Column migration notice ({table_name}.{col_name}): {col_err}")

        if "users" in tables:
            columns = [c["name"] for c in inspector.get_columns("users")]
            with db_engine.begin() as conn:
                _safe_add_col(conn, "users", "is_approved", "BOOLEAN DEFAULT 0", columns)
                _safe_add_col(conn, "users", "approved_at", "DATETIME", columns)
                _safe_add_col(conn, "users", "approved_by_id", "VARCHAR(36)", columns)
                _safe_add_col(conn, "users", "is_non_payment", "BOOLEAN DEFAULT 0", columns)
                _safe_add_col(conn, "users", "subscription_started_at", "DATETIME", columns)
                _safe_add_col(conn, "users", "current_period_start", "DATETIME", columns)
                _safe_add_col(conn, "users", "current_period_end", "DATETIME", columns)
                _safe_add_col(conn, "users", "custom_monthly_credits", "INTEGER", columns)
                _safe_add_col(conn, "users", "custom_brands_limit", "INTEGER", columns)
                _safe_add_col(conn, "users", "custom_allowed_platforms", "JSON", columns)
                _safe_add_col(conn, "users", "custom_price_usd", "FLOAT", columns)
                _safe_add_col(conn, "users", "enterprise_notes", "TEXT", columns)

                # Ensure all admins are approved
                conn.execute(text("UPDATE users SET is_approved = 1, is_verified = 1, is_non_payment = 1 WHERE role IN ('admin', 'support_admin')"))
                # Ensure all free accounts created directly through the Admin Panel have unlimited usage (is_non_payment = 1)
                if "audit_logs" in tables:
                    conn.execute(text(
                        "UPDATE users SET is_non_payment = 1 WHERE id IN ("
                        "SELECT target_id FROM audit_logs WHERE action = 'admin_create_free_account' AND target_id IS NOT NULL"
                        ")"
                    ))

        if "plans" in tables:
            plan_cols = [c["name"] for c in inspector.get_columns("plans")]
            with db_engine.begin() as conn:
                _safe_add_col(conn, "plans", "description", "TEXT", plan_cols)
                _safe_add_col(conn, "plans", "is_custom_pricing", "BOOLEAN DEFAULT 0", plan_cols)
                _safe_add_col(conn, "plans", "contact_url", "VARCHAR(255)", plan_cols)
                _safe_add_col(conn, "plans", "allowed_platforms", "JSON", plan_cols)
                _safe_add_col(conn, "plans", "supported_resolutions", "JSON", plan_cols)
                _safe_add_col(conn, "plans", "sort_order", "INTEGER DEFAULT 0", plan_cols)

        if "posts" in tables:
            post_cols = [c["name"] for c in inspector.get_columns("posts")]
            with db_engine.begin() as conn:
                _safe_add_col(conn, "posts", "resolution", "VARCHAR(10) DEFAULT '1K'", post_cols)

        # Seed/migrate the 4-tier BrandFlux pricing once without overwriting subsequent admin changes
        try:
            from services.plan_service import ensure_four_tier_plans_seeded
            with SessionLocal() as seed_db:
                ensure_four_tier_plans_seeded(seed_db)
        except Exception as seed_err:
            logger.warning(f"Plan seeding notice: {seed_err}")

    except Exception as e:
        logger.warning(f"Schema upgrade check notice: {e}")
