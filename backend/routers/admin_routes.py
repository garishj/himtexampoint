"""Admin-only endpoints: login, tests, question banks, invites, attempts, grading, docs."""
import csv
import io as _io
import os
import uuid
from datetime import datetime, timezone, timedelta
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Query, Request, Response, UploadFile
from fastapi.responses import RedirectResponse

from core import db, now_iso, hash_pwd, check_pwd, make_token, require_admin
from storage import get_storage_health, get_async
from models import (
    AdminLoginIn, TestIn, TestPatchIn, QuestionBankIn, QuestionIn, InviteIn, HumanGradeIn,
    DisqualifyIn,
)
from grading import grade_attempt_task, build_live_progress
from student_instructions import STUDENT_INSTRUCTIONS_HTML
from admin_manual import ADMIN_MANUAL_HTML

router = APIRouter()


# ---------- Admin Auth ----------
@router.post("/admin/login")
async def admin_login(body: AdminLoginIn):
    admin = await db.admins.find_one({"email": body.email.lower()})
    if not admin or not check_pwd(body.password, admin["password_hash"]):
        raise HTTPException(401, "Invalid credentials")
    token = make_token({"sub": admin["id"], "role": "admin", "email": admin["email"]}, hours=24)
    return {
        "token": token,
        "admin": {"id": admin["id"], "email": admin["email"], "name": admin["name"]},
    }


@router.get("/admin/me")
async def admin_me(admin=Depends(require_admin)):
    return admin


# ---------- Tests ----------
@router.post("/admin/tests")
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


@router.get("/admin/tests")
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


@router.get("/admin/tests/{test_id}")
async def get_test(test_id: str, admin=Depends(require_admin)):
    t = await db.tests.find_one({"id": test_id}, {"_id": 0})
    if not t:
        raise HTTPException(404, "Test not found")
    return t


@router.patch("/admin/tests/{test_id}")
async def update_test(test_id: str, body: TestPatchIn, admin=Depends(require_admin)):
    """True PATCH: only updates fields the client explicitly sent. Missing
    fields (e.g. `proctoring_config`) are preserved, not re-defaulted."""
    updates = body.model_dump(exclude_unset=True)
    if not updates:
        # Nothing to change — return current doc as-is
        t = await db.tests.find_one({"id": test_id}, {"_id": 0})
        if not t:
            raise HTTPException(404, "Test not found")
        return t
    res = await db.tests.update_one({"id": test_id}, {"$set": updates})
    if res.matched_count == 0:
        raise HTTPException(404, "Test not found")
    return await db.tests.find_one({"id": test_id}, {"_id": 0})


@router.delete("/admin/tests/{test_id}")
async def delete_test(test_id: str, admin=Depends(require_admin)):
    await db.tests.delete_one({"id": test_id})
    await db.questions.delete_many({"test_id": test_id})
    return {"ok": True}


# ---------- Question Banks ----------
@router.post("/admin/question-banks")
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


@router.get("/admin/question-banks")
async def list_banks(admin=Depends(require_admin)):
    banks = await db.question_banks.find({}, {"_id": 0}).sort("created_at", -1).to_list(500)
    for b in banks:
        b["question_count"] = await db.questions.count_documents({"bank_id": b["id"]})
    return banks


@router.get("/admin/question-banks/{bank_id}")
async def get_bank(bank_id: str, admin=Depends(require_admin)):
    b = await db.question_banks.find_one({"id": bank_id}, {"_id": 0})
    if not b:
        raise HTTPException(404, "Bank not found")
    b["question_count"] = await db.questions.count_documents({"bank_id": bank_id})
    return b


@router.patch("/admin/question-banks/{bank_id}")
async def update_bank(bank_id: str, body: QuestionBankIn, admin=Depends(require_admin)):
    res = await db.question_banks.update_one({"id": bank_id}, {"$set": body.model_dump()})
    if res.matched_count == 0:
        raise HTTPException(404, "Bank not found")
    return await db.question_banks.find_one({"id": bank_id}, {"_id": 0})


@router.delete("/admin/question-banks/{bank_id}")
async def delete_bank(bank_id: str, admin=Depends(require_admin)):
    in_use = await db.tests.count_documents({"question_selections.bank_id": bank_id})
    if in_use:
        raise HTTPException(400, f"Bank is referenced by {in_use} test(s). Remove selections first.")
    await db.question_banks.delete_one({"id": bank_id})
    await db.questions.delete_many({"bank_id": bank_id})
    return {"ok": True}


@router.get("/admin/question-banks/{bank_id}/questions")
async def list_bank_questions(bank_id: str, admin=Depends(require_admin)):
    return await db.questions.find({"bank_id": bank_id}, {"_id": 0}).sort("created_at", 1).to_list(2000)


@router.post("/admin/question-banks/{bank_id}/questions")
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


@router.post("/admin/question-banks/{bank_id}/questions/bulk")
async def bulk_upload_bank_questions(bank_id: str, file: UploadFile = File(...), admin=Depends(require_admin)):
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
@router.post("/admin/tests/{test_id}/questions")
async def add_question(test_id: str, body: QuestionIn, admin=Depends(require_admin)):
    t = await db.tests.find_one({"id": test_id})
    if not t:
        raise HTTPException(404, "Test not found")
    doc = {"id": str(uuid.uuid4()), "test_id": test_id, "created_at": now_iso(), **body.model_dump()}
    await db.questions.insert_one(doc)
    doc.pop("_id", None)
    return doc


@router.get("/admin/tests/{test_id}/questions")
async def list_questions(test_id: str, admin=Depends(require_admin)):
    return await db.questions.find({"test_id": test_id}, {"_id": 0}).to_list(500)


@router.patch("/admin/questions/{qid}")
async def update_question(qid: str, body: QuestionIn, admin=Depends(require_admin)):
    await db.questions.update_one({"id": qid}, {"$set": body.model_dump()})
    return await db.questions.find_one({"id": qid}, {"_id": 0})


@router.delete("/admin/questions/{qid}")
async def delete_question(qid: str, admin=Depends(require_admin)):
    await db.questions.delete_one({"id": qid})
    return {"ok": True}


@router.post("/admin/tests/{test_id}/questions/bulk")
async def bulk_upload_questions(test_id: str, file: UploadFile = File(...), admin=Depends(require_admin)):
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


@router.get("/admin/questions/sample-csv")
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


# ---------- Invites ----------
@router.post("/admin/tests/{test_id}/invite")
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


@router.get("/admin/tests/{test_id}/invites")
async def list_invites(test_id: str, admin=Depends(require_admin)):
    return await db.tokens.find({"test_id": test_id}, {"_id": 0}).sort("created_at", -1).to_list(500)


@router.post("/admin/invites/bulk-delete")
async def bulk_delete_invites(body: dict, admin=Depends(require_admin)):
    ids = body.get("ids") or []
    if not isinstance(ids, list) or not ids:
        raise HTTPException(400, "ids list required")
    res = await db.tokens.delete_many({"id": {"$in": ids}})
    await db.attempts.delete_many({
        "token_id": {"$in": ids},
        "status": {"$in": ["in_progress", "grading"]},
    })
    return {"deleted": res.deleted_count}


@router.delete("/admin/invites/{invite_id}")
async def delete_invite(invite_id: str, admin=Depends(require_admin)):
    res = await db.tokens.delete_one({"id": invite_id})
    await db.attempts.delete_many({
        "token_id": invite_id,
        "status": {"$in": ["in_progress", "grading"]},
    })
    if res.deleted_count == 0:
        raise HTTPException(404, "Invite not found")
    return {"ok": True}


@router.post("/admin/tests/{test_id}/invites/bulk")
async def bulk_upload_invites(test_id: str, file: UploadFile = File(...), admin=Depends(require_admin)):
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


@router.get("/admin/batches")
async def list_all_batches(admin=Depends(require_admin)):
    """Global batch registry — distinct batch labels discovered across
    every test's `batches` array + every historical invite's `batch`
    field. Powers the Invites-panel dropdown so admins see the full set
    of batches they've ever used and can reuse them on new tests without
    retyping. Filters out null/empty."""
    by_test = await db.tests.distinct("batches")
    by_invite = await db.tokens.distinct("batch")
    merged = sorted({(b or "").strip() for b in (by_test + by_invite) if (b or "").strip()})
    return {"batches": merged}


@router.get("/admin/invites/sample-csv")
async def sample_invites_csv(
    test_id: Optional[str] = Query(None),
    admin=Depends(require_admin),
):
    """Student-invite CSV template. When `test_id` is provided, the sample
    rows use the test's actual configured batches so admins get a real,
    usable template — no more renaming placeholder `DNS-2026-A` strings by
    hand. Falls back to generic placeholders when the test has no batches
    assigned or when no `test_id` is supplied."""
    batches = []
    if test_id:
        t = await db.tests.find_one({"id": test_id}, {"_id": 0, "batches": 1})
        if t:
            batches = [b for b in (t.get("batches") or []) if b]

    header = "student_name,email,batch\n"
    if batches:
        rows = []
        # Generate up to 6 sample rows, cycling through the test's batches
        # so admins see how to distribute candidates across multiple batches.
        sample_people = [
            ("Arjun Sharma", "arjun.sharma@college.edu"),
            ("Priya Nair", "priya.nair@college.edu"),
            ("Rahul Verma", "rahul.verma@college.edu"),
            ("Anita Rao", "anita.rao@college.edu"),
            ("Vikram Iyer", "vikram.iyer@college.edu"),
            ("Meera Menon", "meera.menon@college.edu"),
        ]
        for i, (name, email) in enumerate(sample_people):
            batch = batches[i % len(batches)]
            rows.append(f"{name},{email},{batch}")
        content = header + "\n".join(rows) + "\n"
    else:
        content = header + (
            "Arjun Sharma,arjun.sharma@college.edu,DNS-2026-A\n"
            "Priya Nair,priya.nair@college.edu,DNS-2026-A\n"
            "Rahul Verma,rahul.verma@college.edu,DNS-2026-B\n"
        )
    return Response(
        content=content,
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=himt_students_sample.csv"},
    )


@router.get("/admin/tests/{test_id}/invites/export-csv")
async def export_invites_csv(test_id: str, request_host: Optional[str] = Query(None), admin=Depends(require_admin)):
    t = await db.tests.find_one({"id": test_id}, {"_id": 0})
    if not t:
        raise HTTPException(404, "Test not found")
    invites = await db.tokens.find({"test_id": test_id}, {"_id": 0}).sort("created_at", -1).to_list(2000)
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
@router.get("/admin/tests/{test_id}/live-progress")
async def test_live_progress(test_id: str, admin=Depends(require_admin)):
    return await build_live_progress(test_id)


# ---------- Attempts + Grading ----------
@router.get("/admin/attempts")
async def list_attempts(test_id: Optional[str] = None, admin=Depends(require_admin)):
    q = {"test_id": test_id} if test_id else {}
    items = await db.attempts.find(q, {"_id": 0}).sort("started_at", -1).to_list(500)
    return items


@router.post("/admin/attempts/bulk-delete")
async def bulk_delete_attempts(body: dict, admin=Depends(require_admin)):
    """Delete multiple attempts and their answers, and reset associated invite tokens
    so those students can re-attempt if the admin re-issues the invite."""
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


@router.get("/admin/attempts/{attempt_id}")
async def get_attempt_admin(attempt_id: str, admin=Depends(require_admin)):
    a = await db.attempts.find_one({"id": attempt_id}, {"_id": 0})
    if not a:
        raise HTTPException(404, "Not found")
    a["answers"] = await db.answers.find({"attempt_id": attempt_id}, {"_id": 0}).to_list(500)
    a["test"] = await db.tests.find_one({"id": a["test_id"]}, {"_id": 0})
    return a


@router.post("/admin/attempts/{attempt_id}/grade")
async def human_grade(attempt_id: str, body: HumanGradeIn, admin=Depends(require_admin)):
    a = await db.attempts.find_one({"id": attempt_id})
    if not a:
        raise HTTPException(404, "Not found")

    # Apply AI-score overrides FIRST (if the admin corrected any), so the
    # recomputed ai_total_score below reflects the new values before we
    # combine AI + Human into final_score.
    if body.ai_scores:
        for ans_id, score in body.ai_scores.items():
            update = {"ai_score": float(score), "ai_score_overridden": True, "ai_score_overridden_by": admin.get("email")}
            if body.ai_feedback and ans_id in body.ai_feedback:
                update["ai_feedback"] = body.ai_feedback[ans_id]
            await db.answers.update_one({"id": ans_id}, {"$set": update})

    human_total = 0.0
    for ans_id, score in body.scores.items():
        fb = (body.feedback or {}).get(ans_id, "")
        await db.answers.update_one(
            {"id": ans_id}, {"$set": {"human_score": float(score), "human_feedback": fb}}
        )
        human_total += float(score)

    # Recompute ai_total_score from persisted answer documents so overrides
    # are reflected accurately (summing ans.ai_score across the attempt).
    answers = await db.answers.find({"attempt_id": attempt_id}, {"_id": 0, "ai_score": 1}).to_list(500)
    ai_total = sum(float(x.get("ai_score") or 0) for x in answers)
    final = round(ai_total * 0.4 + human_total * 0.6, 2)
    await db.attempts.update_one(
        {"id": attempt_id},
        {"$set": {
            "ai_total_score": round(ai_total, 2),
            "human_total_score": round(human_total, 2),
            "final_score": final,
            "status": "graded",
            "graded_at": now_iso(),
            "graded_by": admin["id"],
        }},
    )
    return await db.attempts.find_one({"id": attempt_id}, {"_id": 0})


@router.get("/admin/attempts/{attempt_id}/download/{kind}")
async def download_recording(attempt_id: str, kind: str, admin=Depends(require_admin)):
    """Download a candidate's recording with a candidate-named filename.
    `kind` ∈ { webcam | screen | env_scan | id_card }. Returns the file
    bytes with a `Content-Disposition: attachment; filename="Kirtan S Vakil_Webcam.webm"`
    header so admins can archive per-candidate artifacts in one click."""
    a = await db.attempts.find_one({"id": attempt_id}, {"_id": 0})
    if not a:
        raise HTTPException(404, "Attempt not found")
    path_map = {
        "webcam": a.get("webcam_recording_path"),
        "screen": a.get("screen_recording_path"),
        "env_scan": a.get("env_scan_video_path"),
        "id_card": a.get("id_card_path"),
    }
    path = path_map.get(kind)
    if not path:
        raise HTTPException(404, f"No {kind} recording available for this attempt")
    data, ct = await get_async(db, path)
    ext_map = {"webcam": "webm", "screen": "webm", "env_scan": "webm", "id_card": "jpg"}
    ext = path.rsplit(".", 1)[-1].lower() if "." in path.rsplit("/", 1)[-1] else ext_map.get(kind, "bin")
    # Safe filename from the candidate name — strip characters that break
    # Content-Disposition on Windows / macOS file systems.
    import re as _re
    name = _re.sub(r"[^A-Za-z0-9 _.-]", "", a.get("student_name") or "candidate").strip() or "candidate"
    label = {"webcam": "Webcam", "screen": "Screen", "env_scan": "360_Room_Scan", "id_card": "ID_Card"}.get(kind, kind.title())
    filename = f"{name}_{label}.{ext}"
    return Response(
        content=data,
        media_type=ct,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "private, no-cache",
        },
    )


@router.post("/admin/attempts/{attempt_id}/regrade-ai")
async def regrade_ai(attempt_id: str, background_tasks: BackgroundTasks, admin=Depends(require_admin)):
    a = await db.attempts.find_one({"id": attempt_id})
    if not a:
        raise HTTPException(404, "Not found")
    await db.attempts.update_one({"id": attempt_id}, {"$set": {"status": "grading"}})
    background_tasks.add_task(grade_attempt_task, attempt_id)
    return {"ok": True, "status": "grading"}


@router.post("/admin/attempts/{attempt_id}/disqualify")
async def disqualify_attempt(attempt_id: str, body: DisqualifyIn, admin=Depends(require_admin)):
    """Mark a candidate as disqualified (cheating detected during review).
    DQ attempts are forced to the bottom of the ranksheet with a red DQ badge.
    Existing scores are preserved — admin can reinstate later if needed."""
    res = await db.attempts.update_one(
        {"id": attempt_id},
        {"$set": {
            "disqualified": True,
            "disqualified_at": now_iso(),
            "disqualified_by": admin["id"],
            "disqualified_by_email": admin.get("email"),
            "disqualified_reason": body.reason.strip(),
        }},
    )
    if res.matched_count == 0:
        raise HTTPException(404, "Not found")
    return await db.attempts.find_one({"id": attempt_id}, {"_id": 0})


@router.post("/admin/attempts/{attempt_id}/reinstate")
async def reinstate_attempt(attempt_id: str, admin=Depends(require_admin)):
    """Undo disqualification. Clears all DQ fields so the candidate is
    re-ranked normally on the next ranksheet refresh."""
    res = await db.attempts.update_one(
        {"id": attempt_id},
        {"$unset": {
            "disqualified": "",
            "disqualified_at": "",
            "disqualified_by": "",
            "disqualified_by_email": "",
            "disqualified_reason": "",
        }},
    )
    if res.matched_count == 0:
        raise HTTPException(404, "Not found")
    return await db.attempts.find_one({"id": attempt_id}, {"_id": 0})


@router.get("/admin/tests/{test_id}/ranksheet")
async def ranksheet(test_id: str, batch: Optional[str] = None, admin=Depends(require_admin)):
    q = {"test_id": test_id}
    if batch:
        q["batch"] = batch
    attempts = await db.attempts.find(q, {"_id": 0}).to_list(500)
    sev_map = {"low": 1, "medium": 2, "high": 3}
    rows = []
    for a in attempts:
        flags = a.get("proctoring_flags") or []
        sev_score = sum(sev_map.get((f or {}).get("severity", "medium"), 2) for f in flags)
        high_count = sum(1 for f in flags if (f or {}).get("severity") == "high")
        max_possible = a.get("max_possible_score") or 1
        final = a.get("final_score")
        ai_score = a.get("ai_total_score")
        human_score = a.get("human_total_score")
        # Use final_score when both AI+Human exist; fall back to ai_total_score
        # so candidates can be ranked as soon as AI grading completes.
        effective = final if final is not None else ai_score
        integrity_penalty = min(20.0, sev_score * 1.5)
        integrity_final = None
        if effective is not None:
            penalty_pts = (effective * integrity_penalty) / 100.0
            integrity_final = round(max(0.0, effective - penalty_pts), 2)
        dq = bool(a.get("disqualified"))
        rows.append({
            "attempt_id": a["id"],
            "student_name": a["student_name"],
            "email": a["student_email"],
            "batch": a.get("batch"),
            "status": a["status"],
            "ai_score": ai_score,
            "human_score": human_score,
            "final_score": final,
            "effective_score": effective,   # AI only OR combined final
            "max_possible": max_possible,
            "proctoring_flags_count": len(flags),
            "proctoring_severity_score": sev_score,
            "proctoring_high_count": high_count,
            "integrity_penalty_pct": round(integrity_penalty, 1),
            "integrity_adjusted_score": integrity_final,
            "submitted_at": a.get("submitted_at"),
            "disqualified": dq,
            "disqualified_reason": a.get("disqualified_reason") if dq else None,
            "disqualified_at": a.get("disqualified_at") if dq else None,
            "disqualified_by_email": a.get("disqualified_by_email") if dq else None,
        })
    # Sort: NON-DQ first, ranked by integrity-adjusted score desc;
    # DQ rows always at the bottom (stable order among themselves by name).
    def sort_key(r):
        dq_rank = 1 if r["disqualified"] else 0  # 0 first, 1 last
        scored = 0 if r["integrity_adjusted_score"] is None else 1
        score = r["integrity_adjusted_score"] if r["integrity_adjusted_score"] is not None else -1
        return (dq_rank, -scored, -score, (r["student_name"] or "").lower())
    rows.sort(key=sort_key)
    rank_counter = 0
    for r in rows:
        if r["disqualified"] or r["integrity_adjusted_score"] is None:
            r["rank"] = None
        else:
            rank_counter += 1
            r["rank"] = rank_counter
    # Tell the frontend whether human grading is complete for any row
    has_human = any(r["human_score"] is not None for r in rows)
    return {"test_id": test_id, "batch": batch, "rows": rows, "has_human_scores": has_human}


def _ranksheet_rows_sync(rows):
    """Flatten rank-sheet rows into an export-friendly list of dicts
    (shared by xlsx + pdf exports). Safe to call from sync code — caller
    must first await `ranksheet(...)` to build the rows."""
    out = []
    for r in rows:
        out.append({
            "Rank": "DQ" if r.get("disqualified") else (f"#{r['rank']}" if r.get("rank") else "—"),
            "Candidate": r.get("student_name") or "",
            "Email": r.get("email") or "",
            "Batch": r.get("batch") or "",
            "AI Score": r.get("ai_score") if r.get("ai_score") is not None else "",
            "Human Score": r.get("human_score") if r.get("human_score") is not None else "",
            "Final": r.get("final_score") if r.get("final_score") is not None else "",
            "Max": r.get("max_possible") or "",
            "Severity": r.get("proctoring_severity_score") or 0,
            "High Flags": r.get("proctoring_high_count") or 0,
            "Penalty %": r.get("integrity_penalty_pct") or 0,
            "Adjusted": r.get("integrity_adjusted_score") if r.get("integrity_adjusted_score") is not None else "",
            "Status": "DISQUALIFIED" if r.get("disqualified") else (r.get("status") or ""),
            "DQ Reason": r.get("disqualified_reason") or "",
        })
    return out


@router.get("/admin/tests/{test_id}/ranksheet/export.xlsx")
async def ranksheet_export_xlsx(test_id: str, batch: Optional[str] = None, admin=Depends(require_admin)):
    """Excel export (openpyxl) — optional `batch` query for batch-wise report."""
    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment
    from openpyxl.utils import get_column_letter

    t = await db.tests.find_one({"id": test_id}, {"_id": 0})
    if not t:
        raise HTTPException(404, "Test not found")
    sheet_data = await ranksheet(test_id, batch=batch, admin=admin)
    flat = _ranksheet_rows_sync(sheet_data["rows"])

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = (batch or "All")[:30] or "Ranksheet"

    # Title rows
    ws.cell(row=1, column=1, value="HIMT — DNS Eligibility Rank Sheet").font = Font(size=14, bold=True, color="0A2540")
    ws.cell(row=2, column=1, value=f"Test: {t.get('title', '')}").font = Font(size=11, bold=True)
    ws.cell(row=3, column=1, value=f"Batch: {batch or 'All batches'}  •  Exported: {now_iso()}").font = Font(size=10, color="64748B")

    headers = list(flat[0].keys()) if flat else [
        "Rank", "Candidate", "Email", "Batch", "AI Score", "Human Score",
        "Final", "Max", "Severity", "High Flags", "Penalty %", "Adjusted",
        "Status", "DQ Reason",
    ]
    header_fill = PatternFill("solid", fgColor="0A2540")
    header_font = Font(color="FFFFFF", bold=True)
    for col_idx, h in enumerate(headers, start=1):
        c = ws.cell(row=5, column=col_idx, value=h)
        c.fill = header_fill
        c.font = header_font
        c.alignment = Alignment(horizontal="left", vertical="center")

    dq_fill = PatternFill("solid", fgColor="FEE2E2")
    for r_idx, row in enumerate(flat, start=6):
        is_dq = row["Status"] == "DISQUALIFIED"
        for c_idx, h in enumerate(headers, start=1):
            c = ws.cell(row=r_idx, column=c_idx, value=row[h])
            if is_dq:
                c.fill = dq_fill
                c.font = Font(color="991B1B", bold=(h == "Rank" or h == "Status"))

    # Auto-size columns (naive)
    widths = {
        "Rank": 8, "Candidate": 28, "Email": 30, "Batch": 14,
        "AI Score": 10, "Human Score": 12, "Final": 10, "Max": 8,
        "Severity": 10, "High Flags": 10, "Penalty %": 10, "Adjusted": 10,
        "Status": 16, "DQ Reason": 40,
    }
    for col_idx, h in enumerate(headers, start=1):
        ws.column_dimensions[get_column_letter(col_idx)].width = widths.get(h, 14)
    ws.freeze_panes = "A6"

    buf = _io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    safe_title = "".join(c if c.isalnum() else "_" for c in t.get("title", "test"))[:40]
    safe_batch = "".join(c if c.isalnum() else "_" for c in (batch or "all"))[:20]
    return Response(
        content=buf.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="himt_ranksheet_{safe_title}_{safe_batch}.xlsx"'},
    )


@router.get("/admin/tests/{test_id}/ranksheet/export.pdf")
async def ranksheet_export_pdf(test_id: str, batch: Optional[str] = None, admin=Depends(require_admin)):
    """Printable HTML ranksheet — served with Content-Disposition so the
    admin can Save → Print → Save as PDF in any browser. This mirrors the
    existing admin-manual + student-instructions download pattern and
    avoids pulling in heavy PDF dependencies on the server."""
    t = await db.tests.find_one({"id": test_id}, {"_id": 0})
    if not t:
        raise HTTPException(404, "Test not found")
    sheet_data = await ranksheet(test_id, batch=batch, admin=admin)
    flat = _ranksheet_rows_sync(sheet_data["rows"])

    rows_html = []
    for r in flat:
        is_dq = r["Status"] == "DISQUALIFIED"
        cls = "dq" if is_dq else ""
        cells = "".join(f"<td>{(v if v != '' else '—')}</td>" for v in r.values())
        rows_html.append(f'<tr class="{cls}">{cells}</tr>')

    safe_title = "".join(c if c.isalnum() else "_" for c in t.get("title", "test"))[:40]
    safe_batch = "".join(c if c.isalnum() else "_" for c in (batch or "all"))[:20]
    html = f"""<!doctype html>
<html><head><meta charset="utf-8"><title>HIMT Ranksheet — {t.get('title','')} — {batch or 'All'}</title>
<style>
  @page {{ size: A3 landscape; margin: 12mm; }}
  body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Arial, sans-serif; color: #0A2540; margin: 0; padding: 24px; }}
  h1 {{ font-size: 22px; margin: 0 0 4px; letter-spacing: -0.02em; }}
  .meta {{ color: #64748B; font-size: 12px; margin-bottom: 18px; font-family: ui-monospace, Menlo, monospace; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 11px; }}
  th, td {{ padding: 8px 10px; border-bottom: 1px solid #E2E8F0; text-align: left; vertical-align: top; }}
  th {{ background: #0A2540; color: #fff; font-size: 10px; text-transform: uppercase; letter-spacing: 0.12em; }}
  tr.dq td {{ background: #FEE2E2; color: #991B1B; }}
  tr.dq td:first-child {{ font-weight: 800; }}
  .legend {{ margin-top: 18px; color: #64748B; font-size: 10px; font-family: ui-monospace, Menlo, monospace; }}
  @media print {{ .no-print {{ display: none; }} }}
</style></head>
<body>
  <h1>HIMT — DNS Eligibility Rank Sheet</h1>
  <div class="meta">
    Test: <b>{t.get('title','')}</b> &nbsp;·&nbsp; Batch: <b>{batch or 'All batches'}</b> &nbsp;·&nbsp; Exported: {now_iso()}<br>
    Formula: Final = AI × 0.4 + Human × 0.6 · Integrity penalty = min(20%, severity × 1.5) · DQ rows are forced to the bottom.
  </div>
  <table>
    <thead><tr>{"".join(f"<th>{h}</th>" for h in (list(flat[0].keys()) if flat else []))}</tr></thead>
    <tbody>{"".join(rows_html)}</tbody>
  </table>
  <div class="legend">
    Severity: low=1 · medium=2 · high=3 · Rank is sorted by integrity-adjusted score among non-disqualified candidates.
  </div>
  <script class="no-print">window.addEventListener('load', () => setTimeout(() => window.print(), 300));</script>
</body></html>"""
    return Response(
        content=html,
        media_type="text/html",
        headers={"Content-Disposition": f'attachment; filename="himt_ranksheet_{safe_title}_{safe_batch}.html"'},
    )


# ---------- Admin docs + health ----------
@router.post("/admin/health")
async def admin_health(admin=Depends(require_admin)):
    return {"ok": True, "admin": admin["email"]}


@router.get("/admin/health/storage")
async def admin_storage_health(admin=Depends(require_admin)):
    """Live view of upstream Object Storage health for the dashboard pill.
    `status`=healthy when every upload is landing in the cloud; `degraded`
    when uploads have had to fall back to local disk."""
    return get_storage_health()


def _public_base_url(request) -> str:
    """Return the public origin (scheme+host) of the incoming request so
    we can build OAuth redirect URIs that match whichever deployment the
    admin opened the dashboard on (preview vs. emergent.host production).
    Trusts `X-Forwarded-Proto`/`X-Forwarded-Host` when set by the Emergent
    ingress; falls back to the raw URL host."""
    fwd_host = request.headers.get("x-forwarded-host") or request.headers.get("host")
    fwd_proto = request.headers.get("x-forwarded-proto") or request.url.scheme or "https"
    if fwd_host:
        return f"{fwd_proto}://{fwd_host}"
    return str(request.base_url).rstrip("/")


# ---------- Google Drive OAuth + status -------------------------------------
@router.get("/admin/drive/oauth-credentials")
async def get_drive_oauth_credentials(admin=Depends(require_admin)):
    """Return whether OAuth credentials are configured (never exposes the secret)."""
    from drive_storage import get_oauth_credentials
    cfg = await get_oauth_credentials(db)
    return {
        "configured": bool(cfg.get("client_id") and cfg.get("client_secret")),
        "client_id": cfg.get("client_id") or "",
    }


@router.post("/admin/drive/oauth-credentials")
async def save_drive_oauth_credentials(body: dict, admin=Depends(require_admin)):
    """Persist Google OAuth Client ID + Secret in MongoDB so every deployment
    (preview AND production) shares the same credentials without env-var changes."""
    cid = (body.get("client_id") or "").strip()
    cs  = (body.get("client_secret") or "").strip()
    if not cid or not cs:
        raise HTTPException(400, "client_id and client_secret are required")
    await db.drive_oauth_config.update_one(
        {"_id": "global"},
        {"$set": {"_id": "global", "client_id": cid, "client_secret": cs, "updated_at": now_iso()}},
        upsert=True,
    )
    return {"ok": True, "client_id": cid}


@router.get("/admin/drive/connect")
async def drive_connect(request: Request, admin=Depends(require_admin)):
    """Return the Google consent URL.  Credentials loaded from MongoDB first
    so this works on production without env-var changes."""
    from drive_storage import build_authorization_url, get_oauth_credentials
    from urllib.parse import quote as _q
    try:
        cfg = await get_oauth_credentials(db)
        redirect = f"{_public_base_url(request)}/api/admin/drive/callback"
        url = build_authorization_url(
            state=admin["email"],
            redirect_uri=redirect,
            client_id=cfg["client_id"],
            client_secret=cfg["client_secret"],
        )
        return {"authorization_url": url, "redirect_uri": redirect}
    except Exception as e:
        raise HTTPException(500, f"Drive OAuth setup failed: {e}")


@router.get("/admin/drive/callback")
async def drive_callback(request: Request, code: str, state: str):
    """Exchange the auth code for tokens, persist globally, bounce back to dashboard."""
    from drive_storage import exchange_code, GLOBAL_OWNER, get_oauth_credentials
    from urllib.parse import quote as _q
    import logging as _logging
    _log = _logging.getLogger(__name__)
    base = _public_base_url(request)
    frontend_url = base
    redirect = f"{base}/api/admin/drive/callback"
    try:
        cfg = await get_oauth_credentials(db)
        creds = exchange_code(
            code,
            redirect_uri=redirect,
            client_id=cfg["client_id"],
            client_secret=cfg["client_secret"],
        )
    except Exception as e:
        _log.exception("drive callback: token exchange failed")
        safe_msg = _q(str(e)[:300])          # URL-encode so Location header is valid
        return RedirectResponse(
            url=f"{frontend_url}/admin?drive=error&msg={safe_msg}",
            status_code=302,
        )
    granted = list(creds.get("scopes") or [])
    _log.info("drive callback: granted scopes = %s", granted)
    granted_set = set(granted)
    drive_scopes = {
        "https://www.googleapis.com/auth/drive",
        "https://www.googleapis.com/auth/drive.file",
        "https://www.googleapis.com/auth/drive.appdata",
    }
    if not (granted_set & drive_scopes):
        from urllib.parse import quote as _q2
        msg = (
            "Google did not grant any Drive scope. "
            "In Google Auth Platform → Data Access, add scope drive.file, then retry. "
            f"Granted: {', '.join(granted) or 'none'}"
        )
        return RedirectResponse(
            url=f"{frontend_url}/admin?drive=error&msg={_q2(msg[:400])}",
            status_code=302,
        )
    await db.drive_credentials.update_one(
        {"owner": GLOBAL_OWNER},
        {
            "$set": {
                "owner": GLOBAL_OWNER,
                "mode": "oauth",
                "connected_by": state,
                "updated_at": now_iso(),
                **creds,
            },
            "$unset": {"service_account_json": "", "client_email": ""},
        },
        upsert=True,
    )
    return RedirectResponse(url=f"{frontend_url}/admin?drive=connected", status_code=302)


@router.get("/admin/drive/status")
async def admin_drive_status(admin=Depends(require_admin)):
    from drive_storage import drive_status
    return await drive_status(db)


@router.post("/admin/drive/disconnect")
async def admin_drive_disconnect(admin=Depends(require_admin)):
    from drive_storage import disconnect
    await disconnect(db)
    return {"ok": True}


@router.post("/admin/drive/test-upload")
async def admin_drive_test_upload(admin=Depends(require_admin)):
    """Upload a tiny test file to Drive and report the outcome. Used by the
    Admin Dashboard "Test Drive" button to immediately surface silent
    upload failures that would otherwise just quietly fall back to local
    disk."""
    from drive_storage import is_connected as drive_is_connected, put_to_drive
    from datetime import datetime, timezone
    if not await drive_is_connected(db):
        raise HTTPException(400, "Drive not connected")
    payload = f"HIMT Drive test · {datetime.now(timezone.utc).isoformat()}".encode("utf-8")
    path = f"himt/diagnostic/drive-test-{uuid.uuid4().hex[:8]}.txt"
    try:
        result = await put_to_drive(db, path, payload, "text/plain")
        return {
            "ok": True,
            "path": path,
            "drive_file_id": result.get("drive_file_id"),
            "size": result.get("size"),
        }
    except Exception as e:
        import logging as _logging
        _logging.getLogger(__name__).exception("admin drive test-upload failed")
        raise HTTPException(500, f"Drive upload failed: {e}")


@router.post("/admin/drive/service-account")
async def admin_drive_service_account(
    key_file: UploadFile = File(...),
    folder_id: str = Query(...),
    admin=Depends(require_admin),
):
    """Connect Drive via a service-account key + a pre-shared folder ID.
    The admin must:
      1. Create a service account in Google Cloud IAM
      2. Download the JSON key file
      3. In Drive, create a folder and share it with the service account
         email as Editor
      4. Copy the folder ID from the folder's URL (last path segment)
      5. Upload the JSON here along with the folder ID

    This path bypasses the OAuth consent screen entirely — the single
    most reliable way to connect Drive for Workspace deployments."""
    import json
    from drive_storage import save_service_account, GLOBAL_OWNER
    raw = await key_file.read()
    try:
        key_json = json.loads(raw.decode("utf-8"))
    except Exception as e:
        raise HTTPException(400, f"Invalid JSON: {e}")
    try:
        doc = save_service_account(
            db_coll=db.drive_credentials,
            key_json=key_json,
            folder_id=folder_id.strip(),
            connected_by=admin["email"],
        )
    except ValueError as e:
        raise HTTPException(400, str(e))
    await db.drive_credentials.update_one(
        {"owner": GLOBAL_OWNER},
        {"$set": doc},
        upsert=True,
    )
    # Smoke-test the connection — write a tiny marker file so the admin
    # immediately sees whether the folder_id is valid and the service
    # account has write access.
    from drive_storage import put_to_drive, get_service
    try:
        service, _ = await get_service(db)
        # Just probe listing — cheaper than a write.
        import asyncio

        def _probe():
            return service.files().list(
                q=f"'{folder_id.strip()}' in parents",
                pageSize=1,
                fields="files(id,name)",
            ).execute()
        await asyncio.to_thread(_probe)
    except Exception as e:
        # Roll back — bad folder or bad permissions.
        await db.drive_credentials.delete_one({"owner": GLOBAL_OWNER})
        raise HTTPException(
            400,
            f"Could not access folder {folder_id}: {e}. Double-check the "
            "folder ID (it's the last path segment of the folder's URL) "
            f"and that you shared it with {doc['client_email']} as Editor.",
        )
    return {"ok": True, "email": doc["client_email"], "folder_id": doc["root_folder_id"]}


@router.get("/admin/docs/student-instructions")
async def student_instructions(admin=Depends(require_admin)):
    return Response(
        content=STUDENT_INSTRUCTIONS_HTML,
        media_type="text/html",
        headers={"Content-Disposition": 'attachment; filename="HIMT-Student-Instructions.html"'},
    )


@router.get("/admin/docs/admin-manual")
async def admin_manual(admin=Depends(require_admin)):
    return Response(
        content=ADMIN_MANUAL_HTML,
        media_type="text/html",
        headers={"Content-Disposition": 'attachment; filename="HIMT-Admin-Manual.html"'},
    )
