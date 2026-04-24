"""Shared core: DB client, env, auth helpers, small utilities.

Every router imports from this module so that `db`, auth dependencies, and
config stay a single source of truth. Nothing here registers routes or
creates a FastAPI app — that's server.py's job.
"""
import os
import uuid
import logging
from pathlib import Path
from datetime import datetime, timezone, timedelta

import bcrypt
import jwt as pyjwt
from dotenv import load_dotenv
from fastapi import Depends, HTTPException, UploadFile
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from motor.motor_asyncio import AsyncIOMotorClient

from storage import put_object, get_object

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / ".env")

MONGO_URL = os.environ["MONGO_URL"]
DB_NAME = os.environ["DB_NAME"]
EMERGENT_KEY = os.environ.get("EMERGENT_LLM_KEY", "")
OPENAI_KEY = os.environ.get("OPENAI_API_KEY", "") or EMERGENT_KEY
JWT_SECRET = os.environ.get("JWT_SECRET", "dev-secret")
APP_NAME = os.environ.get("APP_NAME", "himt")
ADMIN_SEED_EMAIL = os.environ.get("ADMIN_SEED_EMAIL", "admin@himt.edu")
ADMIN_SEED_PASSWORD = os.environ.get("ADMIN_SEED_PASSWORD", "himt12345")

client = AsyncIOMotorClient(MONGO_URL)
db = client[DB_NAME]

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
logger = logging.getLogger("himt")

bearer = HTTPBearer(auto_error=False)


# ---------- Helpers ----------
def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def hash_pwd(pwd: str) -> str:
    return bcrypt.hashpw(pwd.encode(), bcrypt.gensalt()).decode()


def check_pwd(pwd: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(pwd.encode(), hashed.encode())
    except Exception:
        return False


def make_token(payload: dict, hours: int = 24) -> str:
    payload = {**payload, "exp": datetime.now(timezone.utc) + timedelta(hours=hours)}
    return pyjwt.encode(payload, JWT_SECRET, algorithm="HS256")


def decode_token(token: str) -> dict:
    try:
        return pyjwt.decode(token, JWT_SECRET, algorithms=["HS256"])
    except pyjwt.ExpiredSignatureError:
        raise HTTPException(401, "Token expired")
    except pyjwt.InvalidTokenError:
        raise HTTPException(401, "Invalid token")


async def require_admin(creds: HTTPAuthorizationCredentials = Depends(bearer)) -> dict:
    if not creds:
        raise HTTPException(401, "Missing auth")
    p = decode_token(creds.credentials)
    if p.get("role") != "admin":
        raise HTTPException(403, "Admin only")
    admin = await db.admins.find_one({"id": p["sub"]}, {"_id": 0, "password_hash": 0})
    if not admin:
        raise HTTPException(401, "Admin not found")
    return admin


async def require_student(creds: HTTPAuthorizationCredentials = Depends(bearer)) -> dict:
    if not creds:
        raise HTTPException(401, "Missing auth")
    p = decode_token(creds.credentials)
    if p.get("role") != "student":
        raise HTTPException(403, "Student only")
    return p


async def resolve_questions_for_test(test: dict) -> list:
    """Resolve the concrete question set for an attempt:
       pinned specific_question_ids + random sample per bank selection, deduped.
    """
    import random
    specific_ids = list(test.get("specific_question_ids") or [])
    selections = test.get("question_selections") or []
    picked = []
    seen = set()

    if specific_ids:
        pinned = await db.questions.find({"id": {"$in": specific_ids}}, {"_id": 0}).to_list(500)
        by_id = {q["id"]: q for q in pinned}
        for qid in specific_ids:
            q = by_id.get(qid)
            if q and qid not in seen:
                picked.append(q)
                seen.add(qid)

    for sel in selections:
        bank_id = sel.get("bank_id")
        count = int(sel.get("count") or 0)
        if not bank_id or count <= 0:
            continue
        pool = await db.questions.find(
            {"bank_id": bank_id, "id": {"$nin": list(seen)}}, {"_id": 0},
        ).to_list(5000)
        if not pool:
            continue
        k = min(count, len(pool))
        sample = random.sample(pool, k)
        for q in sample:
            if q["id"] not in seen:
                picked.append(q)
                seen.add(q["id"])

    if not picked:
        legacy = await db.questions.find({"test_id": test["id"]}, {"_id": 0}).to_list(500)
        picked = legacy

    return picked


async def save_upload(file: UploadFile, sub: str, attempt_id: str) -> dict:
    """Persist an uploaded file to object storage + record metadata in db.files.
    Uses the Drive-aware async writer so uploads land in Google Drive when
    an admin has connected one, else falling through to Object Storage /
    local-disk fallback."""
    from storage import put_async
    data = await file.read()
    ext = (file.filename.rsplit(".", 1)[-1] if file.filename and "." in file.filename else "bin").lower()
    fid = str(uuid.uuid4())
    path = f"{APP_NAME}/{sub}/{attempt_id}/{fid}.{ext}"
    await put_async(db, path, data, file.content_type or "application/octet-stream")
    rec = {
        "id": fid,
        "storage_path": path,
        "original_filename": file.filename,
        "content_type": file.content_type or "application/octet-stream",
        "size": len(data),
        "attempt_id": attempt_id,
        "is_deleted": False,
        "created_at": now_iso(),
    }
    await db.files.insert_one(rec)
    rec.pop("_id", None)
    return rec


# Re-export commonly-used storage helpers so routers don't import storage directly.
__all__ = [
    "db", "client", "logger",
    "APP_NAME", "EMERGENT_KEY", "OPENAI_KEY", "JWT_SECRET",
    "ADMIN_SEED_EMAIL", "ADMIN_SEED_PASSWORD",
    "now_iso", "hash_pwd", "check_pwd", "make_token", "decode_token",
    "require_admin", "require_student", "bearer",
    "resolve_questions_for_test", "save_upload",
    "put_object", "get_object",
]
