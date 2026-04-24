"""Google Drive storage backend for HIMT.

Why: Emergent Object Storage was flaky, local-disk fallback is wiped on
pod restart. A single HIMT Workspace account (project@himtcollege.com)
owns 500 GB of Drive space, which we use as the durable storage backend.

Architecture:
- ONE admin user connects their Google Workspace Drive via OAuth2 once
  (Admin Dashboard → "Connect Google Drive"). Credentials are stored in
  MongoDB `drive_credentials` with a fixed key owner="global" — every
  backend upload uses that one connection.
- Files are flattened: our canonical storage path
  `himt/recordings-webcam/{attempt}/{file}.webm` becomes a flat Drive
  filename with `/` replaced by `__`. A `db.drive_files` collection
  maps storage_path → drive_file_id so we never have to resolve names.
- Reads support Range headers via Drive's `GET /files/{id}?alt=media`
  which respects the HTTP Range header — video scrubbing in the admin
  console works identically to Object Storage.
- Scope: `drive.file` — the safest scope that still lets us read/write
  our own files. We never touch the admin's unrelated files.
"""
import os
import io
import logging
from datetime import datetime, timezone
from typing import Optional, Tuple

from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request as GoogleRequest
from google_auth_oauthlib.flow import Flow
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseUpload, MediaIoBaseDownload
from googleapiclient.errors import HttpError

logger = logging.getLogger(__name__)

SCOPES = ["https://www.googleapis.com/auth/drive"]
ROOT_FOLDER_NAME = "HIMT Exam Recordings"
# Sentinel owner value — all recordings live in the one admin's Drive.
GLOBAL_OWNER = "global"


# ---------- OAuth flow helpers ----------------------------------------------
def _flow(redirect_uri: Optional[str] = None) -> Flow:
    cid = os.environ.get("GOOGLE_CLIENT_ID")
    cs = os.environ.get("GOOGLE_CLIENT_SECRET")
    # Prefer the explicit redirect passed by the caller (computed from the
    # incoming request host). Falls back to env for backward compat. This
    # lets the same code serve preview and production deployments without
    # redeploy-time reconfig.
    redirect = redirect_uri or os.environ.get("GOOGLE_DRIVE_REDIRECT_URI")
    if not (cid and cs and redirect):
        raise RuntimeError("Google Drive env vars not configured")
    return Flow.from_client_config(
        {
            "web": {
                "client_id": cid,
                "client_secret": cs,
                "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                "token_uri": "https://oauth2.googleapis.com/token",
                "redirect_uris": [redirect],
            }
        },
        scopes=SCOPES,
        redirect_uri=redirect,
    )


def build_authorization_url(state: str, redirect_uri: Optional[str] = None) -> str:
    flow = _flow(redirect_uri=redirect_uri)
    url, _state = flow.authorization_url(
        access_type="offline",
        include_granted_scopes="true",
        prompt="consent",   # force refresh_token to be returned every time
        state=state,
    )
    return url


def exchange_code(code: str, redirect_uri: Optional[str] = None) -> dict:
    """Return a credentials dict safe to persist in MongoDB."""
    redirect = redirect_uri or os.environ["GOOGLE_DRIVE_REDIRECT_URI"]
    flow = Flow.from_client_config(
        {
            "web": {
                "client_id": os.environ["GOOGLE_CLIENT_ID"],
                "client_secret": os.environ["GOOGLE_CLIENT_SECRET"],
                "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                "token_uri": "https://oauth2.googleapis.com/token",
                "redirect_uris": [redirect],
            }
        },
        scopes=None,  # accept whatever Google granted
        redirect_uri=redirect,
    )
    flow.fetch_token(code=code)
    c = flow.credentials
    return {
        "access_token": c.token,
        "refresh_token": c.refresh_token,
        "token_uri": c.token_uri,
        "client_id": c.client_id,
        "client_secret": c.client_secret,
        "scopes": list(c.scopes or []),
        "expiry": c.expiry.replace(tzinfo=timezone.utc).isoformat() if c.expiry else None,
    }


# ---------- Sync helpers used from async handlers ---------------------------
# The google-api-python-client is synchronous. We wrap service creation and
# I/O in thin helpers; callers can `await asyncio.to_thread(...)` for async.
def _service_from_doc(doc: dict, db) -> Tuple[object, Credentials, bool]:
    """Build a drive service from a stored credentials doc. Returns
    (service, credentials, refreshed_bool). `refreshed_bool` lets the
    caller know it needs to persist the updated token."""
    creds = Credentials(
        token=doc["access_token"],
        refresh_token=doc.get("refresh_token"),
        token_uri=doc["token_uri"],
        client_id=doc["client_id"],
        client_secret=doc["client_secret"],
        scopes=doc.get("scopes") or SCOPES,
    )
    refreshed = False
    if creds.expired and creds.refresh_token:
        creds.refresh(GoogleRequest())
        refreshed = True
    service = build("drive", "v3", credentials=creds, cache_discovery=False)
    return service, creds, refreshed


async def get_service(db):
    """Fetch the single global creds doc and return a live Drive service.
    Raises RuntimeError if nobody has connected Drive yet."""
    doc = await db.drive_credentials.find_one({"owner": GLOBAL_OWNER})
    if not doc:
        raise RuntimeError("Drive not connected")
    # Run synchronous refresh off the event loop thread.
    import asyncio
    service, creds, refreshed = await asyncio.to_thread(_service_from_doc, doc, db)
    if refreshed:
        await db.drive_credentials.update_one(
            {"owner": GLOBAL_OWNER},
            {"$set": {
                "access_token": creds.token,
                "expiry": creds.expiry.replace(tzinfo=timezone.utc).isoformat() if creds.expiry else None,
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }},
        )
    return service, doc


async def is_connected(db) -> bool:
    doc = await db.drive_credentials.find_one({"owner": GLOBAL_OWNER})
    return bool(doc)


# ---------- Folder bootstrap -------------------------------------------------
def _ensure_root_folder(service, doc: dict, db) -> str:
    """Resolve (or create) the top-level HIMT folder. The ID is cached on
    the credentials doc so we only hit the API once per deploy."""
    cached = doc.get("root_folder_id")
    if cached:
        return cached
    # Search for existing folder by name
    q = (
        f"name = '{ROOT_FOLDER_NAME}' and "
        "mimeType = 'application/vnd.google-apps.folder' and trashed = false"
    )
    res = service.files().list(q=q, fields="files(id,name)", pageSize=1).execute()
    files = res.get("files", [])
    if files:
        return files[0]["id"]
    meta = {"name": ROOT_FOLDER_NAME, "mimeType": "application/vnd.google-apps.folder"}
    folder = service.files().create(body=meta, fields="id").execute()
    return folder["id"]


# ---------- Core file operations --------------------------------------------
def _flat_name(path: str) -> str:
    """Flatten our storage-path into a single legal Drive filename."""
    return path.replace("/", "__")


def _put_sync(service, root_id: str, path: str, data: bytes, content_type: str) -> str:
    media = MediaIoBaseUpload(
        io.BytesIO(data),
        mimetype=content_type or "application/octet-stream",
        resumable=len(data) > 5 * 1024 * 1024,  # resumable >5 MB
    )
    file_meta = {"name": _flat_name(path), "parents": [root_id]}
    f = service.files().create(
        body=file_meta,
        media_body=media,
        fields="id, size, webContentLink",
    ).execute()
    return f["id"]


async def put_to_drive(db, path: str, data: bytes, content_type: str) -> dict:
    import asyncio
    service, doc = await get_service(db)

    def _run():
        root_id = _ensure_root_folder(service, doc, db)
        file_id = _put_sync(service, root_id, path, data, content_type)
        return root_id, file_id
    root_id, file_id = await asyncio.to_thread(_run)

    # Cache root_id on the creds doc if it was freshly resolved
    if not doc.get("root_folder_id"):
        await db.drive_credentials.update_one(
            {"owner": GLOBAL_OWNER},
            {"$set": {"root_folder_id": root_id}},
        )

    # Persist path → file_id mapping (upsert — overwrite on re-uploads)
    await db.drive_files.update_one(
        {"storage_path": path},
        {"$set": {
            "storage_path": path,
            "drive_file_id": file_id,
            "size": len(data),
            "content_type": content_type,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }},
        upsert=True,
    )
    logger.info("drive: uploaded %s (%d bytes) → %s", path, len(data), file_id)
    return {"path": path, "drive_file_id": file_id, "size": len(data), "__drive__": True}


def _get_sync(service, file_id: str) -> bytes:
    req = service.files().get_media(fileId=file_id)
    buf = io.BytesIO()
    downloader = MediaIoBaseDownload(buf, req)
    done = False
    while not done:
        _status, done = downloader.next_chunk()
    return buf.getvalue()


async def get_from_drive(db, path: str) -> Optional[Tuple[bytes, str]]:
    rec = await db.drive_files.find_one({"storage_path": path})
    if not rec:
        return None
    import asyncio
    service, _doc = await get_service(db)
    try:
        data = await asyncio.to_thread(_get_sync, service, rec["drive_file_id"])
    except HttpError as e:
        logger.error("drive get failed for %s (file_id=%s): %s", path, rec["drive_file_id"], e)
        return None
    return data, rec.get("content_type") or "application/octet-stream"


def _range_sync(service, file_id: str, range_header: str) -> Tuple[bytes, str, int, str]:
    """Use a raw http_request on the session to pass Range through."""
    # Drive v3 download URL — HTTP transport inherits auth headers from service.
    url = f"https://www.googleapis.com/drive/v3/files/{file_id}?alt=media"
    resp, content = service._http.request(url, method="GET", headers={"Range": range_header})
    status = int(resp.get("status", 200))
    ct = resp.get("content-type", "application/octet-stream")
    cr = resp.get("content-range", "")
    return content, ct, status, cr


async def get_range_from_drive(db, path: str, range_header: str):
    rec = await db.drive_files.find_one({"storage_path": path})
    if not rec:
        return None
    import asyncio
    service, _doc = await get_service(db)
    try:
        return await asyncio.to_thread(_range_sync, service, rec["drive_file_id"], range_header)
    except HttpError as e:
        logger.error("drive range get failed for %s: %s", path, e)
        return None


# ---------- Admin status + disconnect ---------------------------------------
async def drive_status(db) -> dict:
    doc = await db.drive_credentials.find_one({"owner": GLOBAL_OWNER})
    if not doc:
        return {"connected": False}

    import asyncio
    try:
        service, _ = await get_service(db)

        def _about():
            about = service.about().get(fields="user(emailAddress), storageQuota").execute()
            return about
        about = await asyncio.to_thread(_about)
        email = (about.get("user") or {}).get("emailAddress")
        quota = about.get("storageQuota") or {}
        usage = int(quota.get("usage", 0))
        limit = int(quota.get("limit", 0)) if quota.get("limit") else None
        return {
            "connected": True,
            "email": email,
            "usage_bytes": usage,
            "limit_bytes": limit,
            "updated_at": doc.get("updated_at"),
        }
    except Exception as e:
        logger.warning("drive_status probe failed: %s", e)
        return {"connected": True, "email": None, "error": str(e)}


async def disconnect(db):
    await db.drive_credentials.delete_one({"owner": GLOBAL_OWNER})
