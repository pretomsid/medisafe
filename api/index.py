"""Vercel Serverless Function entrypoint for MediSafe."""
import json
import os
import shutil
import sys

# Add project root and backend to sys.path
API_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(API_DIR)
BACKEND_DIR = os.path.join(ROOT_DIR, "backend")

for p in [ROOT_DIR, BACKEND_DIR]:
    if p not in sys.path:
        sys.path.insert(0, p)

from flask import Flask
from app import create_app
from app.config import Config, default_frontend_dir

# Temporary directory is writable on Vercel
TMP_DIR = "/tmp"
TMP_DB = os.path.join(TMP_DIR, "medisafe.db")
TMP_UPLOADS = os.path.join(TMP_DIR, "uploads")
try:
    os.makedirs(TMP_UPLOADS, exist_ok=True)
except Exception:
    pass

# Locate pre-seeded database
candidate_dbs = [
    os.path.join(API_DIR, "medisafe.db"),
    os.path.join(BACKEND_DIR, "instance", "medisafe.db"),
    os.path.join(ROOT_DIR, "backend", "instance", "medisafe.db"),
    os.path.join(ROOT_DIR, "instance", "medisafe.db"),
]

db_src = None
for c in candidate_dbs:
    if os.path.exists(c):
        db_src = c
        break

# Seed database to /tmp if not already present
if db_src and not os.path.exists(TMP_DB):
    try:
        shutil.copyfile(db_src, TMP_DB)
    except Exception as e:
        print(f"Failed to copy DB from {db_src} to {TMP_DB}: {e}")

def _external_db_url():
    """Hosted database (Postgres etc.) from env. Needed for accounts to persist on Vercel."""
    url = (os.environ.get("DATABASE_URL") or os.environ.get("POSTGRES_URL")
           or os.environ.get("POSTGRES_URL_NON_POOLING") or "").strip()
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        url = "postgresql+psycopg2://" + url[len("postgresql://"):]
    return url


EXTERNAL_DB = _external_db_url()
PERSISTENT = bool(EXTERNAL_DB)

if EXTERNAL_DB:
    DB_URI = EXTERNAL_DB
    if EXTERNAL_DB.startswith("sqlite"):
        ENGINE_OPTIONS = {"connect_args": {"timeout": 30.0, "check_same_thread": False}}
    else:
        ENGINE_OPTIONS = {"pool_pre_ping": True, "pool_recycle": 280, "pool_size": 1, "max_overflow": 2}
else:
    DB_URI = f"sqlite:///{TMP_DB}" if os.path.exists(TMP_DB) else (
        f"sqlite:///{db_src}" if db_src else "sqlite:////tmp/medisafe.db"
    )
    ENGINE_OPTIONS = {"connect_args": {"timeout": 30.0, "check_same_thread": False}}
    print("WARNING: DATABASE_URL not set - using ephemeral SQLite in /tmp. "
          "New accounts will be lost on cold start / between instances.")


def _session_secret():
    """Must be identical on every serverless instance. Never a value written in the source code:
    1. SECRET_KEY env var (recommended); 2. derived from the private DATABASE_URL, which every instance shares;
    3. otherwise a random key (demo mode: sessions may not survive across instances)."""
    import hashlib
    import secrets
    if os.environ.get("SECRET_KEY"):
        return os.environ["SECRET_KEY"]
    if EXTERNAL_DB:
        print("WARNING: SECRET_KEY not set; deriving the session key from DATABASE_URL. Set SECRET_KEY.")
        return hashlib.sha256(("medisafe-session:" + EXTERNAL_DB).encode()).hexdigest()
    print("WARNING: SECRET_KEY not set; using a random per-instance key (demo only).")
    return secrets.token_hex(32)


class VercelConfig(Config):
    # Must be identical on every serverless instance, otherwise session cookies from one
    # instance are rejected by another (looks like "login not working").
    SECRET_KEY = _session_secret()
    SQLALCHEMY_DATABASE_URI = DB_URI
    SQLALCHEMY_ENGINE_OPTIONS = ENGINE_OPTIONS
    UPLOAD_FOLDER = TMP_UPLOADS
    FRONTEND_DIR = default_frontend_dir(ROOT_DIR)
    MODEL1_DIR = os.path.join(ROOT_DIR, "model1")
    MODEL2_DIR = os.path.join(ROOT_DIR, "model2")
    INTERACTION_MODEL_PATH = os.path.join(ROOT_DIR, "model1", "models", "interaction_risk_model.json")
    SESSION_COOKIE_SECURE = True
    SESSION_COOKIE_SAMESITE = "Lax"

# Top-level Flask instance required by Vercel static analyzer
app: Flask = create_app(VercelConfig)


@app.get("/api/health")
def health():
    from flask import jsonify
    from sqlalchemy import text
    from app.models import db
    try:
        db.session.execute(text("SELECT 1"))
        ok = True
    except Exception:
        ok = False
    return jsonify(ok=ok, persistent_storage=PERSISTENT,
                   note=None if PERSISTENT else "Ephemeral SQLite: set DATABASE_URL so new accounts persist")
