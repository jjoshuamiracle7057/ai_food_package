"""Application configuration for MoFPI PackWise AI."""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_SQLITE_PATH = BASE_DIR / "packwise.db"


def get_database_url() -> str:
    """Return PostgreSQL URL from environment (Render/prod) or local SQLite fallback."""
    url = os.getenv("DATABASE_URL", "").strip()
    if not url:
        return f"sqlite:///{DEFAULT_SQLITE_PATH.as_posix()}"
    # Render sometimes supplies postgres:// which SQLAlchemy 2.0 requires as postgresql://
    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql://", 1)
    return url


APP_TITLE = "MoFPI PackWise AI — Food Packaging Decision-Support Platform"
APP_VERSION = "1.0.0"
