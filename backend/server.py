"""HIMT — Secure Oral Assessment Platform backend."""
import os
import uuid
import io
import bcrypt
import jwt as pyjwt
import logging
from pathlib import Path
from typing import List, Optional, Literal
from datetime import datetime, timezone, timedelta

from fastapi import FastAPI, APIRouter, HTTPException, Depends, UploadFile, File, Form, Query, Header, Response, BackgroundTasks, WebSocket, WebSocketDisconnect, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
from pydantic import BaseModel, Field, EmailStr, ConfigDict

from emergentintegrations.llm.openai import OpenAISpeechToText
from emergentintegrations.llm.chat import LlmChat, UserMessage, ImageContent

from storage import put_object, get_object, init_storage
from student_instructions import STUDENT_INSTRUCTIONS_HTML
from admin_manual import ADMIN_MANUAL_HTML


ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / ".env")

MONGO_URL = os.environ["MONGO_URL"]
DB_NAME = os.environ["DB_NAME"]
EMERGENT_KEY = os.environ.get("EMERGENT_LLM_KEY", "")
# Optional: if the user supplies a direct OpenAI API key, Whisper/chat will use it
# (workaround for any upstream proxy outage). Falls back to EMERGENT_KEY otherwise.
OPENAI_KEY = os.environ.get("OPENAI_API_KEY", "") or EMERGENT_KEY
JWT_SECRET = os.environ.get("JWT_SECRET", "dev-secret")
APP_NAME = os.environ.get("APP_NAME", "himt")
ADMIN_SEED_EMAIL = os.environ.get("ADMIN_SEED_EMAIL", "admin@himt.edu")
ADMIN_SEED_PASSWORD = os.environ.get("ADMIN_SEED_PASSWORD", "himt12345")

client = AsyncIOMotorClient(MONGO_URL)
db = client[DB_NAME]

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
logger = logging.getLogger("himt")

app = FastAPI(title="HIMT Assessment API")
api = APIRouter(prefix="/api")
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


async def _resolve_questions_for_test(test: dict) -> list:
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
        # preserve admin's ordering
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

    # Backward-compat: if the test has no selections, fall back to legacy test_id questions
    if not picked:
        legacy = await db.questions.find({"test_id": test["id"]}, {"_id": 0}).to_list(500)
        picked = legacy

    return picked


# ---------- Pydantic Models ----------
class AdminLoginIn(BaseModel):
    email: EmailStr
    password: str


class AdminOut(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str
    email: str
    name: str


class BankSelection(BaseModel):
    bank_id: str
    count: int = 1


class TestIn(BaseModel):
    title: str
    description: str = ""
    question_count: int = 5
    ttr_seconds: int = 5
    answer_duration_seconds: int = 30
    total_duration_minutes: int = 30
    proctoring_enabled: bool = True
    batches: List[str] = []
    scheduled_start: Optional[str] = None  # ISO 8601 datetime (UTC)
    scheduled_end: Optional[str] = None
    question_selections: List[BankSelection] = []  # {bank_id, count} — random per attempt
    specific_question_ids: List[str] = []  # pinned specific question ids
    proctoring_config: dict = Field(default_factory=lambda: {
        "id_ocr": True,
        "env_scan_360": True,
        "webcam_recording": True,
        "screen_recording": True,
        "tab_switch_detection": True,
        "fullscreen_lockdown": True,
        "gaze_detection": True,
        "virtual_camera_detection": True,
        "audio_fingerprinting": True,
    })


class QuestionBankIn(BaseModel):
    name: str
    description: str = ""


class QuestionIn(BaseModel):
    text: str
    key_concepts: List[str] = []
    ideal_answer: str = ""
    max_score: float = 10.0
    bank_id: Optional[str] = None  # set when authored via bank endpoints


class InviteIn(BaseModel):
    email: EmailStr
    student_name: str
    batch: Optional[str] = None


class HumanGradeIn(BaseModel):
    scores: dict  # {answer_id: score}
    feedback: Optional[dict] = None  # {answer_id: text}


class ProctoringEventIn(BaseModel):
    type: Literal["tab_switch", "gaze_away", "secondary_voice", "virtual_camera", "fullscreen_exit", "window_blur"]
    severity: Literal["low", "medium", "high"] = "medium"
    details: str = ""


# ---------- Startup: seed admin, init storage ----------
@app.on_event("startup")
async def on_startup():
    try:
        init_storage()
    except Exception as e:
        logger.error(f"Storage init failed: {e}")

    existing = await db.admins.find_one({"email": ADMIN_SEED_EMAIL.lower()})
    if not existing:
        await db.admins.insert_one({
            "id": str(uuid.uuid4()),
            "email": ADMIN_SEED_EMAIL.lower(),
            "password_hash": hash_pwd(ADMIN_SEED_PASSWORD),
            "name": "HIMT Admin",
            "created_at": now_iso(),
        })
        logger.info(f"Seeded admin {ADMIN_SEED_EMAIL}")

    await db.tokens.create_index("jwt", unique=True)
    await db.tests.create_index("id", unique=True)
    await db.questions.create_index("id", unique=True)
    await db.attempts.create_index("id", unique=True)
    await db.question_banks.create_index("id", unique=True)
    await db.env_scan_handoffs.create_index("id", unique=True)

    # De-duplicate any existing duplicate attempts (same token_id) — keep the most
    # complete one (graded > submitted > grading > in_progress, tie-break on latest started).
    rank_order = {"graded": 4, "submitted": 3, "grading": 2, "in_progress": 1}
    pipeline = [{"$group": {"_id": "$token_id", "ids": {"$push": "$id"}, "count": {"$sum": 1}}}, {"$match": {"count": {"$gt": 1}}}]
    async for group in db.attempts.aggregate(pipeline):
        docs = await db.attempts.find({"id": {"$in": group["ids"]}}, {"_id": 0}).to_list(100)
        docs.sort(key=lambda d: (rank_order.get(d.get("status"), 0), d.get("started_at") or ""), reverse=True)
        keep = docs[0]["id"]
        drop = [d["id"] for d in docs[1:]]
        if drop:
            await db.attempts.delete_many({"id": {"$in": drop}})
            # cascade delete related answers
            await db.answers.delete_many({"attempt_id": {"$in": drop}})
            logger.info(f"Deduped attempts for token {group['_id']}: kept {keep}, removed {len(drop)}")

    # Now enforce uniqueness at the DB level — prevents future races
    try:
        await db.attempts.create_index("token_id", unique=True)
    except Exception as e:
        logger.warning(f"attempts.token_id unique index not created: {e}")

    # One-shot migration: questions without bank_id → create a default bank per test
    # Forces legacy tests to use the bank-based question selection model.
    legacy = await db.questions.count_documents({"bank_id": {"$in": [None, ""]}})
    if legacy:
        logger.info(f"Migrating {legacy} legacy test-scoped questions into banks…")
        tests = await db.tests.find({}, {"_id": 0}).to_list(1000)
        for t in tests:
            orphan_qs = await db.questions.find(
                {"test_id": t["id"], "bank_id": {"$in": [None, ""]}},
                {"_id": 0},
            ).to_list(1000)
            if not orphan_qs:
                continue
            bank = {
                "id": str(uuid.uuid4()),
                "name": f"Migrated · {t.get('title', 'Test')}",
                "description": f"Auto-created from legacy questions attached to test '{t.get('title')}'.",
                "created_at": now_iso(),
            }
            await db.question_banks.insert_one(bank)
            await db.questions.update_many(
                {"test_id": t["id"], "bank_id": {"$in": [None, ""]}},
                {"$set": {"bank_id": bank["id"]}},
            )
            await db.tests.update_one(
                {"id": t["id"]},
                {"$set": {
                    "question_selections": [{"bank_id": bank["id"], "count": t.get("question_count", len(orphan_qs))}],
                }},
            )
        logger.info("Legacy migration complete.")


@app.on_event("shutdown")
async def on_shutdown():
    client.close()


# ---------- Admin Auth ----------
@api.post("/admin/login")
async def admin_login(body: AdminLoginIn):
    admin = await db.admins.find_one({"email": body.email.lower()})
    if not admin or not check_pwd(body.password, admin["password_hash"]):
        raise HTTPException(401, "Invalid credentials")
    token = make_token({"sub": admin["id"], "role": "admin", "email": admin["email"]}, hours=24)
    return {
        "token": token,
        "admin": {"id": admin["id"], "email": admin["email"], "name": admin["name"]},
    }


@api.get("/admin/me")
async def admin_me(admin=Depends(require_admin)):
    return admin


# ---------- Tests ----------
@api.post("/admin/tests")
async def create_test(body: TestIn, admin=Depends(require_admin)):
    doc = {
        "id": str(uuid.uuid4()),
        "created_by": admin["id"],
        "created_at": now_iso(),
        "is_active": True,
        **body.model_dump(),
    }
    await db.tests.insert_one(doc)
    doc.pop("_id", None)
    return doc


@api.get("/admin/tests")
async def list_tests(admin=Depends(require_admin)):
    tests = await db.tests.find({}, {"_id": 0}).sort("created_at", -1).to_list(500)
    for t in tests:
        selections = t.get("question_selections") or []
        specific = t.get("specific_question_ids") or []
        effective = sum(int(s.get("count") or 0) for s in selections) + len(specific)
        if effective == 0:
            effective = await db.questions.count_documents({"test_id": t["id"]})
        t["question_count_actual"] = effective
        t["attempts_count"] = await db.attempts.count_documents({"test_id": t["id"]})
    return tests


@api.get("/admin/tests/{test_id}")
async def get_test(test_id: str, admin=Depends(require_admin)):
    t = await db.tests.find_one({"id": test_id}, {"_id": 0})
    if not t:
        raise HTTPException(404, "Test not found")
    return t


@api.patch("/admin/tests/{test_id}")
async def update_test(test_id: str, body: TestIn, admin=Depends(require_admin)):
    await db.tests.update_one({"id": test_id}, {"$set": body.model_dump()})
    return await db.tests.find_one({"id": test_id}, {"_id": 0})


@api.delete("/admin/tests/{test_id}")
async def delete_test(test_id: str, admin=Depends(require_admin)):
    await db.tests.delete_one({"id": test_id})
    await db.questions.delete_many({"test_id": test_id})
    return {"ok": True}


# ---------- Question Banks ----------
@api.post("/admin/question-banks")
async def create_bank(body: QuestionBankIn, admin=Depends(require_admin)):
    doc = {
        "id": str(uuid.uuid4()),
        "created_by": admin["id"],
        "created_at": now_iso(),
        **body.model_dump(),
    }
    await db.question_banks.insert_one(doc)
    doc.pop("_id", None)
    return doc


@api.get("/admin/question-banks")
async def list_banks(admin=Depends(require_admin)):
    banks = await db.question_banks.find({}, {"_id": 0}).sort("created_at", -1).to_list(500)
    for b in banks:
        b["question_count"] = await db.questions.count_documents({"bank_id": b["id"]})
    return banks


@api.get("/admin/question-banks/{bank_id}")
async def get_bank(bank_id: str, admin=Depends(require_admin)):
    b = await db.question_banks.find_one({"id": bank_id}, {"_id": 0})
    if not b:
        raise HTTPException(404, "Bank not found")
    b["question_count"] = await db.questions.count_documents({"bank_id": bank_id})
    return b


@api.patch("/admin/question-banks/{bank_id}")
async def update_bank(bank_id: str, body: QuestionBankIn, admin=Depends(require_admin)):
    res = await db.question_banks.update_one({"id": bank_id}, {"$set": body.model_dump()})
    if res.matched_count == 0:
        raise HTTPException(404, "Bank not found")
    return await db.question_banks.find_one({"id": bank_id}, {"_id": 0})


@api.delete("/admin/question-banks/{bank_id}")
async def delete_bank(bank_id: str, admin=Depends(require_admin)):
    # Reject delete if any test currently references this bank
    in_use = await db.tests.count_documents({"question_selections.bank_id": bank_id})
    if in_use:
        raise HTTPException(400, f"Bank is referenced by {in_use} test(s). Remove selections first.")
    await db.question_banks.delete_one({"id": bank_id})
    await db.questions.delete_many({"bank_id": bank_id})
    return {"ok": True}


@api.get("/admin/question-banks/{bank_id}/questions")
async def list_bank_questions(bank_id: str, admin=Depends(require_admin)):
    return await db.questions.find({"bank_id": bank_id}, {"_id": 0}).sort("created_at", 1).to_list(2000)


@api.post("/admin/question-banks/{bank_id}/questions")
async def add_bank_question(bank_id: str, body: QuestionIn, admin=Depends(require_admin)):
    b = await db.question_banks.find_one({"id": bank_id})
    if not b:
        raise HTTPException(404, "Bank not found")
    payload = body.model_dump()
    payload["bank_id"] = bank_id
    doc = {"id": str(uuid.uuid4()), "created_at": now_iso(), **payload}
    await db.questions.insert_one(doc)
    doc.pop("_id", None)
    return doc


@api.post("/admin/question-banks/{bank_id}/questions/bulk")
async def bulk_upload_bank_questions(bank_id: str, file: UploadFile = File(...), admin=Depends(require_admin)):
    """CSV bulk import into a bank. Headers: text, key_concepts, ideal_answer, max_score"""
    import csv
    import io as _io
    b = await db.question_banks.find_one({"id": bank_id})
    if not b:
        raise HTTPException(404, "Bank not found")
    data = await file.read()
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("latin-1")
    reader = csv.DictReader(_io.StringIO(text))
    created, errors = [], []
    for i, row in enumerate(reader, start=2):
        try:
            text_val = (row.get("text") or "").strip()
            if not text_val:
                errors.append({"row": i, "error": "empty text"})
                continue
            raw_kc = (row.get("key_concepts") or "").strip()
            kc = [s.strip() for s in raw_kc.replace(";", "|").split("|") if s.strip()]
            doc = {
                "id": str(uuid.uuid4()),
                "bank_id": bank_id,
                "text": text_val,
                "key_concepts": kc,
                "ideal_answer": (row.get("ideal_answer") or "").strip(),
                "max_score": float(row.get("max_score") or 10),
                "created_at": now_iso(),
            }
            await db.questions.insert_one(doc)
            doc.pop("_id", None)
            created.append(doc)
        except Exception as e:
            errors.append({"row": i, "error": str(e)})
    return {"created": len(created), "errors": errors, "questions": created}


# ---------- Questions ----------
@api.post("/admin/tests/{test_id}/questions")
async def add_question(test_id: str, body: QuestionIn, admin=Depends(require_admin)):
    t = await db.tests.find_one({"id": test_id})
    if not t:
        raise HTTPException(404, "Test not found")
    doc = {"id": str(uuid.uuid4()), "test_id": test_id, "created_at": now_iso(), **body.model_dump()}
    await db.questions.insert_one(doc)
    doc.pop("_id", None)
    return doc


@api.get("/admin/tests/{test_id}/questions")
async def list_questions(test_id: str, admin=Depends(require_admin)):
    return await db.questions.find({"test_id": test_id}, {"_id": 0}).to_list(500)


@api.patch("/admin/questions/{qid}")
async def update_question(qid: str, body: QuestionIn, admin=Depends(require_admin)):
    await db.questions.update_one({"id": qid}, {"$set": body.model_dump()})
    return await db.questions.find_one({"id": qid}, {"_id": 0})


@api.delete("/admin/questions/{qid}")
async def delete_question(qid: str, admin=Depends(require_admin)):
    await db.questions.delete_one({"id": qid})
    return {"ok": True}


@api.post("/admin/tests/{test_id}/questions/bulk")
async def bulk_upload_questions(test_id: str, file: UploadFile = File(...), admin=Depends(require_admin)):
    """CSV bulk import for questions. Headers: text, key_concepts, ideal_answer, max_score
    key_concepts can be pipe-separated or semicolon-separated."""
    import csv
    import io as _io
    t = await db.tests.find_one({"id": test_id})
    if not t:
        raise HTTPException(404, "Test not found")
    data = await file.read()
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("latin-1")
    reader = csv.DictReader(_io.StringIO(text))
    created, errors = [], []
    for i, row in enumerate(reader, start=2):
        try:
            text_val = (row.get("text") or "").strip()
            if not text_val:
                errors.append({"row": i, "error": "empty text"})
                continue
            raw_kc = (row.get("key_concepts") or "").strip()
            kc = [s.strip() for s in raw_kc.replace(";", "|").split("|") if s.strip()]
            doc = {
                "id": str(uuid.uuid4()),
                "test_id": test_id,
                "text": text_val,
                "key_concepts": kc,
                "ideal_answer": (row.get("ideal_answer") or "").strip(),
                "max_score": float(row.get("max_score") or 10),
                "created_at": now_iso(),
            }
            await db.questions.insert_one(doc)
            doc.pop("_id", None)
            created.append(doc)
        except Exception as e:
            errors.append({"row": i, "error": str(e)})
    return {"created": len(created), "errors": errors, "questions": created}


@api.get("/admin/questions/sample-csv")
async def sample_questions_csv(admin=Depends(require_admin)):
    content = (
        "text,key_concepts,ideal_answer,max_score\n"
        "What is the function of a ballast tank?,ballast|stability|water|weight,"
        "Ballast tanks are compartments that hold water to improve ship stability and trim.,10\n"
        "Explain SOLAS convention.,SOLAS|safety|life|sea|international,"
        "Safety of Life at Sea — IMO convention regulating minimum safety standards for merchant ships.,10\n"
        "What is the purpose of a rudder?,steering|direction|hydrodynamic,"
        "A rudder is a flat plate that steers the ship by redirecting water flow.,8\n"
    )
    return Response(
        content=content,
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=himt_questions_sample.csv"},
    )


# ---------- Invites (one-time JWT links) ----------
@api.post("/admin/tests/{test_id}/invite")
async def create_invite(test_id: str, body: InviteIn, admin=Depends(require_admin)):
    t = await db.tests.find_one({"id": test_id})
    if not t:
        raise HTTPException(404, "Test not found")
    batch_val = (body.batch or "").strip() or None
    assigned = t.get("batches") or []
    if batch_val and assigned and batch_val not in assigned:
        raise HTTPException(
            400,
            f"Batch '{batch_val}' is not assigned to this test. Allowed: {', '.join(assigned) or 'none'}",
        )
    token_id = str(uuid.uuid4())
    jwt_token = make_token(
        {"sub": token_id, "role": "student", "email": body.email.lower(), "test_id": test_id, "name": body.student_name},
        hours=72,
    )
    doc = {
        "id": token_id,
        "jwt": jwt_token,
        "email": body.email.lower(),
        "student_name": body.student_name,
        "batch": batch_val,
        "test_id": test_id,
        "is_used": False,
        "used_at": None,
        "created_at": now_iso(),
        "expires_at": (datetime.now(timezone.utc) + timedelta(hours=72)).isoformat(),
    }
    await db.tokens.insert_one(doc)
    doc.pop("_id", None)
    return doc


@api.get("/admin/tests/{test_id}/invites")
async def list_invites(test_id: str, admin=Depends(require_admin)):
    return await db.tokens.find({"test_id": test_id}, {"_id": 0}).sort("created_at", -1).to_list(500)


@api.post("/admin/invites/bulk-delete")
async def bulk_delete_invites(body: dict, admin=Depends(require_admin)):
    """Delete multiple invites (and any in-progress attempts). Body: {ids: [token_id, ...]}"""
    ids = body.get("ids") or []
    if not isinstance(ids, list) or not ids:
        raise HTTPException(400, "ids list required")
    res = await db.tokens.delete_many({"id": {"$in": ids}})
    # Also remove not-yet-submitted attempts tied to these tokens
    await db.attempts.delete_many({
        "token_id": {"$in": ids},
        "status": {"$in": ["in_progress", "grading"]},
    })
    return {"deleted": res.deleted_count}


@api.delete("/admin/invites/{invite_id}")
async def delete_invite(invite_id: str, admin=Depends(require_admin)):
    res = await db.tokens.delete_one({"id": invite_id})
    await db.attempts.delete_many({
        "token_id": invite_id,
        "status": {"$in": ["in_progress", "grading"]},
    })
    if res.deleted_count == 0:
        raise HTTPException(404, "Invite not found")
    return {"ok": True}


@api.post("/admin/tests/{test_id}/invites/bulk")
async def bulk_upload_invites(test_id: str, file: UploadFile = File(...), admin=Depends(require_admin)):
    """CSV bulk import for student invites. Headers: student_name, email"""
    import csv
    import io as _io
    t = await db.tests.find_one({"id": test_id})
    if not t:
        raise HTTPException(404, "Test not found")
    data = await file.read()
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("latin-1")
    reader = csv.DictReader(_io.StringIO(text))
    assigned = t.get("batches") or []
    created, errors = [], []
    for i, row in enumerate(reader, start=2):
        try:
            email = (row.get("email") or "").strip().lower()
            name = (row.get("student_name") or row.get("name") or "").strip()
            batch = (row.get("batch") or "").strip() or None
            if not email or not name:
                errors.append({"row": i, "error": "email and student_name required"})
                continue
            if batch and assigned and batch not in assigned:
                errors.append({"row": i, "error": f"batch '{batch}' not assigned to this test"})
                continue
            token_id = str(uuid.uuid4())
            jwt_token = make_token(
                {"sub": token_id, "role": "student", "email": email, "test_id": test_id, "name": name},
                hours=72,
            )
            doc = {
                "id": token_id,
                "jwt": jwt_token,
                "email": email,
                "student_name": name,
                "batch": batch,
                "test_id": test_id,
                "is_used": False,
                "used_at": None,
                "created_at": now_iso(),
                "expires_at": (datetime.now(timezone.utc) + timedelta(hours=72)).isoformat(),
            }
            await db.tokens.insert_one(doc)
            doc.pop("_id", None)
            created.append(doc)
        except Exception as e:
            errors.append({"row": i, "error": str(e)})
    return {"created": len(created), "errors": errors, "invites": created}


@api.get("/admin/invites/sample-csv")
async def sample_invites_csv(admin=Depends(require_admin)):
    content = (
        "student_name,email,batch\n"
        "Arjun Sharma,arjun.sharma@college.edu,DNS-2026-A\n"
        "Priya Nair,priya.nair@college.edu,DNS-2026-A\n"
        "Rahul Verma,rahul.verma@college.edu,DNS-2026-B\n"
    )
    return Response(
        content=content,
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=himt_students_sample.csv"},
    )


@api.get("/admin/tests/{test_id}/invites/export-csv")
async def export_invites_csv(test_id: str, request_host: Optional[str] = Query(None), admin=Depends(require_admin)):
    """Export all invites for a test as CSV including the test link."""
    t = await db.tests.find_one({"id": test_id}, {"_id": 0})
    if not t:
        raise HTTPException(404, "Test not found")
    invites = await db.tokens.find({"test_id": test_id}, {"_id": 0}).sort("created_at", -1).to_list(2000)
    import csv
    import io as _io
    base = (request_host or "").rstrip("/")
    buf = _io.StringIO()
    w = csv.writer(buf)
    w.writerow(["student_name", "email", "batch", "status", "test_link", "token", "created_at"])
    for inv in invites:
        link = f"{base}/exam/{inv['jwt']}" if base else f"/exam/{inv['jwt']}"
        w.writerow([
            inv["student_name"], inv["email"], inv.get("batch") or "",
            "used" if inv["is_used"] else "active",
            link, inv["jwt"], inv["created_at"],
        ])
    safe_title = "".join(c if c.isalnum() else "_" for c in t.get("title", "test"))[:40]
    return Response(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=himt_invites_{safe_title}.csv"},
    )


# ---------- Live progress monitoring ----------
@api.get("/admin/tests/{test_id}/live-progress")
async def test_live_progress(test_id: str, admin=Depends(require_admin)):
    """Return current in-progress / recently-submitted attempts for a test, for the live monitor."""
    return await _build_live_progress(test_id)


@api.post("/student/attempt/{attempt_id}/heartbeat")
async def attempt_heartbeat(
    attempt_id: str,
    body: dict,
    student=Depends(require_student),
):
    a = await db.attempts.find_one({"id": attempt_id, "token_id": student["sub"]})
    if not a:
        raise HTTPException(404, "Attempt not found")
    update = {"last_activity_at": now_iso()}
    if "current_question_index" in body:
        update["current_question_index"] = int(body["current_question_index"])
    await db.attempts.update_one({"id": attempt_id}, {"$set": update})
    return {"ok": True}


@api.get("/student/client-info")
async def student_client_info(request: Request, student=Depends(require_student)):
    """Returns client IP for watermarking the screen recording."""
    fwd = request.headers.get("x-forwarded-for") or ""
    ip = fwd.split(",")[0].strip() if fwd else (request.client.host if request.client else "0.0.0.0")
    return {"ip": ip, "student_id": student.get("sub"), "name": student.get("name", "")}


# ---------- Student: verify token + start attempt ----------
@api.post("/student/verify")
async def student_verify(body: dict):
    token = body.get("token", "")
    p = decode_token(token)
    if p.get("role") != "student":
        raise HTTPException(401, "Invalid token")
    rec = await db.tokens.find_one({"id": p["sub"]}, {"_id": 0})
    if not rec:
        raise HTTPException(404, "Token record not found")
    test = await db.tests.find_one({"id": rec["test_id"]}, {"_id": 0})
    if not test:
        raise HTTPException(404, "Test not found")
    attempt = await db.attempts.find_one({"token_id": p["sub"]}, {"_id": 0})

    # Compute schedule window info
    now = datetime.now(timezone.utc)
    schedule_info = {"is_open": True, "not_yet": False, "expired": False, "opens_in_seconds": 0, "closes_in_seconds": 0}
    try:
        if test.get("scheduled_start"):
            start = datetime.fromisoformat(test["scheduled_start"].replace("Z", "+00:00"))
            if now < start:
                schedule_info["is_open"] = False
                schedule_info["not_yet"] = True
                schedule_info["opens_in_seconds"] = int((start - now).total_seconds())
        if test.get("scheduled_end"):
            end = datetime.fromisoformat(test["scheduled_end"].replace("Z", "+00:00"))
            if now > end:
                schedule_info["is_open"] = False
                schedule_info["expired"] = True
            else:
                schedule_info["closes_in_seconds"] = int((end - now).total_seconds())
    except Exception as e:
        logger.error(f"Schedule parse error: {e}")

    return {
        "token": token,
        "email": rec["email"],
        "student_name": rec["student_name"],
        "batch": rec.get("batch"),
        "test": test,
        "is_used": rec["is_used"],
        "attempt_status": attempt["status"] if attempt else None,
        "attempt_id": attempt["id"] if attempt else None,
        "schedule": schedule_info,
    }


@api.post("/student/attempt/start")
async def start_attempt(student=Depends(require_student)):
    rec = await db.tokens.find_one({"id": student["sub"]})
    if not rec:
        raise HTTPException(404, "Invalid invite")
    test = await db.tests.find_one({"id": rec["test_id"]}, {"_id": 0})
    if not test:
        raise HTTPException(404, "Test not found")

    # Idempotency: ALWAYS prefer an existing attempt for this token.
    # Prevents duplicate attempts from refresh / double-mount / race.
    existing = await db.attempts.find_one({"token_id": student["sub"]}, {"_id": 0})
    if existing:
        return existing

    # Schedule gate (only if no existing attempt yet)
    now = datetime.now(timezone.utc)
    if test.get("scheduled_start"):
        try:
            start = datetime.fromisoformat(test["scheduled_start"].replace("Z", "+00:00"))
            if now < start:
                raise HTTPException(403, f"Test opens at {test['scheduled_start']}")
        except ValueError:
            pass
    if test.get("scheduled_end"):
        try:
            end = datetime.fromisoformat(test["scheduled_end"].replace("Z", "+00:00"))
            if now > end:
                raise HTTPException(403, f"Test closed at {test['scheduled_end']}")
        except ValueError:
            pass

    if rec["is_used"]:
        # token used but no attempt found (corrupt state) — refuse
        raise HTTPException(403, "Token already used")

    questions = await _resolve_questions_for_test(test)
    # Cap at question_count only if legacy fallback returned more than requested.
    if not (test.get("question_selections") or test.get("specific_question_ids")):
        questions = questions[: max(1, int(test.get("question_count") or len(questions)))]
    selected = questions

    attempt = {
        "id": str(uuid.uuid4()),
        "token_id": student["sub"],
        "test_id": rec["test_id"],
        "student_email": rec["email"],
        "student_name": rec["student_name"],
        "batch": rec.get("batch"),
        "question_ids": [q["id"] for q in selected],
        "status": "in_progress",
        "started_at": now_iso(),
        "last_activity_at": now_iso(),
        "current_question_index": 0,
        "submitted_at": None,
        "id_card_path": None,
        "env_scan_paths": [],
        "webcam_recording_path": None,
        "screen_recording_path": None,
        "proctoring_flags": [],
        "ai_total_score": None,
        "human_total_score": None,
        "final_score": None,
        "max_possible_score": sum(q.get("max_score", 10) for q in selected),
    }
    try:
        await db.attempts.insert_one(attempt)
    except Exception:
        # Race: another request inserted the same token_id attempt — return it
        existing = await db.attempts.find_one({"token_id": student["sub"]}, {"_id": 0})
        if existing:
            return existing
        raise
    await db.tokens.update_one({"id": student["sub"]}, {"$set": {"is_used": True, "used_at": now_iso()}})
    attempt.pop("_id", None)
    return attempt


@api.get("/student/attempt/{attempt_id}/status")
async def get_attempt_status(attempt_id: str, student=Depends(require_student)):
    a = await db.attempts.find_one(
        {"id": attempt_id, "token_id": student["sub"]},
        {"_id": 0, "id": 1, "status": 1, "ai_total_score": 1, "submitted_at": 1},
    )
    if not a:
        raise HTTPException(404, "Not found")
    return a


@api.get("/student/attempt/{attempt_id}")
async def get_attempt_student(attempt_id: str, student=Depends(require_student)):
    a = await db.attempts.find_one({"id": attempt_id, "token_id": student["sub"]}, {"_id": 0})
    if not a:
        raise HTTPException(404, "Not found")
    test = await db.tests.find_one({"id": a["test_id"]}, {"_id": 0})
    pc = (test or {}).get("proctoring_config") or {}
    id_ocr = a.get("id_ocr") or {}
    id_ok = (not pc.get("id_ocr", True)) or bool(id_ocr.get("verified"))

    # Questions are only revealed once ID is verified (if id_ocr proctoring is on).
    # Meta (test config, proctoring_config) is always returned so the EnvCheck UI can render.
    if id_ok:
        qs = await db.questions.find(
            {"id": {"$in": a["question_ids"]}}, {"_id": 0, "key_concepts": 0, "ideal_answer": 0}
        ).to_list(500)
        qs_by_id = {q["id"]: q for q in qs}
        a["questions"] = [qs_by_id[qid] for qid in a["question_ids"] if qid in qs_by_id]
    else:
        a["questions"] = []
        a["id_verification_required"] = True
    a["test"] = test
    return a


# ---------- File upload helpers ----------
async def _save_upload(file: UploadFile, sub: str, attempt_id: str) -> dict:
    data = await file.read()
    ext = (file.filename.rsplit(".", 1)[-1] if file.filename and "." in file.filename else "bin").lower()
    fid = str(uuid.uuid4())
    path = f"{APP_NAME}/{sub}/{attempt_id}/{fid}.{ext}"
    put_object(path, data, file.content_type or "application/octet-stream")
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


@api.post("/student/attempt/{attempt_id}/id-card")
async def upload_id_card(attempt_id: str, file: UploadFile = File(...), student=Depends(require_student)):
    a = await db.attempts.find_one({"id": attempt_id, "token_id": student["sub"]})
    if not a:
        raise HTTPException(404, "Attempt not found")
    rec = await _save_upload(file, "id-cards", attempt_id)

    # Run OCR via GPT-4o Vision
    ocr_result = {"name": None, "id_number": None, "raw": None, "verified": False, "match_ratio": 0.0, "required_ratio": 0.75}
    try:
        data, _ = get_object(rec["storage_path"])
        import base64
        b64 = base64.b64encode(data).decode()
        chat = LlmChat(
            api_key=EMERGENT_KEY,
            session_id=f"ocr-{attempt_id}",
            system_message="You are an OCR assistant. Extract student ID card details and return JSON only.",
        ).with_model("openai", "gpt-4o")
        msg = UserMessage(
            text=(
                "Extract the student's full name and ID/roll number from this ID card image. "
                "Return strict JSON: {\"name\": \"...\", \"id_number\": \"...\", \"notes\": \"...\"}. "
                "If not visible, use null."
            ),
            file_contents=[ImageContent(image_base64=b64)],
        )
        import asyncio as _asyncio

        def _ocr_sync():
            return _asyncio.run(_asyncio.wait_for(chat.send_message(msg), timeout=45))

        out = await _asyncio.to_thread(_ocr_sync)
        ocr_result["raw"] = out
        import json
        import re
        import difflib
        m = re.search(r"\{.*\}", out, re.DOTALL)
        if m:
            parsed = json.loads(m.group(0))
            ocr_result["name"] = parsed.get("name")
            ocr_result["id_number"] = parsed.get("id_number")
            # Fuzzy 75%+ match between OCR'd name and the student_name on the invite.
            if ocr_result["name"] and a.get("student_name"):
                def _norm(s: str) -> str:
                    return re.sub(r"[^a-z ]", "", (s or "").lower()).strip()
                ocr_norm = _norm(ocr_result["name"])
                exp_norm = _norm(a["student_name"])
                # Full-string ratio
                full_ratio = difflib.SequenceMatcher(None, ocr_norm, exp_norm).ratio()
                # Also consider token-order-insensitive match (helps when name order differs)
                ocr_sorted = " ".join(sorted(ocr_norm.split()))
                exp_sorted = " ".join(sorted(exp_norm.split()))
                sorted_ratio = difflib.SequenceMatcher(None, ocr_sorted, exp_sorted).ratio()
                ratio = round(max(full_ratio, sorted_ratio), 3)
                ocr_result["match_ratio"] = ratio
                ocr_result["verified"] = ratio >= 0.75
                ocr_result["expected_name"] = a["student_name"]
    except Exception as e:
        logger.error(f"OCR failed: {e}")
        ocr_result["error"] = str(e)

    await db.attempts.update_one(
        {"id": attempt_id},
        {"$set": {"id_card_path": rec["storage_path"], "id_ocr": ocr_result}},
    )
    return {"file": rec, "ocr": ocr_result}


@api.post("/student/attempt/{attempt_id}/env-scan")
async def upload_env_scan(
    attempt_id: str,
    direction: str = Form(...),
    file: UploadFile = File(...),
    student=Depends(require_student),
):
    a = await db.attempts.find_one({"id": attempt_id, "token_id": student["sub"]})
    if not a:
        raise HTTPException(404, "Attempt not found")
    rec = await _save_upload(file, "env-scans", attempt_id)
    entry = {"direction": direction, "storage_path": rec["storage_path"], "at": now_iso()}
    await db.attempts.update_one({"id": attempt_id}, {"$push": {"env_scan_paths": entry}})
    return rec


@api.post("/student/attempt/{attempt_id}/answer")
async def submit_answer(
    background_tasks: BackgroundTasks,
    attempt_id: str,
    question_id: str = Form(...),
    skipped: str = Form("false"),
    duration_seconds: float = Form(0),
    client_transcription: str = Form(""),
    file: Optional[UploadFile] = File(None),
    student=Depends(require_student),
):
    a = await db.attempts.find_one({"id": attempt_id, "token_id": student["sub"]})
    if not a:
        raise HTTPException(404, "Attempt not found")
    q = await db.questions.find_one({"id": question_id}, {"_id": 0})
    if not q:
        raise HTTPException(404, "Question not found")

    skipped_bool = str(skipped).lower() == "true"
    audio_rec = None
    if file and not skipped_bool:
        audio_rec = await _save_upload(file, "answers", attempt_id)

    # Prefer free in-browser Web Speech API transcript (zero-cost, real-time).
    # The Emergent LLM proxy's Whisper endpoint returns auth errors in the
    # current environment, so we deliberately do NOT fall back to server
    # transcription by default — this keeps the admin grading UI free of
    # noisy auth-error stack traces. The evaluator can always play back the
    # audio and transcribe manually if needed. Server-side Whisper is still
    # reachable when ENABLE_SERVER_WHISPER=1 is set in backend/.env.
    client_text = (client_transcription or "").strip()
    enable_whisper = os.environ.get("ENABLE_SERVER_WHISPER", "").lower() in ("1", "true", "yes")
    if client_text:
        initial_transcript = client_text
        initial_status = "done"
        initial_source = "browser"
    elif audio_rec and enable_whisper:
        initial_transcript = "[transcribing…]"
        initial_status = "pending"
        initial_source = "whisper"
    elif audio_rec:
        initial_transcript = "[No live transcript captured by the browser. Please listen to the recorded audio and score manually.]"
        initial_status = "no_transcript"
        initial_source = "audio_only"
    else:
        initial_transcript = ""
        initial_status = "skipped"
        initial_source = "none"

    ans_doc = {
        "id": str(uuid.uuid4()),
        "attempt_id": attempt_id,
        "question_id": question_id,
        "question_text": q["text"],
        "key_concepts": q.get("key_concepts", []),
        "audio_path": audio_rec["storage_path"] if audio_rec else None,
        "transcription": initial_transcript,
        "transcription_status": initial_status,
        "transcription_source": initial_source,
        "skipped": skipped_bool,
        "duration_seconds": duration_seconds,
        "ai_score": None,
        "ai_feedback": None,
        "human_score": None,
        "human_feedback": None,
        "max_score": q.get("max_score", 10),
        "recorded_at": now_iso(),
    }
    await db.answers.insert_one(ans_doc)
    ans_doc.pop("_id", None)

    # Only fall back to server Whisper if the browser didn't transcribe AND
    # the operator has explicitly opted-in via ENABLE_SERVER_WHISPER. The
    # default Emergent LLM proxy's Whisper-1 upstream currently returns an
    # invalid API key and would flood the grading UI with error text — so we
    # skip it silently by default.
    if audio_rec and not client_text and enable_whisper:
        background_tasks.add_task(
            _transcribe_answer_task,
            ans_doc["id"],
            audio_rec["storage_path"],
            audio_rec.get("original_filename") or "answer.webm",
        )

    return ans_doc


async def _transcribe_answer_task(answer_id: str, storage_path: str, original_name: str):
    """Transcribe an answer asynchronously and persist the result."""
    import asyncio as _asyncio

    def _transcribe_sync() -> str:
        try:
            data, _ct = get_object(storage_path)
            buf = io.BytesIO(data)
            ext = original_name.rsplit(".", 1)[-1] if original_name and "." in original_name else "webm"
            buf.name = f"answer.{ext}"
            stt = OpenAISpeechToText(api_key=OPENAI_KEY)
            resp = _asyncio.run(_asyncio.wait_for(
                stt.transcribe(
                    file=buf, model="whisper-1", response_format="text",
                    language="en",
                    prompt="Maritime DNS sponsorship oral exam. Indian English accent. Technical terms.",
                ),
                timeout=45,
            ))
            return resp if isinstance(resp, str) else getattr(resp, "text", str(resp))
        except Exception as e:
            logger.error(f"Transcription failed for {answer_id}: {e}")
            return f"[transcription error: {e}]"

    try:
        text = await _asyncio.to_thread(_transcribe_sync)
        status = "failed" if text.startswith("[transcription error") else "done"
        await db.answers.update_one(
            {"id": answer_id},
            {"$set": {"transcription": text, "transcription_status": status, "transcribed_at": now_iso()}},
        )
    except Exception as e:
        logger.error(f"Transcription task failed for {answer_id}: {e}")
        await db.answers.update_one(
            {"id": answer_id},
            {"$set": {"transcription": f"[transcription error: {e}]", "transcription_status": "failed"}},
        )


@api.post("/student/attempt/{attempt_id}/recording")
async def upload_main_recording(
    attempt_id: str,
    kind: str = Form(...),  # 'webcam' or 'screen'
    file: UploadFile = File(...),
    student=Depends(require_student),
):
    a = await db.attempts.find_one({"id": attempt_id, "token_id": student["sub"]})
    if not a:
        raise HTTPException(404, "Attempt not found")
    rec = await _save_upload(file, f"recordings-{kind}", attempt_id)
    field = "webcam_recording_path" if kind == "webcam" else "screen_recording_path"
    await db.attempts.update_one({"id": attempt_id}, {"$set": {field: rec["storage_path"]}})
    return rec


@api.post("/student/attempt/{attempt_id}/proctoring-event")
async def add_proctoring_event(attempt_id: str, body: ProctoringEventIn, student=Depends(require_student)):
    a = await db.attempts.find_one({"id": attempt_id, "token_id": student["sub"]})
    if not a:
        raise HTTPException(404, "Attempt not found")
    event = {**body.model_dump(), "id": str(uuid.uuid4()), "timestamp": now_iso()}
    await db.attempts.update_one({"id": attempt_id}, {"$push": {"proctoring_flags": event}})
    return event


@api.post("/student/attempt/{attempt_id}/submit")
async def submit_attempt(
    attempt_id: str,
    background_tasks: BackgroundTasks,
    student=Depends(require_student),
):
    a = await db.attempts.find_one({"id": attempt_id, "token_id": student["sub"]})
    if not a:
        raise HTTPException(404, "Attempt not found")

    await db.attempts.update_one(
        {"id": attempt_id},
        {"$set": {
            "status": "grading",
            "submitted_at": now_iso(),
        }},
    )
    # Offload AI grading to a background task so the request returns fast.
    background_tasks.add_task(_grade_attempt_task, attempt_id)
    return await db.attempts.find_one({"id": attempt_id}, {"_id": 0})


async def _grade_attempt_task(attempt_id: str):
    """Background: grade all answers in parallel via thread-pool, then update attempt.
    Always finalizes attempt.status even if individual answers fail/timeout."""
    import asyncio as _asyncio
    ai_total = 0.0
    try:
        # Wait briefly for any in-flight transcriptions to finish (up to 60s).
        for _ in range(60):
            pending = await db.answers.count_documents(
                {"attempt_id": attempt_id, "transcription_status": "pending"}
            )
            if pending == 0:
                break
            await _asyncio.sleep(1)

        answers = await db.answers.find({"attempt_id": attempt_id}, {"_id": 0}).to_list(500)

        def _grade_sync(ans):
            """Runs _grade_answer in a fresh event loop on a worker thread — prevents the
            main event loop from being blocked by any sync HTTP retries inside the LLM client."""
            try:
                return _asyncio.run(_asyncio.wait_for(_grade_answer(ans), timeout=45))
            except Exception as e:
                logger.error(f"Grade sync wrapper failed: {e}")
                return (0.0, f"[grade error: {e}]")

        async def _grade_one(ans):
            t = ans.get("transcription") or ""
            if (
                ans.get("skipped")
                or ans.get("transcription_status") == "no_transcript"
                or not t
                or t.startswith("[transcription error")
                or t.startswith("[No live transcript")
            ):
                return ans["id"], 0.0, "No answer provided / transcription unavailable."
            try:
                score, fb = await _asyncio.to_thread(_grade_sync, ans)
                return ans["id"], score, fb
            except Exception as e:
                return ans["id"], 0.0, f"[grade error: {e}]"

        results = await _asyncio.gather(*[_grade_one(a) for a in answers], return_exceptions=True)
        for r in results:
            if isinstance(r, Exception):
                logger.error(f"Grading task error: {r}")
                continue
            ans_id, score, fb = r
            # ALWAYS write ai_score, even when 0 or error — so human grader can proceed.
            await db.answers.update_one(
                {"id": ans_id},
                {"$set": {"ai_score": float(score), "ai_feedback": fb}},
            )
            ai_total += float(score)
        logger.info(f"AI grading completed for attempt {attempt_id}: {ai_total}")
    except Exception as e:
        logger.error(f"Background grading failed for {attempt_id}: {e}")
    finally:
        # ALWAYS finalize attempt status, regardless of any per-answer failures.
        await db.attempts.update_one(
            {"id": attempt_id},
            {"$set": {
                "status": "submitted",
                "ai_total_score": round(ai_total, 2),
                "ai_graded_at": now_iso(),
            }},
        )


async def _grade_answer(ans: dict) -> tuple[float, str]:
    """Use GPT-5.1 for semantic grading."""
    try:
        chat = LlmChat(
            api_key=EMERGENT_KEY,
            session_id=f"grade-{ans['id']}",
            system_message=(
                "You are a strict but fair maritime examiner grading oral answers. "
                "Score based on keyword density, technical accuracy, and relevance. "
                "Return JSON only: {\"score\": <0.0 to max>, \"feedback\": \"<1-2 sentences>\"}"
            ),
        ).with_model("openai", "gpt-5.1")
        prompt = (
            f"Question: {ans['question_text']}\n"
            f"Key concepts (must cover): {', '.join(ans['key_concepts']) or 'N/A'}\n"
            f"Max score: {ans['max_score']}\n\n"
            f"Student transcription:\n\"\"\"{ans['transcription']}\"\"\"\n\n"
            "Grade strictly. Reward concept coverage and clarity. Penalize irrelevance, hallucination, or silence."
        )
        out = await chat.send_message(UserMessage(text=prompt))
        import json
        import re
        m = re.search(r"\{.*\}", out, re.DOTALL)
        if m:
            parsed = json.loads(m.group(0))
            score = float(parsed.get("score", 0))
            score = max(0.0, min(ans["max_score"], score))
            return score, str(parsed.get("feedback", ""))[:500]
        return 0.0, out[:300]
    except Exception as e:
        logger.error(f"Grading failed: {e}")
        return 0.0, f"[grading error: {e}]"


# ---------- Admin: Attempts / Grading ----------
@api.get("/admin/attempts")
async def list_attempts(test_id: Optional[str] = None, admin=Depends(require_admin)):
    q = {"test_id": test_id} if test_id else {}
    items = await db.attempts.find(q, {"_id": 0}).sort("started_at", -1).to_list(500)
    return items


@api.post("/admin/attempts/bulk-delete")
async def bulk_delete_attempts(body: dict, admin=Depends(require_admin)):
    """Delete multiple attempts and their answers. Body: {ids: [attempt_id, ...]}.
    Also clears the is_used flag on associated tokens so those students can
    re-attempt if the admin decides to re-issue their invites.
    """
    ids = body.get("ids") or []
    if not isinstance(ids, list) or not ids:
        raise HTTPException(400, "ids list required")
    attempts = await db.attempts.find({"id": {"$in": ids}}, {"_id": 0, "id": 1, "token_id": 1}).to_list(1000)
    token_ids = [a["token_id"] for a in attempts if a.get("token_id")]
    ans_res = await db.answers.delete_many({"attempt_id": {"$in": ids}})
    evs_res = await db.env_scan_handoffs.delete_many({"attempt_id": {"$in": ids}})
    att_res = await db.attempts.delete_many({"id": {"$in": ids}})
    if token_ids:
        await db.tokens.update_many(
            {"id": {"$in": token_ids}},
            {"$set": {"is_used": False, "used_at": None}},
        )
    return {
        "deleted_attempts": att_res.deleted_count,
        "deleted_answers": ans_res.deleted_count,
        "deleted_env_scan_handoffs": evs_res.deleted_count,
        "reset_tokens": len(token_ids),
    }


@api.get("/admin/attempts/{attempt_id}")
async def get_attempt_admin(attempt_id: str, admin=Depends(require_admin)):
    a = await db.attempts.find_one({"id": attempt_id}, {"_id": 0})
    if not a:
        raise HTTPException(404, "Not found")
    a["answers"] = await db.answers.find({"attempt_id": attempt_id}, {"_id": 0}).to_list(500)
    a["test"] = await db.tests.find_one({"id": a["test_id"]}, {"_id": 0})
    return a


@api.post("/admin/attempts/{attempt_id}/grade")
async def human_grade(attempt_id: str, body: HumanGradeIn, admin=Depends(require_admin)):
    a = await db.attempts.find_one({"id": attempt_id})
    if not a:
        raise HTTPException(404, "Not found")

    human_total = 0.0
    for ans_id, score in body.scores.items():
        fb = (body.feedback or {}).get(ans_id, "")
        await db.answers.update_one(
            {"id": ans_id}, {"$set": {"human_score": float(score), "human_feedback": fb}}
        )
        human_total += float(score)

    ai_total = a.get("ai_total_score") or 0.0
    final = round(ai_total * 0.4 + human_total * 0.6, 2)
    await db.attempts.update_one(
        {"id": attempt_id},
        {"$set": {
            "human_total_score": round(human_total, 2),
            "final_score": final,
            "status": "graded",
            "graded_at": now_iso(),
            "graded_by": admin["id"],
        }},
    )
    return await db.attempts.find_one({"id": attempt_id}, {"_id": 0})


@api.post("/admin/attempts/{attempt_id}/regrade-ai")
async def regrade_ai(attempt_id: str, background_tasks: BackgroundTasks, admin=Depends(require_admin)):
    a = await db.attempts.find_one({"id": attempt_id})
    if not a:
        raise HTTPException(404, "Not found")
    await db.attempts.update_one({"id": attempt_id}, {"$set": {"status": "grading"}})
    background_tasks.add_task(_grade_attempt_task, attempt_id)
    return {"ok": True, "status": "grading"}


@api.get("/admin/tests/{test_id}/ranksheet")
async def ranksheet(test_id: str, admin=Depends(require_admin)):
    attempts = await db.attempts.find({"test_id": test_id}, {"_id": 0}).to_list(500)
    sev_map = {"low": 1, "medium": 2, "high": 3}
    rows = []
    for a in attempts:
        flags = a.get("proctoring_flags") or []
        sev_score = sum(sev_map.get((f or {}).get("severity", "medium"), 2) for f in flags)
        high_count = sum(1 for f in flags if (f or {}).get("severity") == "high")
        # Integrity: deduct proportional to severity, cap at -20%
        max_possible = a.get("max_possible_score") or 1
        final = a.get("final_score")
        integrity_penalty = min(20.0, sev_score * 1.5)  # percentage points
        integrity_final = None
        if final is not None:
            penalty_pts = (final * integrity_penalty) / 100.0
            integrity_final = round(max(0.0, final - penalty_pts), 2)
        rows.append({
            "attempt_id": a["id"],
            "student_name": a["student_name"],
            "email": a["student_email"],
            "status": a["status"],
            "ai_score": a.get("ai_total_score"),
            "human_score": a.get("human_total_score"),
            "final_score": final,
            "max_possible": max_possible,
            "proctoring_flags_count": len(flags),
            "proctoring_severity_score": sev_score,
            "proctoring_high_count": high_count,
            "integrity_penalty_pct": round(integrity_penalty, 1),
            "integrity_adjusted_score": integrity_final,
            "submitted_at": a.get("submitted_at"),
        })
    rows.sort(
        key=lambda r: (
            r["integrity_adjusted_score"] is not None,
            r["integrity_adjusted_score"] if r["integrity_adjusted_score"] is not None else -1,
        ),
        reverse=True,
    )
    for i, r in enumerate(rows, 1):
        r["rank"] = i if r["integrity_adjusted_score"] is not None else None
    return {"test_id": test_id, "rows": rows}


# ---------- File download ----------
@api.get("/files/{path:path}")
async def download_file(
    path: str,
    auth: Optional[str] = Query(None),
    authorization: Optional[str] = Header(None),
):
    # Accept token via query (for <video src>/<img src>) or Authorization header
    token = None
    if authorization and authorization.startswith("Bearer "):
        token = authorization[7:]
    elif auth:
        token = auth
    if not token:
        raise HTTPException(401, "Missing auth")
    p = decode_token(token)
    # Either admin or student (owner of attempt)
    if p.get("role") not in ("admin", "student"):
        raise HTTPException(403, "Forbidden")
    rec = await db.files.find_one({"storage_path": path, "is_deleted": False}, {"_id": 0})
    if not rec:
        raise HTTPException(404, "File not found")
    if p.get("role") == "student":
        attempt = await db.attempts.find_one({"id": rec["attempt_id"]})
        if not attempt or attempt.get("token_id") != p["sub"]:
            raise HTTPException(403, "Not owner")
    data, ct = get_object(path)
    return Response(content=data, media_type=rec.get("content_type") or ct)


# ---------- Mobile scan handoff (public with short-lived token in URL) ----------
@api.post("/admin/health")
async def admin_health(admin=Depends(require_admin)):
    return {"ok": True, "admin": admin["email"]}


@api.get("/admin/docs/student-instructions")
async def student_instructions(admin=Depends(require_admin)):
    """Downloadable HTML guide admins can share with candidates. Opens in browser;
    browser's built-in Print → Save as PDF works perfectly for distribution."""
    html = STUDENT_INSTRUCTIONS_HTML
    return Response(
        content=html,
        media_type="text/html",
        headers={
            "Content-Disposition": 'attachment; filename="HIMT-Student-Instructions.html"',
        },
    )


@api.get("/admin/docs/admin-manual")
async def admin_manual(admin=Depends(require_admin)):
    """Downloadable HTML manual covering every admin + evaluator screen. Same
    Print → Save as PDF workflow as the student guide."""
    return Response(
        content=ADMIN_MANUAL_HTML,
        media_type="text/html",
        headers={
            "Content-Disposition": 'attachment; filename="HIMT-Admin-Manual.html"',
        },
    )


# ---------- Mobile QR Handoff (360° room sweep via phone) ----------
@api.post("/student/attempt/{attempt_id}/env-scan-handoff")
async def create_env_scan_handoff(attempt_id: str, student=Depends(require_student)):
    a = await db.attempts.find_one({"id": attempt_id, "token_id": student["sub"]})
    if not a:
        raise HTTPException(404, "Attempt not found")
    token = str(uuid.uuid4())
    await db.env_scan_handoffs.insert_one({
        "id": token,
        "attempt_id": attempt_id,
        "created_at": now_iso(),
        "consumed_at": None,
        "video_path": None,
    })
    return {"handoff_token": token}


@api.get("/student/attempt/{attempt_id}/env-scan-status")
async def env_scan_status(attempt_id: str, student=Depends(require_student)):
    a = await db.attempts.find_one({"id": attempt_id, "token_id": student["sub"]}, {"_id": 0})
    if not a:
        raise HTTPException(404, "Attempt not found")
    return {
        "received": bool(a.get("env_scan_video_path")),
        "video_path": a.get("env_scan_video_path"),
    }


@api.get("/public/env-scan/{handoff_token}")
async def public_get_handoff(handoff_token: str):
    """Unauthenticated — accessed from the student's phone via QR. Returns minimal context."""
    h = await db.env_scan_handoffs.find_one({"id": handoff_token}, {"_id": 0})
    if not h:
        raise HTTPException(404, "Invalid or expired link")
    if h.get("consumed_at"):
        return {"status": "consumed"}
    a = await db.attempts.find_one({"id": h["attempt_id"]}, {"_id": 0})
    return {
        "status": "pending",
        "student_name": (a or {}).get("student_name"),
        "record_seconds": 10,
    }


@api.post("/public/env-scan/{handoff_token}/upload")
async def public_env_scan_upload(handoff_token: str, file: UploadFile = File(...)):
    """Unauthenticated — the phone uploads the 10-second 360° video here."""
    h = await db.env_scan_handoffs.find_one({"id": handoff_token})
    if not h:
        raise HTTPException(404, "Invalid or expired link")
    if h.get("consumed_at"):
        raise HTTPException(400, "Link already used")

    attempt_id = h["attempt_id"]
    rec = await _save_upload(file, "env_scan_videos", attempt_id)

    await db.env_scan_handoffs.update_one(
        {"id": handoff_token},
        {"$set": {"consumed_at": now_iso(), "video_path": rec["storage_path"]}},
    )
    await db.attempts.update_one(
        {"id": attempt_id},
        {"$set": {"env_scan_video_path": rec["storage_path"], "env_scan_mode": "mobile"}},
    )
    return {"ok": True}


@api.get("/")
async def root():
    return {"service": "HIMT Assessment API", "status": "ok"}


async def _build_live_progress(test_id: str) -> dict:
    """Shared live-progress payload used by REST and WebSocket."""
    attempts = await db.attempts.find(
        {"test_id": test_id, "status": {"$in": ["in_progress", "grading", "submitted"]}},
        {"_id": 0},
    ).sort("started_at", -1).to_list(500)
    now = datetime.now(timezone.utc)
    rows = []
    for a in attempts:
        started = a.get("started_at")
        last = a.get("last_activity_at") or started
        answered = await db.answers.count_documents({"attempt_id": a["id"]})
        try:
            started_dt = datetime.fromisoformat(started.replace("Z", "+00:00")) if started else None
            last_dt = datetime.fromisoformat(last.replace("Z", "+00:00")) if last else None
        except Exception:
            started_dt = last_dt = None
        elapsed = int((now - started_dt).total_seconds()) if started_dt else 0
        seconds_since_activity = int((now - last_dt).total_seconds()) if last_dt else 0
        rows.append({
            "attempt_id": a["id"],
            "student_name": a.get("student_name"),
            "email": a.get("student_email"),
            "batch": a.get("batch"),
            "status": a.get("status"),
            "current_question_index": a.get("current_question_index", 0),
            "total_questions": len(a.get("question_ids", [])),
            "answered_count": answered,
            "elapsed_seconds": elapsed,
            "seconds_since_activity": seconds_since_activity,
            "proctoring_flags_count": len(a.get("proctoring_flags") or []),
            "id_verified": (a.get("id_ocr") or {}).get("verified", False),
            "started_at": started,
            "last_activity_at": last,
        })
    return {
        "test_id": test_id,
        "active_count": sum(1 for r in rows if r["status"] == "in_progress"),
        "grading_count": sum(1 for r in rows if r["status"] == "grading"),
        "submitted_count": sum(1 for r in rows if r["status"] == "submitted"),
        "rows": rows,
        "server_time": now_iso(),
    }


@app.websocket("/api/ws/admin/live-progress/{test_id}")
async def ws_live_progress(websocket: WebSocket, test_id: str, token: str = Query(...)):
    """Admin WebSocket that pushes live-progress every 2.5s. Auth via ?token=<admin_jwt>."""
    try:
        p = decode_token(token)
        if p.get("role") != "admin":
            await websocket.close(code=4403)
            return
        admin = await db.admins.find_one({"id": p["sub"]})
        if not admin:
            await websocket.close(code=4401)
            return
    except HTTPException:
        await websocket.close(code=4401)
        return

    await websocket.accept()
    import asyncio as _asyncio
    try:
        while True:
            payload = await _build_live_progress(test_id)
            await websocket.send_json(payload)
            await _asyncio.sleep(2.5)
    except WebSocketDisconnect:
        return
    except Exception as e:
        # Normal client-initiated close (1005/1006) — not an error worth logging.
        if "1005" in str(e) or "1006" in str(e):
            return
        logger.error(f"WS live-progress error: {e}")
        try:
            await websocket.close()
        except Exception:
            pass


app.include_router(api)
app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get("CORS_ORIGINS", "*").split(","),
    allow_methods=["*"],
    allow_headers=["*"],
)
