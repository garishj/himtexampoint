"""Google Drive storage backend for HIMT.

Supports TWO auth modes (chosen at connect-time by the admin):

1. **OAuth2 user-delegated** — admin clicks "Login with Google" in the
   Admin Dashboard, grants drive.file, refresh-token persisted.
2. **Service account** — admin uploads a service-account JSON key
   (from Google Cloud Console → IAM → Service Accounts) and tells us
   the Drive folder ID where files should go. No consent screen, no
   OAuth redirect URIs, no scope wrestling. By far the simplest path
   for Workspace deployments.

Both modes share the same downstream API surface: `put_to_drive`,
`get_from_drive`, `get_range_from_drive`, `drive_status`,
`disconnect`, `is_connected`. Callers don't care which was chosen.
"""
import os
import io
import logging
from datetime import datetime, timezone
from typing import Optional, Tuple

# Allow Google to return broader scopes than requested (e.g. drive when we
# asked for drive.file) without the requests-oauthlib library raising
# TokenUpdated.  Must be set before any oauthlib import.
os.environ.setdefault("OAUTHLIB_RELAX_TOKEN_SCOPE", "1")

from google.oauth2.credentials import Credentials
from google.oauth2.service_account import Credentials as SAcreds
from google.auth.transport.requests import Request as GoogleRequest
from google_auth_oauthlib.flow import Flow
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseUpload, MediaIoBaseDownload
from googleapiclient.errors import HttpError

logger = logging.getLogger(__name__)

SCOPES = ["https://www.googleapis.com/auth/drive.file"]
ROOT_FOLDER_NAME = "HIMT Exam Recordings"
# Sentinel owner value — all recordings live in the one admin's Drive.
GLOBAL_OWNER = "global"
# Auth-mode tags stored on the credentials doc.
MODE_OAUTH = "oauth"
MODE_SA = "service_account"


# ---------- OAuth flow helpers ----------------------------------------------
def _flow(redirect_uri: Optional[str] = None,
          client_id: Optional[str] = None,
          client_secret: Optional[str] = None) -> Flow:
    """Build an OAuth2 Flow.  client_id / client_secret come from the caller
    (loaded from MongoDB by the async route handler) with env-var fallback so
    the function still works during local dev without a DB round-trip."""
    cid = client_id or os.environ.get("GOOGLE_CLIENT_ID", "")
    cs  = client_secret or os.environ.get("GOOGLE_CLIENT_SECRET", "")
    redirect = redirect_uri or os.environ.get("GOOGLE_DRIVE_REDIRECT_URI", "")
    if not (cid and cs and redirect):
        raise RuntimeError(
            "Google Drive credentials not configured. "
            "Please enter your Client ID and Secret in the Admin Dashboard "
            "→ Connect Drive → OAuth Setup."
        )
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


def build_authorization_url(state: str,
                             redirect_uri: Optional[str] = None,
                             client_id: Optional[str] = None,
                             client_secret: Optional[str] = None) -> str:
    flow = _flow(redirect_uri=redirect_uri, client_id=client_id, client_secret=client_secret)
    url, _state = flow.authorization_url(
        access_type="offline",
        include_granted_scopes="true",
        prompt="consent",   # force refresh_token every time
        state=state,
    )
    return url


def exchange_code(code: str,
                  redirect_uri: Optional[str] = None,
                  client_id: Optional[str] = None,
                  client_secret: Optional[str] = None) -> dict:
    """Exchange an auth code for tokens. client_id/client_secret are injected
    by the async route handler from MongoDB so this works without env vars."""
    cid = client_id or os.environ.get("GOOGLE_CLIENT_ID", "")
    cs  = client_secret or os.environ.get("GOOGLE_CLIENT_SECRET", "")
    redirect = redirect_uri or os.environ.get("GOOGLE_DRIVE_REDIRECT_URI", "")
    flow = Flow.from_client_config(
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
    try:
        flow.fetch_token(code=code)
    except Exception as e:
        # requests-oauthlib raises TokenUpdated when Google returns broader
        # scopes than requested.  The token IS valid — extract it directly.
        token = getattr(e, "token", None)
        if token and token.get("access_token"):
            logger.info("drive exchange_code: scope relaxed (%s), proceeding", e)
            raw_scope = token.get("scope", "")
            return {
                "access_token": token["access_token"],
                "refresh_token": token.get("refresh_token"),
                "token_uri": "https://oauth2.googleapis.com/token",
                "client_id": cid,
                "client_secret": cs,
                "scopes": [s for s in raw_scope.split() if s] or SCOPES,
                "expiry": None,
            }
        raise
    c = flow.credentials
    granted_scopes = list(c.scopes or [])
    if not granted_scopes:
        raw_scope = getattr(flow.oauth2session, "token", {}).get("scope", "")
        granted_scopes = [s for s in raw_scope.split() if s]
    return {
        "access_token": c.token,
        "refresh_token": c.refresh_token,
        "token_uri": c.token_uri,
        "client_id": c.client_id,
        "client_secret": c.client_secret,
        "scopes": granted_scopes,
        "expiry": c.expiry.replace(tzinfo=timezone.utc).isoformat() if c.expiry else None,
    }


async def get_oauth_credentials(db) -> dict:
    """Return {client_id, client_secret} from DB, falling back to env vars."""
    doc = await db.drive_oauth_config.find_one({"_id": "global"})
    if doc and doc.get("client_id") and doc.get("client_secret"):
        return {"client_id": doc["client_id"], "client_secret": doc["client_secret"]}
    return {
        "client_id": os.environ.get("GOOGLE_CLIENT_ID", ""),
        "client_secret": os.environ.get("GOOGLE_CLIENT_SECRET", ""),
    }


def save_service_account(db_coll, key_json: dict, folder_id: str, connected_by: str):
    """Persist a service-account key + a shared-folder ID as the active
    Drive credentials. Returns the client_email for the UI to confirm."""
    client_email = key_json.get("client_email")
    if not client_email or not key_json.get("private_key"):
        raise ValueError("Invalid service account JSON — missing client_email or private_key")
    return {
        "owner": GLOBAL_OWNER,
        "mode": MODE_SA,
        "service_account_json": key_json,
        "root_folder_id": folder_id,
        "client_email": client_email,
        "connected_by": connected_by,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }


# ---------- Sync helpers used from async handlers ---------------------------
def _service_from_doc(doc: dict, db) -> Tuple[object, object, bool]:
    """Build a Drive service from a stored credentials doc (OAuth OR
    service account). Returns (service, credentials, refreshed_bool)."""
    mode = doc.get("mode", MODE_OAUTH)
    refreshed = False
    if mode == MODE_SA:
        creds = SAcreds.from_service_account_info(
            doc["service_account_json"], scopes=SCOPES,
        )
        # Service accounts auto-refresh transparently; no refresh bookkeeping.
    else:
        creds = Credentials(
            token=doc["access_token"],
            refresh_token=doc.get("refresh_token"),
            token_uri=doc["token_uri"],
            client_id=doc["client_id"],
            client_secret=doc["client_secret"],
            scopes=doc.get("scopes") or SCOPES,
        )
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
    """Resolve (or create) the top-level HIMT folder. For service-account
    mode the folder_id is explicitly set by the admin at connect time and
    never re-resolved. For OAuth mode we search/create by name."""
    cached = doc.get("root_folder_id")
    if cached:
        return cached
    if doc.get("mode") == MODE_SA:
        # Service accounts have their own (empty) Drive by default — they
        # can ONLY write to a folder that the admin shared with them. If
        # the doc reaches here without a folder_id, the admin skipped the
        # share step. Fail loudly.
        raise RuntimeError(
            "Service account has no root folder. The admin must share a "
            "Drive folder with the service account email and set its "
            "folder ID during setup."
        )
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
        mode = doc.get("mode", MODE_OAUTH)

        def _about():
            about = service.about().get(fields="user(emailAddress), storageQuota").execute()
            return about
        about = await asyncio.to_thread(_about)
        email = (about.get("user") or {}).get("emailAddress") or doc.get("client_email")
        quota = about.get("storageQuota") or {}
        # Service accounts report their OWN 15 GB quota (not the shared
        # folder's owning account's quota). Surface the owning-folder's
        # context instead so the admin sees useful info.
        usage = int(quota.get("usage", 0))
        limit = int(quota.get("limit", 0)) if quota.get("limit") else None
        return {
            "connected": True,
            "mode": mode,
            "email": email,
            "usage_bytes": usage,
            "limit_bytes": limit,
            "root_folder_id": doc.get("root_folder_id"),
            "updated_at": doc.get("updated_at"),
        }
    except Exception as e:
        logger.warning("drive_status probe failed: %s", e)
        return {"connected": True, "email": doc.get("client_email"), "error": str(e)}


async def disconnect(db):
    await db.drive_credentials.delete_one({"owner": GLOBAL_OWNER})
