"""Student-facing endpoints: verify, attempt lifecycle, uploads, proctoring events."""
import base64
import difflib
import json
import os
import re
import uuid
import asyncio as _asyncio
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Request, UploadFile

from emergentintegrations.llm.chat import LlmChat, UserMessage, ImageContent

from core import (
    db, logger, EMERGENT_KEY,
    now_iso, decode_token, require_student, resolve_questions_for_test, save_upload,
    get_object,
)
from models import ProctoringEventIn
from grading import grade_attempt_task, transcribe_answer_task

router = APIRouter()


@router.post("/student/attempt/{attempt_id}/heartbeat")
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
    # Connection-quality snapshot from the student's browser. Optional field
    # so older clients continue to work. Stored as the *latest* snapshot on
    # the attempt doc so admins can see degraded networks on the live
    # monitor + triage shipboard Wi-Fi issues before the candidate drops.
    net = body.get("network")
    if isinstance(net, dict):
        update["network"] = {
            "ping_ms": net.get("ping_ms"),
            "downlink_mbps": net.get("downlink_mbps"),
            "effective_type": net.get("effective_type"),
            "quality": net.get("quality"),  # "good" | "fair" | "poor"
            "at": now_iso(),
        }
    await db.attempts.update_one({"id": attempt_id}, {"$set": update})
    return {"ok": True}


@router.get("/student/client-info")
async def student_client_info(request: Request, student=Depends(require_student)):
    """Returns client IP for watermarking the screen recording."""
    fwd = request.headers.get("x-forwarded-for") or ""
    ip = fwd.split(",")[0].strip() if fwd else (request.client.host if request.client else "0.0.0.0")
    return {"ip": ip, "student_id": student.get("sub"), "name": student.get("name", "")}


@router.post("/student/verify")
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


@router.post("/student/attempt/start")
async def start_attempt(student=Depends(require_student)):
    rec = await db.tokens.find_one({"id": student["sub"]})
    if not rec:
        raise HTTPException(404, "Invalid invite")
    test = await db.tests.find_one({"id": rec["test_id"]}, {"_id": 0})
    if not test:
        raise HTTPException(404, "Test not found")

    # Idempotency: prefer existing attempt — prevents duplicates on refresh/double-mount.
    existing = await db.attempts.find_one({"token_id": student["sub"]}, {"_id": 0})
    if existing:
        return existing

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
        raise HTTPException(403, "Token already used")

    questions = await resolve_questions_for_test(test)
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
        "env_scan_video_path": None,
        "webcam_recording_chunks": [],
        "screen_recording_chunks": [],
        "client_errors": [],
        "proctoring_flags": [],
        "ai_total_score": None,
        "human_total_score": None,
        "final_score": None,
        "max_possible_score": sum(q.get("max_score", 10) for q in selected),
    }
    try:
        await db.attempts.insert_one(attempt)
    except Exception:
        existing = await db.attempts.find_one({"token_id": student["sub"]}, {"_id": 0})
        if existing:
            return existing
        raise
    await db.tokens.update_one({"id": student["sub"]}, {"$set": {"is_used": True, "used_at": now_iso()}})
    attempt.pop("_id", None)
    return attempt


@router.get("/student/attempt/{attempt_id}/status")
async def get_attempt_status(attempt_id: str, student=Depends(require_student)):
    a = await db.attempts.find_one(
        {"id": attempt_id, "token_id": student["sub"]},
        {"_id": 0, "id": 1, "status": 1, "ai_total_score": 1, "submitted_at": 1},
    )
    if not a:
        raise HTTPException(404, "Not found")
    return a


@router.get("/student/attempt/{attempt_id}")
async def get_attempt_student(attempt_id: str, student=Depends(require_student)):
    a = await db.attempts.find_one({"id": attempt_id, "token_id": student["sub"]}, {"_id": 0})
    if not a:
        raise HTTPException(404, "Not found")
    test = await db.tests.find_one({"id": a["test_id"]}, {"_id": 0})
    pc = (test or {}).get("proctoring_config") or {}
    id_ocr = a.get("id_ocr") or {}
    id_ok = (not pc.get("id_ocr", True)) or bool(id_ocr.get("verified"))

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


# ---------- ID card OCR ----------
@router.post("/student/attempt/{attempt_id}/id-card")
async def upload_id_card(attempt_id: str, file: UploadFile = File(...), student=Depends(require_student)):
    a = await db.attempts.find_one({"id": attempt_id, "token_id": student["sub"]})
    if not a:
        raise HTTPException(404, "Attempt not found")
    rec = await save_upload(file, "id-cards", attempt_id)

    ocr_result = {"name": None, "id_number": None, "raw": None, "verified": False, "match_ratio": 0.0, "required_ratio": 0.75}
    try:
        data, _ = get_object(rec["storage_path"])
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

        def _ocr_sync():
            return _asyncio.run(_asyncio.wait_for(chat.send_message(msg), timeout=45))

        out = await _asyncio.to_thread(_ocr_sync)
        ocr_result["raw"] = out
        m = re.search(r"\{.*\}", out, re.DOTALL)
        if m:
            parsed = json.loads(m.group(0))
            ocr_result["name"] = parsed.get("name")
            ocr_result["id_number"] = parsed.get("id_number")
            if ocr_result["name"] and a.get("student_name"):
                def _norm(s: str) -> str:
                    return re.sub(r"[^a-z ]", "", (s or "").lower()).strip()
                ocr_norm = _norm(ocr_result["name"])
                exp_norm = _norm(a["student_name"])
                full_ratio = difflib.SequenceMatcher(None, ocr_norm, exp_norm).ratio()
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


@router.post("/student/attempt/{attempt_id}/env-scan")
async def upload_env_scan(
    attempt_id: str,
    direction: str = Form(...),
    file: UploadFile = File(...),
    student=Depends(require_student),
):
    a = await db.attempts.find_one({"id": attempt_id, "token_id": student["sub"]})
    if not a:
        raise HTTPException(404, "Attempt not found")
    rec = await save_upload(file, "env-scans", attempt_id)
    entry = {"direction": direction, "storage_path": rec["storage_path"], "at": now_iso()}
    await db.attempts.update_one({"id": attempt_id}, {"$push": {"env_scan_paths": entry}})
    return rec


@router.post("/student/attempt/{attempt_id}/answer")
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
        audio_rec = await save_upload(file, "answers", attempt_id)

    # Prefer free in-browser Web Speech API transcript. Server-side Whisper is
    # gated behind ENABLE_SERVER_WHISPER=1 to avoid noisy proxy auth errors.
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

    if audio_rec and not client_text and enable_whisper:
        background_tasks.add_task(
            transcribe_answer_task,
            ans_doc["id"],
            audio_rec["storage_path"],
            audio_rec.get("original_filename") or "answer.webm",
        )

    return ans_doc


@router.post("/student/attempt/{attempt_id}/client-error")
async def report_client_error(
    attempt_id: str,
    body: dict,
    request: Request,
    student=Depends(require_student),
):
    """Persist a client-side error (e.g. MediaRecorder init failure, screen
    pipeline crash) so the admin can see the REAL browser/error name/message
    in the grading view instead of chasing screenshots. Auth-gated by the
    student's invite JWT so we don't accept anonymous noise.

    Body: { phase, name, message, stack?, user_agent?, browser_info? }
    """
    a = await db.attempts.find_one({"id": attempt_id, "token_id": student["sub"]})
    if not a:
        raise HTTPException(404, "Attempt not found")

    fwd = request.headers.get("x-forwarded-for") or ""
    ip = fwd.split(",")[0].strip() if fwd else (request.client.host if request.client else "")
    entry = {
        "id": str(uuid.uuid4()),
        "phase": str(body.get("phase") or "unknown")[:64],
        "name": str(body.get("name") or "")[:200],
        "message": str(body.get("message") or "")[:2000],
        "stack": str(body.get("stack") or "")[:4000],
        "user_agent": str(body.get("user_agent") or request.headers.get("user-agent") or "")[:500],
        "browser_info": body.get("browser_info") or {},
        "ip": ip,
        "at": now_iso(),
    }
    await db.attempts.update_one({"id": attempt_id}, {"$push": {"client_errors": entry}})
    return {"ok": True, "id": entry["id"]}


@router.post("/student/attempt/{attempt_id}/recording")
async def upload_main_recording(
    attempt_id: str,
    kind: str = Form(...),  # 'webcam' or 'screen'
    file: UploadFile = File(...),
    student=Depends(require_student),
):
    """Monolithic upload — used by legacy path OR as a final fallback when
    chunked upload wasn't used. Prefer /recording-chunk for resilience."""
    a = await db.attempts.find_one({"id": attempt_id, "token_id": student["sub"]})
    if not a:
        raise HTTPException(404, "Attempt not found")
    rec = await save_upload(file, f"recordings-{kind}", attempt_id)
    field = "webcam_recording_path" if kind == "webcam" else "screen_recording_path"
    await db.attempts.update_one({"id": attempt_id}, {"$set": {field: rec["storage_path"]}})
    return rec


@router.post("/student/attempt/{attempt_id}/recording-chunk")
async def upload_recording_chunk(
    attempt_id: str,
    kind: str = Form(...),        # 'webcam' or 'screen'
    idx: int = Form(...),         # 0-based chunk index (must be strictly increasing per kind)
    file: UploadFile = File(...),
    student=Depends(require_student),
):
    """Incremental chunk upload. Called every few seconds while the session
    is still recording, so if the browser crashes or network drops we still
    have everything captured up to the last chunk. At submit time, the client
    calls /recording-finalize to concatenate all chunks into the final file.
    """
    a = await db.attempts.find_one({"id": attempt_id, "token_id": student["sub"]})
    if not a:
        raise HTTPException(404, "Attempt not found")
    if kind not in ("webcam", "screen"):
        raise HTTPException(400, "kind must be webcam or screen")

    rec = await save_upload(file, f"recordings-{kind}-chunks", attempt_id)
    chunks_field = f"{kind}_recording_chunks"
    entry = {"idx": int(idx), "storage_path": rec["storage_path"], "size": rec["size"], "at": now_iso()}
    await db.attempts.update_one({"id": attempt_id}, {"$push": {chunks_field: entry}})
    return {"ok": True, "idx": idx, "size": rec["size"]}


@router.post("/student/attempt/{attempt_id}/recording-finalize")
async def finalize_recording(
    attempt_id: str,
    kind: str = Form(...),
    student=Depends(require_student),
):
    """Concatenate all uploaded chunks for `kind` into a single WebM file
    and point `{kind}_recording_path` at it. Safe to call even if 0 chunks
    arrived (just returns ok=false). Idempotent — re-running overwrites."""
    a = await db.attempts.find_one({"id": attempt_id, "token_id": student["sub"]}, {"_id": 0})
    if not a:
        raise HTTPException(404, "Attempt not found")
    if kind not in ("webcam", "screen"):
        raise HTTPException(400, "kind must be webcam or screen")

    chunks = sorted(a.get(f"{kind}_recording_chunks") or [], key=lambda c: int(c.get("idx", 0)))
    if not chunks:
        return {"ok": False, "reason": "no chunks"}

    # Concatenate bytes. MediaRecorder chunks from timeslice-d start() are
    # byte-concat-safe: only the first chunk contains the WebM header, the
    # rest are appended cluster data. This is the standard pattern Chrome
    # uses for MediaRecorder output.
    import uuid as _uuid
    from core import APP_NAME as _APP_NAME, put_object as _put, get_object as _get
    buf = bytearray()
    for c in chunks:
        try:
            data, _ct = _get(c["storage_path"])
            buf.extend(data)
        except Exception as e:
            logger.error(f"Chunk {c.get('idx')} fetch failed for {attempt_id}: {e}")
            continue

    if not buf:
        return {"ok": False, "reason": "all chunks empty"}

    fid = str(_uuid.uuid4())
    final_path = f"{_APP_NAME}/recordings-{kind}/{attempt_id}/{fid}.webm"
    _put(final_path, bytes(buf), "video/webm")

    # Register in files table so /api/files/{path} auth lookup works.
    await db.files.insert_one({
        "id": fid,
        "storage_path": final_path,
        "original_filename": f"{kind}.webm",
        "content_type": "video/webm",
        "size": len(buf),
        "attempt_id": attempt_id,
        "is_deleted": False,
        "created_at": now_iso(),
    })
    field = f"{kind}_recording_path"
    await db.attempts.update_one({"id": attempt_id}, {"$set": {field: final_path}})
    return {"ok": True, "path": final_path, "size": len(buf), "chunks": len(chunks)}


@router.post("/student/attempt/{attempt_id}/proctoring-event")
async def add_proctoring_event(attempt_id: str, body: ProctoringEventIn, student=Depends(require_student)):
    a = await db.attempts.find_one({"id": attempt_id, "token_id": student["sub"]})
    if not a:
        raise HTTPException(404, "Attempt not found")
    event = {**body.model_dump(), "id": str(uuid.uuid4()), "timestamp": now_iso()}
    await db.attempts.update_one({"id": attempt_id}, {"$push": {"proctoring_flags": event}})
    return event


@router.post("/student/attempt/{attempt_id}/submit")
async def submit_attempt(
    attempt_id: str,
    background_tasks: BackgroundTasks,
    student=Depends(require_student),
):
    a = await db.attempts.find_one({"id": attempt_id, "token_id": student["sub"]})
    if not a:
        raise HTTPException(404, "Attempt not found")

    # Idempotency — if already submitted/grading/graded, return current doc
    # and DO NOT kick off grading again. Prevents duplicate background grades
    # when the frontend retries on a flaky network.
    if a.get("status") in ("grading", "submitted", "graded"):
        return await db.attempts.find_one({"id": attempt_id}, {"_id": 0})

    await db.attempts.update_one(
        {"id": attempt_id},
        {"$set": {"status": "grading", "submitted_at": now_iso()}},
    )
    background_tasks.add_task(grade_attempt_task, attempt_id)
    return await db.attempts.find_one({"id": attempt_id}, {"_id": 0})


# ---------- Mobile QR handoff (authenticated side) ----------
@router.post("/student/attempt/{attempt_id}/env-scan-handoff")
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


@router.get("/student/attempt/{attempt_id}/env-scan-status")
async def env_scan_status(attempt_id: str, student=Depends(require_student)):
    a = await db.attempts.find_one({"id": attempt_id, "token_id": student["sub"]}, {"_id": 0})
    if not a:
        raise HTTPException(404, "Attempt not found")
    return {
        "received": bool(a.get("env_scan_video_path")),
        "video_path": a.get("env_scan_video_path"),
    }
