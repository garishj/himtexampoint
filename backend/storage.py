"""Emergent Object Storage wrapper for HIMT with local-disk fallback.

The Emergent Object Storage service occasionally flakes (500 Server Error on
PUT, sometimes for hours). During an ongoing exam this would lock every
student out because ID photos, 360° scan videos, chunked session recordings
and answer audio all land here.

Strategy:
- PUT tries Object Storage first with 3 exp-backoff retries.
- On final failure we transparently fall back to local disk under
  `/app/backend/uploads/{path}` and record `__local__` in the return dict.
- GET checks local disk first (so fallback uploads are recoverable), then
  Object Storage.
- Range requests on local files are served straight from the filesystem.

Callers (routers, grading.py) see a uniform interface — no code changes
elsewhere.
"""
import os
import logging
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Tuple, Optional

import requests

logger = logging.getLogger(__name__)

STORAGE_URL = os.environ.get(
    "STORAGE_URL",
    "https://integrations.emergentagent.com/objstore/api/v1/storage",
)
LOCAL_FALLBACK_DIR = Path(os.environ.get("LOCAL_FALLBACK_DIR", "/app/backend/uploads"))
LOCAL_FALLBACK_DIR.mkdir(parents=True, exist_ok=True)

_storage_key: Optional[str] = None
# Track the health of the upstream Object Storage so the Admin Dashboard
# can surface a degraded-storage indicator at a glance.
_stats = {
    "cloud_writes": 0,
    "local_writes": 0,
    "last_ok_at": None,      # ISO ts of most recent successful cloud write
    "last_err_at": None,     # ISO ts of most recent cloud write failure
    "last_err": None,        # human-readable last cloud error
}
# --- Circuit breaker ---------------------------------------------------
# Why: when Emergent Object Storage is completely down every PUT takes the
# full retry budget (~7s of 3 retries with 1/2/4s backoffs) before falling
# back to disk. During a 30-minute exam that's 7s × hundreds of webcam +
# answer chunks → timeouts → the chunk uploader only squeezes through
# ~30s of recording before the test ends. We observed EXACTLY that symptom
# in candidate Garish Jerome's session.
# Solution: after N consecutive cloud PUT failures we OPEN the circuit
# (writes go straight to local disk with zero retries) for COOL_DOWN_S.
# After the cool-down we HALF-OPEN — send one probe write. On success the
# circuit closes again and normal cloud writes resume; on failure the
# breaker re-opens for another window.
_CB_FAIL_THRESHOLD = 2          # consecutive failures to open breaker
_CB_COOLDOWN_S = 60             # seconds to stay open before a probe
_cb = {
    "consec_failures": 0,
    "opened_at": 0.0,           # time.monotonic() when breaker opened
    "open": False,
}
# How many times to retry a PUT against Object Storage before falling back
# to local disk. 3 retries with 1s / 2s / 4s delays gives the upstream ~7s
# to recover from a transient flake while still keeping the end-to-end
# upload latency acceptable on shipboard Wi-Fi.
PUT_MAX_ATTEMPTS = 3
# Content types that are safe to serve straight off disk. (We never write
# anything else, but keep the whitelist explicit.)
_SERVABLE_MIMES = (
    "video/", "audio/", "image/", "application/octet-stream",
)


def init_storage() -> str:
    """Call once at startup. Returns reusable storage_key.
    Returns empty string if Object Storage is unreachable — caller logic
    then relies entirely on the local-disk fallback until it recovers."""
    global _storage_key
    if _storage_key:
        return _storage_key
    emergent_key = os.environ.get("EMERGENT_LLM_KEY")
    if not emergent_key:
        raise RuntimeError("EMERGENT_LLM_KEY not set")
    try:
        resp = requests.post(
            f"{STORAGE_URL}/init",
            json={"emergent_key": emergent_key},
            timeout=30,
        )
        resp.raise_for_status()
        _storage_key = resp.json()["storage_key"]
        logger.info("Emergent Object Storage initialized")
    except Exception as e:
        logger.error("Emergent Object Storage init failed (will use local disk): %s", e)
        _storage_key = ""
    return _storage_key


def _reset_storage_key():
    """Force re-init on next call — useful when the storage key 403s mid-session."""
    global _storage_key
    _storage_key = None


def _local_path_for(path: str) -> Path:
    """Sanitise the storage-path into a safe local filesystem path."""
    # Strip any leading slashes; the key already namespaces under APP_NAME.
    clean = path.lstrip("/")
    full = LOCAL_FALLBACK_DIR / clean
    full.parent.mkdir(parents=True, exist_ok=True)
    return full


def _write_local(path: str, data: bytes, content_type: str) -> dict:
    """Persist bytes to local disk fallback and store the content-type in
    a sidecar file so later GETs can serve with the correct MIME."""
    fp = _local_path_for(path)
    fp.write_bytes(data)
    (fp.parent / (fp.name + ".ct")).write_text(content_type or "application/octet-stream")
    logger.warning("Stored %s on local disk fallback (%d bytes)", path, len(data))
    return {"ok": True, "path": path, "__local__": True, "size": len(data)}


def _read_local(path: str) -> Optional[Tuple[bytes, str]]:
    fp = _local_path_for(path)
    if not fp.exists():
        return None
    ct_file = fp.parent / (fp.name + ".ct")
    ct = ct_file.read_text().strip() if ct_file.exists() else "application/octet-stream"
    return fp.read_bytes(), ct


def _cb_should_skip_cloud() -> bool:
    """Returns True while the breaker is open AND we're still inside the
    cool-down window (so we go straight to local disk without wasting 7s
    on a doomed PUT). Half-opens automatically after cool-down."""
    if not _cb["open"]:
        return False
    if time.monotonic() - _cb["opened_at"] < _CB_COOLDOWN_S:
        return True
    # Cool-down elapsed — half-open so the next call probes cloud storage.
    _cb["open"] = False
    _cb["consec_failures"] = 0
    logger.info("storage circuit breaker half-open: probing cloud again")
    return False


def _cb_record_success():
    _cb["consec_failures"] = 0
    _cb["open"] = False


def _cb_record_failure():
    _cb["consec_failures"] += 1
    if _cb["consec_failures"] >= _CB_FAIL_THRESHOLD and not _cb["open"]:
        _cb["open"] = True
        _cb["opened_at"] = time.monotonic()
        logger.warning(
            "storage circuit breaker OPEN after %d consecutive failures — "
            "routing writes to local disk for %ds",
            _cb["consec_failures"], _CB_COOLDOWN_S,
        )


def put_object(path: str, data: bytes, content_type: str) -> dict:
    """Upload bytes. Retries Object Storage with exp backoff (gated by a
    circuit breaker), then falls back to local disk so the exam workflow
    continues even during a platform outage.  Never raises."""
    last_err: Optional[Exception] = None
    # If the breaker is open, skip the cloud attempt entirely — saves the
    # ~7s retry budget on every single chunk/file upload during an outage.
    if _cb_should_skip_cloud():
        logger.debug("storage breaker open; short-circuit to disk for %s", path)
        _stats["local_writes"] += 1
        return _write_local(path, data, content_type)

    key = init_storage()
    if key:
        delay = 1.0
        for attempt in range(PUT_MAX_ATTEMPTS):
            try:
                resp = requests.put(
                    f"{STORAGE_URL}/objects/{path}",
                    headers={"X-Storage-Key": key, "Content-Type": content_type},
                    data=data,
                    timeout=180,
                )
                if resp.status_code == 403:
                    # Stale storage key — refresh and retry.
                    _reset_storage_key()
                    key = init_storage()
                    continue
                resp.raise_for_status()
                _stats["cloud_writes"] += 1
                _stats["last_ok_at"] = datetime.now(timezone.utc).isoformat()
                _cb_record_success()
                return resp.json()
            except Exception as e:
                last_err = e
                logger.warning(
                    "put_object attempt %d/%d failed for %s: %s",
                    attempt + 1, PUT_MAX_ATTEMPTS, path, e,
                )
                if attempt < PUT_MAX_ATTEMPTS - 1:
                    time.sleep(delay)
                    delay *= 2
        _cb_record_failure()
    logger.error(
        "put_object falling back to local disk for %s (last err=%s)",
        path, last_err,
    )
    _stats["last_err_at"] = datetime.now(timezone.utc).isoformat()
    _stats["last_err"] = str(last_err) if last_err else "cloud unreachable"
    _stats["local_writes"] += 1
    return _write_local(path, data, content_type)


def get_storage_health() -> dict:
    """Snapshot of Object Storage health + how many files are currently
    sitting on the local-disk fallback. Feeds the Admin Dashboard pill."""
    local_count = 0
    local_bytes = 0
    if LOCAL_FALLBACK_DIR.exists():
        for p in LOCAL_FALLBACK_DIR.rglob("*"):
            if p.is_file() and not p.name.endswith(".ct"):
                local_count += 1
                try:
                    local_bytes += p.stat().st_size
                except OSError:
                    pass
    # Degraded if:
    #  - we've had any local fallback writes OR
    #  - there are files on disk pending backfill OR
    #  - last cloud write attempt was an error and there's been no success since
    last_ok = _stats.get("last_ok_at")
    last_err = _stats.get("last_err_at")
    recently_failing = bool(last_err) and (not last_ok or last_err > last_ok)
    degraded = _stats["local_writes"] > 0 or local_count > 0 or recently_failing
    return {
        "status": "degraded" if degraded else "healthy",
        "cloud_writes": _stats["cloud_writes"],
        "local_writes": _stats["local_writes"],
        "pending_local_files": local_count,
        "pending_local_bytes": local_bytes,
        "last_ok_at": _stats["last_ok_at"],
        "last_err_at": _stats["last_err_at"],
        "last_err": _stats["last_err"],
        "circuit_breaker_open": _cb["open"],
    }


# ---------------- Drive-aware async wrappers -------------------------------
# These are the "smart" entry points callers should use from FastAPI handlers.
# They route writes to Google Drive when an admin has connected one, falling
# through to the existing sync cloud+disk logic if Drive isn't available.
# Reads check Drive → local disk → cloud in that order.

async def put_async(db, path: str, data: bytes, content_type: str) -> dict:
    """Preferred writer for async code paths. Drive first, else legacy
    Object-Storage / local-disk fallback."""
    try:
        # Local import to avoid a circular module load at startup.
        from drive_storage import is_connected as drive_is_connected, put_to_drive
        if await drive_is_connected(db):
            try:
                result = await put_to_drive(db, path, data, content_type)
                logger.info("put_async: %s → Drive (%d bytes)", path, len(data))
                return result
            except Exception as e:
                # Loud error — silent fall-through is how the "connected but
                # empty Drive folder" bug happened in prod on Apr 24.
                logger.error(
                    "put_async: Drive write FAILED for %s — falling back to disk. "
                    "Most likely the service account lost access to the folder. "
                    "Check the folder share at drive.google.com. Error: %s",
                    path, e,
                )
                _stats["last_err_at"] = datetime.now(timezone.utc).isoformat()
                _stats["last_err"] = f"drive: {e}"
    except Exception as e:
        logger.debug("drive_storage unavailable (%s) — using legacy flow", e)
    # Legacy path: sync cloud → local disk
    return put_object(path, data, content_type)


async def get_async(db, path: str) -> Tuple[bytes, str]:
    """Preferred reader. Check Drive first (because new writes land there),
    then local disk (outage-era files), then Object Storage."""
    try:
        from drive_storage import is_connected as drive_is_connected, get_from_drive
        if await drive_is_connected(db):
            result = await get_from_drive(db, path)
            if result is not None:
                return result
    except Exception as e:
        logger.debug("drive_storage read skipped (%s)", e)
    return get_object(path)


async def get_range_async(db, path: str, range_header: str):
    """Range-aware reader used by /api/files/{path}. Drive → disk → cloud."""
    try:
        from drive_storage import is_connected as drive_is_connected, get_range_from_drive
        if await drive_is_connected(db):
            r = await get_range_from_drive(db, path, range_header)
            if r is not None:
                return r
    except Exception as e:
        logger.debug("drive_storage range read skipped (%s)", e)
    return get_object_range(path, range_header)


def get_object(path: str) -> Tuple[bytes, str]:
    """Fetch bytes. Prefers local-disk fallback (hot data written during an
    outage), falls back to Object Storage."""
    # Check the local-disk copy first — if the file was written during an
    # outage, it's the authoritative copy until we migrate it upstream.
    local = _read_local(path)
    if local is not None:
        return local

    key = init_storage()
    if not key:
        raise RuntimeError(f"Object Storage unavailable and {path} not on local disk")
    resp = requests.get(
        f"{STORAGE_URL}/objects/{path}",
        headers={"X-Storage-Key": key},
        timeout=120,
    )
    resp.raise_for_status()
    return resp.content, resp.headers.get("Content-Type", "application/octet-stream")


def _serve_local_range(path: str, range_header: str):
    """Serve a Range request off the local filesystem (used when fallback
    path holds the file). Supports single-range `bytes=a-b` only — which is
    what every major `<video>` player emits."""
    local = _read_local(path)
    if local is None:
        return None
    data, ct = local
    total = len(data)
    # Parse `bytes=start-end` — missing end → go to final byte.
    try:
        unit, _, rng = range_header.partition("=")
        start_s, _, end_s = rng.partition("-")
        start = int(start_s) if start_s else 0
        end = int(end_s) if end_s else total - 1
        end = min(end, total - 1)
        if start > end:
            start = 0
    except Exception:
        start, end = 0, total - 1
    chunk = data[start:end + 1]
    content_range = f"bytes {start}-{end}/{total}"
    return chunk, ct, 206, content_range


def get_object_range(path: str, range_header: str):
    """Passes a client Range header through to the storage backend so the
    storage server serves only the requested bytes. Returns a tuple of
    (bytes, content_type, status_code, content_range). Falls back to
    local-disk serving when the file was written during an outage."""
    # Local-disk first so mid-outage uploads are still scrubbable by admins.
    local = _serve_local_range(path, range_header)
    if local is not None:
        return local

    key = init_storage()
    if not key:
        raise RuntimeError(f"Object Storage unavailable and {path} not on local disk")
    resp = requests.get(
        f"{STORAGE_URL}/objects/{path}",
        headers={"X-Storage-Key": key, "Range": range_header},
        timeout=120,
    )
    if resp.status_code not in (200, 206):
        resp.raise_for_status()
    return (
        resp.content,
        resp.headers.get("Content-Type", "application/octet-stream"),
        resp.status_code,
        resp.headers.get("Content-Range"),
    )
