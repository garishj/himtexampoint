"""AI grading + transcription background tasks + live-progress builder.

Kept separate from routers because `_grade_attempt_task` is fired from
multiple places (student submit, admin regrade) and the LLM-heavy logic is
noisy to read next to CRUD handlers.
"""
import io
import asyncio as _asyncio
from datetime import datetime, timezone

from emergentintegrations.llm.openai import OpenAISpeechToText
from emergentintegrations.llm.chat import LlmChat, UserMessage

from core import db, logger, EMERGENT_KEY, OPENAI_KEY, now_iso, get_object


async def grade_attempt_task(attempt_id: str):
    """Background: grade all answers in parallel via thread-pool, then update attempt.
    Always finalizes attempt.status even if individual answers fail/timeout."""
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
            await db.answers.update_one(
                {"id": ans_id},
                {"$set": {"ai_score": float(score), "ai_feedback": fb}},
            )
            ai_total += float(score)
        logger.info(f"AI grading completed for attempt {attempt_id}: {ai_total}")
    except Exception as e:
        logger.error(f"Background grading failed for {attempt_id}: {e}")
    finally:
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


async def transcribe_answer_task(answer_id: str, storage_path: str, original_name: str):
    """Transcribe an answer asynchronously and persist the result."""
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


async def build_live_progress(test_id: str) -> dict:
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
            "network": a.get("network"),
        })
    return {
        "test_id": test_id,
        "active_count": sum(1 for r in rows if r["status"] == "in_progress"),
        "grading_count": sum(1 for r in rows if r["status"] == "grading"),
        "submitted_count": sum(1 for r in rows if r["status"] == "submitted"),
        "rows": rows,
        "server_time": now_iso(),
    }
