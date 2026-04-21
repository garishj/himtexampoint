"""HIMT — Secure Oral Assessment Platform backend (FastAPI entrypoint).

Thin app-assembler: all route handlers live under /routers/*.py; shared
state/deps live in core.py; Pydantic models in models.py; grading/STT
background tasks in grading.py. This file only:

  1. Creates the FastAPI app + the main /api APIRouter.
  2. Wires startup/shutdown (admin seeding, indexes, legacy migrations).
  3. Mounts all sub-routers + WebSocket endpoints + CORS middleware.
"""
import os
import uuid

from fastapi import APIRouter, FastAPI
from starlette.middleware.cors import CORSMiddleware

from core import (
    db, client, logger,
    ADMIN_SEED_EMAIL, ADMIN_SEED_PASSWORD,
    now_iso, hash_pwd,
)
from storage import init_storage
from routers.admin_routes import router as admin_router
from routers.student_routes import router as student_router
from routers.public_routes import router as public_router
from routers.websockets import register_websockets


app = FastAPI(title="HIMT Assessment API")
api = APIRouter(prefix="/api")


# ---------- Startup: seed admin, init storage, migrations ----------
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

    # Hot-path indexes for 200+ concurrent students. Every one of these is
    # queried 100s of times per minute during a live exam — without them
    # MongoDB does full collection scans and falls over around ~30 students.
    await db.answers.create_index("id", unique=True)              # admin grading lookups
    await db.answers.create_index("attempt_id")                    # grading + admin attempt view (MOST hit)
    await db.attempts.create_index("test_id")                      # admin list + ranksheet + live-progress
    await db.attempts.create_index([("test_id", 1), ("status", 1)])  # live monitor filter
    await db.attempts.create_index("started_at")                   # sort-by-newest in admin list
    await db.tokens.create_index("test_id")                        # list invites per test
    await db.tokens.create_index("id")                             # delete_invite, bulk-delete
    await db.questions.create_index("test_id")                     # legacy + admin question list
    await db.questions.create_index("bank_id")                     # bank-scoped question queries
    await db.env_scan_handoffs.create_index("attempt_id")          # phone upload → attempt lookup
    await db.files.create_index("storage_path")                    # /api/files/{path} auth
    await db.files.create_index("id")                              # file metadata fetch
    await db.files.create_index("attempt_id")                      # per-attempt file cleanup
    logger.info("Hot-path indexes verified.")

    # De-duplicate existing duplicate attempts (same token_id) — keep the most
    # complete one (graded > submitted > grading > in_progress).
    rank_order = {"graded": 4, "submitted": 3, "grading": 2, "in_progress": 1}
    pipeline = [{"$group": {"_id": "$token_id", "ids": {"$push": "$id"}, "count": {"$sum": 1}}}, {"$match": {"count": {"$gt": 1}}}]
    async for group in db.attempts.aggregate(pipeline):
        docs = await db.attempts.find({"id": {"$in": group["ids"]}}, {"_id": 0}).to_list(100)
        docs.sort(key=lambda d: (rank_order.get(d.get("status"), 0), d.get("started_at") or ""), reverse=True)
        keep = docs[0]["id"]
        drop = [d["id"] for d in docs[1:]]
        if drop:
            await db.attempts.delete_many({"id": {"$in": drop}})
            await db.answers.delete_many({"attempt_id": {"$in": drop}})
            logger.info(f"Deduped attempts for token {group['_id']}: kept {keep}, removed {len(drop)}")

    try:
        await db.attempts.create_index("token_id", unique=True)
    except Exception as e:
        logger.warning(f"attempts.token_id unique index not created: {e}")

    # One-shot migration: questions without bank_id → create a default bank per test.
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


# ---------- Route registration ----------
# All sub-routers mount under /api/*. Keeping this grouping stable preserves
# every existing public URL the frontend and tests already rely on.
api.include_router(admin_router)
api.include_router(student_router)
api.include_router(public_router)
app.include_router(api)

# WebSockets need to be registered on the app directly (not via APIRouter
# prefix) — the helper does this for us.
register_websockets(app)

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get("CORS_ORIGINS", "*").split(","),
    allow_methods=["*"],
    allow_headers=["*"],
)
