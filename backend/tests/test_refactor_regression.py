"""Refactor regression test suite.

Covers the post-refactor surface that is not already covered by the other
suites:
  1. /api/ root
  2. /api/admin/docs/student-instructions + /api/admin/docs/admin-manual
  3. /api/public/env-scan/{token} + /api/public/env-scan/{token}/upload
  4. GET /api/student/attempt/{id}/env-scan-handoff + status
  5. GET /api/files/{path} auth
  6. WebSocket /api/ws/admin/live-progress/{test_id}
  7. Idempotent POST /api/student/attempt/start (same attempt twice)
"""
import asyncio
import io
import json
import os
import uuid

import pytest
import requests
import websockets

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
assert BASE_URL, "REACT_APP_BACKEND_URL must be set"
API = f"{BASE_URL}/api"
WS_URL = BASE_URL.replace("https://", "wss://").replace("http://", "ws://") + "/api"

ADMIN_EMAIL = "admin@himt.edu"
ADMIN_PASSWORD = "himt12345"


# ---------- Shared fixtures ----------
@pytest.fixture(scope="module")
def admin_token():
    r = requests.post(f"{API}/admin/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD}, timeout=15)
    assert r.status_code == 200, r.text
    return r.json()["token"]


@pytest.fixture(scope="module")
def admin_headers(admin_token):
    return {"Authorization": f"Bearer {admin_token}"}


@pytest.fixture(scope="module")
def test_with_invite(admin_headers):
    """Create a disposable test + 1 question + 1 invite, return dict."""
    tpayload = {
        "title": f"TEST_REFACTOR_{uuid.uuid4().hex[:6]}",
        "description": "refactor regression",
        "question_count": 1,
        "ttr_seconds": 3,
        "answer_duration_seconds": 20,
        "total_duration_minutes": 15,
        "proctoring_enabled": True,
        "proctoring_config": {
            "id_ocr": False,
            "env_scan": True,
            "face_tracking": True,
            "gaze_tracking": True,
            "audio_monitoring": True,
            "screen_share": True,
            "tab_switch_detection": True,
            "copy_paste_blocking": True,
        },
    }
    r = requests.post(f"{API}/admin/tests", json=tpayload, headers=admin_headers, timeout=30)
    assert r.status_code == 200, r.text
    t = r.json()

    r = requests.post(
        f"{API}/admin/tests/{t['id']}/questions",
        json={
            "text": "What is the full form of HIMT?",
            "key_concepts": ["nautical"],
            "ideal_answer": "Human institute of maritime training",
            "max_score": 10,
        },
        headers=admin_headers, timeout=15,
    )
    assert r.status_code == 200, r.text

    r = requests.post(
        f"{API}/admin/tests/{t['id']}/invite",
        json={"email": f"TEST_refactor_{uuid.uuid4().hex[:6]}@ex.com", "student_name": "Refactor Alpha"},
        headers=admin_headers, timeout=15,
    )
    assert r.status_code == 200, r.text
    return {"test": t, "invite": r.json()}


# ---------- 1. Root ----------
class TestRoot:
    def test_api_root(self):
        r = requests.get(f"{API}/", timeout=15)
        assert r.status_code == 200


# ---------- 2. Admin docs ----------
class TestAdminDocs:
    def test_student_instructions_requires_auth(self):
        r = requests.get(f"{API}/admin/docs/student-instructions", timeout=15)
        assert r.status_code == 401

    def test_student_instructions_html(self, admin_headers):
        r = requests.get(f"{API}/admin/docs/student-instructions", headers=admin_headers, timeout=15)
        assert r.status_code == 200
        ct = r.headers.get("content-type", "")
        assert "html" in ct.lower() or "text" in ct.lower(), ct
        assert len(r.content) > 500

    def test_admin_manual_requires_auth(self):
        r = requests.get(f"{API}/admin/docs/admin-manual", timeout=15)
        assert r.status_code == 401

    def test_admin_manual_html(self, admin_headers):
        r = requests.get(f"{API}/admin/docs/admin-manual", headers=admin_headers, timeout=15)
        assert r.status_code == 200
        assert len(r.content) > 500


# ---------- 3. Public env-scan ----------
class TestPublicEnvScan:
    def test_unknown_handoff_404(self):
        r = requests.get(f"{API}/public/env-scan/does-not-exist-token", timeout=15)
        assert r.status_code in (404, 400)

    def test_upload_unknown_handoff_404(self):
        # Dummy file
        files = {"file": ("scan.webm", b"dummy", "video/webm")}
        r = requests.post(f"{API}/public/env-scan/does-not-exist-token/upload", files=files, timeout=15)
        assert r.status_code in (404, 400)


# ---------- 4. Env-scan handoff student flow ----------
class TestEnvScanHandoffFlow:
    def test_create_handoff_and_public_retrieve(self, test_with_invite):
        jwt_token = test_with_invite["invite"]["jwt"]
        # Start attempt
        r = requests.post(f"{API}/student/attempt/start", headers={"Authorization": f"Bearer {jwt_token}"}, timeout=15)
        assert r.status_code == 200, r.text
        attempt = r.json()
        aid = attempt["id"]

        # Student creates handoff
        r = requests.post(f"{API}/student/attempt/{aid}/env-scan-handoff", headers={"Authorization": f"Bearer {jwt_token}"}, timeout=15)
        assert r.status_code == 200, r.text
        handoff = r.json()
        assert "handoff_token" in handoff or "token" in handoff or "qr_url" in handoff, handoff
        tok = handoff.get("handoff_token") or handoff.get("token")
        assert tok, handoff

        # Public retrieve
        r = requests.get(f"{API}/public/env-scan/{tok}", timeout=15)
        assert r.status_code == 200, r.text
        pub = r.json()
        # Public view intentionally minimal — must expose enough for the
        # mobile page to render (student_name + status) but no admin PII.
        assert "status" in pub and "student_name" in pub, pub

        # Poll status (auth)
        r = requests.get(f"{API}/student/attempt/{aid}/env-scan-status", headers={"Authorization": f"Bearer {jwt_token}"}, timeout=15)
        assert r.status_code == 200, r.text
        st = r.json()
        assert "received" in st or "status" in st


# ---------- 5. Files endpoint auth ----------
class TestFilesAuth:
    def test_files_requires_auth(self):
        r = requests.get(f"{API}/files/doesnotexist.bin", timeout=15, allow_redirects=False)
        # must be 401 (missing auth), not 404 before auth
        assert r.status_code in (401, 403), f"Expected 401/403 got {r.status_code}"


# ---------- 6. Idempotent attempt start ----------
class TestIdempotentStart:
    def test_two_starts_return_same_attempt(self, admin_headers, test_with_invite):
        # Use a fresh invite to not collide with other tests
        tid = test_with_invite["test"]["id"]
        r = requests.post(
            f"{API}/admin/tests/{tid}/invite",
            json={"email": f"TEST_idem_{uuid.uuid4().hex[:6]}@ex.com", "student_name": "Idem"},
            headers=admin_headers, timeout=15,
        )
        jwt_token = r.json()["jwt"]

        r1 = requests.post(f"{API}/student/attempt/start", headers={"Authorization": f"Bearer {jwt_token}"}, timeout=15)
        assert r1.status_code == 200
        a1 = r1.json()
        r2 = requests.post(f"{API}/student/attempt/start", headers={"Authorization": f"Bearer {jwt_token}"}, timeout=15)
        assert r2.status_code == 200
        a2 = r2.json()
        assert a1["id"] == a2["id"], "Idempotency broken: two different attempts created for same token"


# ---------- 7. WebSocket live-progress ----------
class TestWebSocketLiveProgress:
    @pytest.mark.asyncio
    async def test_ws_valid_admin_jwt(self, admin_token, test_with_invite):
        tid = test_with_invite["test"]["id"]
        url = f"{WS_URL}/ws/admin/live-progress/{tid}?token={admin_token}"
        try:
            async with websockets.connect(url, open_timeout=10, close_timeout=5) as ws:
                msg = await asyncio.wait_for(ws.recv(), timeout=6)
                data = json.loads(msg)
                assert data.get("test_id") == tid or "active" in data or "in_progress" in data or "attempts" in data, data
        except Exception as e:
            pytest.fail(f"WS connect failed: {e}")

    @pytest.mark.asyncio
    async def test_ws_rejects_invalid_token(self, test_with_invite):
        tid = test_with_invite["test"]["id"]
        url = f"{WS_URL}/ws/admin/live-progress/{tid}?token=not-a-real-jwt"
        closed = False
        try:
            async with websockets.connect(url, open_timeout=10, close_timeout=5) as ws:
                try:
                    await asyncio.wait_for(ws.recv(), timeout=3)
                except Exception:
                    closed = True
        except Exception:
            closed = True
        assert closed, "WS should reject invalid token"

    @pytest.mark.asyncio
    async def test_ws_rejects_student_token(self, test_with_invite):
        student_jwt = test_with_invite["invite"]["jwt"]
        tid = test_with_invite["test"]["id"]
        url = f"{WS_URL}/ws/admin/live-progress/{tid}?token={student_jwt}"
        closed = False
        try:
            async with websockets.connect(url, open_timeout=10, close_timeout=5) as ws:
                try:
                    await asyncio.wait_for(ws.recv(), timeout=3)
                except Exception:
                    closed = True
        except Exception:
            closed = True
        assert closed, "WS should reject student token"
