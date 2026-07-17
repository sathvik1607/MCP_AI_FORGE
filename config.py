"""
config.py — central bootstrap for hr_mcp.

Import this FIRST in server.py and every adapter so that:
  1. Environment variables (DB creds) load before anything touches the DB.
  2. A single shared SQLAlchemy engine is created once and reused everywhere.

Extending: adapters should do `import config` and use `config.engine`.
Never create a second engine — pooling only works if everyone shares one.
"""
import os
from pathlib import Path
from urllib.parse import quote_plus

from dotenv import load_dotenv

# ── 1. Locate package root + load .env ────────────────────────────────────────
ROOT = Path(__file__).parent.resolve()
load_dotenv(ROOT / ".env")

# ── 2. Environment variables ──────────────────────────────────────────────────
DB_HOST     = os.environ["DB_HOST"]
DB_USER     = os.environ["DB_USER"]
DB_PASSWORD = os.environ["DB_PASSWORD"]
DB_NAME     = os.environ.get("DB_NAME", "hr_db")
DB_PORT     = os.environ.get("DB_PORT", "3306")

# ── 3. Shared database engine (singleton) ─────────────────────────────────────
from sqlalchemy import create_engine

engine = create_engine(
    f"mysql+pymysql://{DB_USER}:{quote_plus(DB_PASSWORD)}@{DB_HOST}:{DB_PORT}/{DB_NAME}",
    pool_pre_ping=True,   # transparently reconnect if RDS dropped the connection
    pool_recycle=3600,    # recycle connections every hour
)
