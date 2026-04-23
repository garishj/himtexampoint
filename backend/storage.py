"""Emergent Object Storage wrapper for HIMT."""
import os
import logging
import requests
from typing import Tuple

logger = logging.getLogger(__name__)

STORAGE_URL = os.environ.get(
    "STORAGE_URL",
    "https://integrations.emergentagent.com/objstore/api/v1/storage",
)
_storage_key: str | None = None


def init_storage() -> str:
    """Call once at startup. Returns reusable storage_key."""
    global _storage_key
    if _storage_key:
        return _storage_key
    emergent_key = os.environ.get("EMERGENT_LLM_KEY")
    if not emergent_key:
        raise RuntimeError("EMERGENT_LLM_KEY not set")
    resp = requests.post(
        f"{STORAGE_URL}/init",
        json={"emergent_key": emergent_key},
        timeout=30,
    )
    resp.raise_for_status()
    _storage_key = resp.json()["storage_key"]
    logger.info("Emergent Object Storage initialized")
    return _storage_key


def put_object(path: str, data: bytes, content_type: str) -> dict:
    key = init_storage()
    resp = requests.put(
        f"{STORAGE_URL}/objects/{path}",
        headers={"X-Storage-Key": key, "Content-Type": content_type},
        data=data,
        timeout=180,
    )
    resp.raise_for_status()
    return resp.json()


def get_object(path: str) -> Tuple[bytes, str]:
    key = init_storage()
    resp = requests.get(
        f"{STORAGE_URL}/objects/{path}",
        headers={"X-Storage-Key": key},
        timeout=120,
    )
    resp.raise_for_status()
    return resp.content, resp.headers.get("Content-Type", "application/octet-stream")


def get_object_range(path: str, range_header: str):
    """Passes a client Range header through to the storage backend so the
    storage server serves only the requested bytes. Returns a tuple of
    (bytes, content_type, status_code, content_range). If the backend
    doesn't honor Range (status 200), caller is responsible for slicing
    locally. Keeps the admin-side `<video>` scrubber responsive even on
    30+ MB session recordings without loading the full blob per click."""
    key = init_storage()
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
