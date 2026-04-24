"""Public/unauthenticated endpoints + file downloads + root health.

- `/public/env-scan/*`: phone-side handoff for 360° room scan (no auth).
- `/files/{path}`: authenticated download for videos/audio/ID images.
- `/`: liveness probe.
"""
from typing import Optional

from fastapi import APIRouter, File, HTTPException, Header, Query, Response, UploadFile

import logging

from core import db, now_iso, decode_token, save_upload
from storage import get_async, get_range_async

_log = logging.getLogger(__name__)

router = APIRouter()


@router.get("/files/{path:path}")
async def download_file(
    path: str,
    auth: Optional[str] = Query(None),
    authorization: Optional[str] = Header(None),
    range_header: Optional[str] = Header(None, alias="Range"),
):
    """Accepts token via query (for <video src>/<img src>) or Authorization header.
    Serves HTTP Range requests (206 Partial Content) so `<video controls>`
    scrubbers can seek forward/back in webcam + screen recordings. Without
    this, browsers download the whole blob and seeking is either impossible
    or extremely slow on 30+ MB session recordings."""
    token = None
    if authorization and authorization.startswith("Bearer "):
        token = authorization[7:]
    elif auth:
        token = auth
    if not token:
        raise HTTPException(401, "Missing auth")
    p = decode_token(token)
    if p.get("role") not in ("admin", "student"):
        raise HTTPException(403, "Forbidden")
    rec = await db.files.find_one({"storage_path": path, "is_deleted": False}, {"_id": 0})
    if not rec:
        raise HTTPException(404, "File not found")
    if p.get("role") == "student":
        attempt = await db.attempts.find_one({"id": rec["attempt_id"]})
        if not attempt or attempt.get("token_id") != p["sub"]:
            raise HTTPException(403, "Not owner")
    # Parse the Range header (e.g., "bytes=0-1023" or "bytes=1024-"). Any
    # unparseable range falls through to a full 200 OK response, matching
    # RFC 7233 behavior — browsers handle that gracefully too.
    if range_header and range_header.lower().startswith("bytes="):
        # Prefer backend-native range (object storage slices the bytes
        # server-side → no full-file load on every scrub click). Falls
        # back to in-memory slicing if the storage backend returned 200.
        try:
            data, ct, sc, cr = await get_range_async(db, path, range_header)
            media_type = rec.get("content_type") or ct or "application/octet-stream"
            if sc == 206 and cr:
                return Response(
                    content=data,
                    status_code=206,
                    media_type=media_type,
                    headers={
                        "Content-Range": cr,
                        "Accept-Ranges": "bytes",
                        "Content-Length": str(len(data)),
                        "Cache-Control": "private, max-age=300",
                    },
                )
            # Backend didn't honor Range — slice locally.
            total = len(data)
            try:
                spec = range_header.split("=", 1)[1].strip()
                start_s, end_s = (spec.split("-", 1) + [""])[:2]
                start = int(start_s) if start_s else 0
                end = int(end_s) if end_s else min(total - 1, start + 4 * 1024 * 1024 - 1)
                end = min(end, total - 1)
                if start > end or start >= total:
                    raise ValueError("range not satisfiable")
                chunk = data[start : end + 1]
                return Response(
                    content=chunk,
                    status_code=206,
                    media_type=media_type,
                    headers={
                        "Content-Range": f"bytes {start}-{end}/{total}",
                        "Accept-Ranges": "bytes",
                        "Content-Length": str(len(chunk)),
                        "Cache-Control": "private, max-age=300",
                    },
                )
            except Exception:
                # Fall through to full-body response below.
                pass
        except Exception:
            pass

    data, ct = await get_async(db, path)
    media_type = rec.get("content_type") or ct or "application/octet-stream"
    total = len(data)
    return Response(
        content=data,
        media_type=media_type,
        headers={
            "Accept-Ranges": "bytes",
            "Content-Length": str(total),
            "Cache-Control": "private, max-age=300",
        },
    )


@router.get("/public/env-scan/{handoff_token}")
async def public_get_handoff(handoff_token: str):
    """Unauthenticated — accessed from the student's phone via QR."""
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


@router.post("/public/env-scan/{handoff_token}/upload")
async def public_env_scan_upload(handoff_token: str, file: UploadFile = File(...)):
    """Unauthenticated — the phone uploads the 10-second 360° video here.
    On any storage failure we return 503 (not 500) so the client knows to
    retry — the phone has exponential-backoff retries for transient
    Emergent Object Storage flakes."""
    h = await db.env_scan_handoffs.find_one({"id": handoff_token})
    if not h:
        raise HTTPException(404, "Invalid or expired link")
    if h.get("consumed_at"):
        raise HTTPException(400, "Link already used")

    attempt_id = h["attempt_id"]
    try:
        rec = await save_upload(file, "env_scan_videos", attempt_id)
    except Exception as e:
        _log.exception("env_scan upload failed for attempt=%s token=%s: %s", attempt_id, handoff_token, e)
        # 503 tells the phone client this is transient and worth retrying.
        raise HTTPException(503, f"Storage temporarily unavailable: {e}")

    await db.env_scan_handoffs.update_one(
        {"id": handoff_token},
        {"$set": {"consumed_at": now_iso(), "video_path": rec["storage_path"]}},
    )
    await db.attempts.update_one(
        {"id": attempt_id},
        {"$set": {"env_scan_video_path": rec["storage_path"], "env_scan_mode": "mobile"}},
    )
    return {"ok": True}


@router.get("/ping")
async def ping():
    """Tiny latency probe for the student-side connection-quality meter.
    Intentionally unauthenticated + minimal payload so the RTT measured on
    the frontend reflects network + proxy latency, not auth overhead."""
    return {"t": now_iso()}


@router.get("/")
async def root():
    return {"service": "HIMT Assessment API", "status": "ok"}
