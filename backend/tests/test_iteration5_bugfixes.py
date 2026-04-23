"""HIMT backend iteration 5 bug-fix verification.

Covers four independent fixes:
  (1) POST /api/admin/attempts/bulk-delete — auth, validation, cascade to answers + env_scan_handoffs + token reset.
  (2) POST /api/student/attempt/{id}/answer — three transcription paths (browser / audio-only / skipped)
      and guarantee no litellm stack trace text leaks into the stored/returned transcription.
  (3) GET /api/admin/attempts/{id} — must include env_scan_video_path (string|null) and env_scan_paths (array).
  (4) GET /api/admin/attempts list — no _id leakage + regression endpoints still 200.
  (5) Submission flow — /submit grades no_transcript answers as 0 with friendly feedback (NOT litellm trace).
  (6) Regression: /api/admin/tests, /api/admin/tests/{id}/ranksheet, /api/admin/tests/{id}/invites all 200.
"""
import io
import os
import time
import uuid

import pytest
import requests

BASE_URL = os.environ.get(
    "REACT_APP_BACKEND_URL",
    "https://secure-exam-voice-1.preview.emergentagent.com",
).rstrip("/")
API = f"{BASE_URL}/api"

ADMIN_EMAIL = "admin@himt.edu"
ADMIN_PASSWORD = "himt12345"


# ---------- Fixtures ----------
@pytest.fixture(scope="module")
def admin_token():
    r = requests.post(
        f"{API}/admin/login",
        json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD},
        timeout=30,
    )
    assert r.status_code == 200, f"Admin login failed: {r.status_code} {r.text}"
    return r.json()["token"]


@pytest.fixture(scope="module")
def admin_headers(admin_token):
    return {"Authorization": f"Bearer {admin_token}"}


@pytest.fixture(scope="module")
def test_with_qs(admin_headers):
    """Create one dedicated test with 2 questions for this module."""
    payload = {
        "title": f"TEST_ITER5_{uuid.uuid4().hex[:6]}",
        "description": "iteration5 bugfix",
        "question_count": 2,
        "ttr_seconds": 3,
        "answer_duration_seconds": 20,
        "total_duration_minutes": 15,
        "proctoring_enabled": True,
    }
    r = requests.post(f"{API}/admin/tests", json=payload, headers=admin_headers, timeout=30)
    assert r.status_code == 200, r.text
    t = r.json()
    qs = []
    for i in range(2):
        rq = requests.post(
            f"{API}/admin/tests/{t['id']}/questions",
            json={
                "text": f"ITER5 Q{i+1}: explain DNS sponsorship",
                "key_concepts": ["DNS", "sponsor"],
                "ideal_answer": "DNS is Directorate of Nautical Sciences sponsorship.",
                "max_score": 10,
            },
            headers=admin_headers,
            timeout=30,
        )
        assert rq.status_code == 200, rq.text
        qs.append(rq.json())
    yield {"test": t, "questions": qs}
    # teardown — delete test
    try:
        requests.delete(f"{API}/admin/tests/{t['id']}", headers=admin_headers, timeout=15)
    except Exception:
        pass


def _new_invite(admin_headers, test_id, name="TEST_ITER5"):
    r = requests.post(
        f"{API}/admin/tests/{test_id}/invite",
        json={"email": f"TEST_iter5_{uuid.uuid4().hex[:6]}@ex.com", "student_name": name},
        headers=admin_headers,
        timeout=30,
    )
    assert r.status_code == 200, r.text
    return r.json()


def _start_attempt(jwt):
    hdr = {"Authorization": f"Bearer {jwt}"}
    r = requests.post(f"{API}/student/attempt/start", headers=hdr, timeout=30)
    assert r.status_code == 200, r.text
    return r.json(), hdr


# ---------- (1) Bulk delete attempts ----------
class TestBulkDeleteAttempts:
    def test_requires_auth(self):
        r = requests.post(f"{API}/admin/attempts/bulk-delete", json={"ids": ["x"]}, timeout=15)
        assert r.status_code in (401, 403), f"expected 401/403 without auth, got {r.status_code}"

    def test_rejects_bad_admin_token(self):
        r = requests.post(
            f"{API}/admin/attempts/bulk-delete",
            json={"ids": ["x"]},
            headers={"Authorization": "Bearer not.a.valid.jwt"},
            timeout=15,
        )
        assert r.status_code in (401, 403), f"expected 401/403 for bad token, got {r.status_code}"

    def test_rejects_student_token(self, admin_headers, test_with_qs):
        inv = _new_invite(admin_headers, test_with_qs["test"]["id"])
        r = requests.post(
            f"{API}/admin/attempts/bulk-delete",
            json={"ids": ["x"]},
            headers={"Authorization": f"Bearer {inv['jwt']}"},
            timeout=15,
        )
        assert r.status_code in (401, 403), f"student JWT should not be accepted, got {r.status_code}"

    def test_empty_ids_400(self, admin_headers):
        r = requests.post(
            f"{API}/admin/attempts/bulk-delete",
            json={"ids": []},
            headers=admin_headers,
            timeout=15,
        )
        assert r.status_code == 400, r.text

    def test_missing_ids_400(self, admin_headers):
        r = requests.post(
            f"{API}/admin/attempts/bulk-delete",
            json={},
            headers=admin_headers,
            timeout=15,
        )
        assert r.status_code == 400, r.text

    def test_cascade_delete_and_token_reset(self, admin_headers, test_with_qs):
        """Create 2 attempts, each with 1 answer, then bulk-delete and verify cascade."""
        tid = test_with_qs["test"]["id"]
        qid = test_with_qs["questions"][0]["id"]

        created = []
        for _ in range(2):
            inv = _new_invite(admin_headers, tid)
            attempt, hdr = _start_attempt(inv["jwt"])
            # submit one skipped answer so there's an answer row to cascade
            r = requests.post(
                f"{API}/student/attempt/{attempt['id']}/answer",
                data={"question_id": qid, "skipped": "true", "duration_seconds": "0"},
                headers=hdr,
                timeout=30,
            )
            assert r.status_code == 200, r.text
            created.append({"attempt_id": attempt["id"], "token_id": attempt["token_id"]})

        ids = [c["attempt_id"] for c in created]

        # Pre-check: tokens are marked is_used=True after start
        inv_list = requests.get(
            f"{API}/admin/tests/{tid}/invites", headers=admin_headers, timeout=15
        ).json()
        used_before = {i["id"]: i["is_used"] for i in inv_list if i["id"] in [c["token_id"] for c in created]}
        assert all(used_before.values()), f"tokens should be used before delete: {used_before}"

        # Bulk delete
        r = requests.post(
            f"{API}/admin/attempts/bulk-delete",
            json={"ids": ids},
            headers=admin_headers,
            timeout=30,
        )
        assert r.status_code == 200, r.text
        body = r.json()
        for k in ("deleted_attempts", "deleted_answers", "deleted_env_scan_handoffs", "reset_tokens"):
            assert k in body, f"missing key {k} in {body}"
        assert body["deleted_attempts"] == 2, body
        assert body["deleted_answers"] >= 2, body  # at least one per attempt
        assert body["reset_tokens"] == 2, body

        # Verify attempts gone
        all_attempts = requests.get(
            f"{API}/admin/attempts", params={"test_id": tid}, headers=admin_headers, timeout=15
        ).json()
        remaining = [a for a in all_attempts if a["id"] in ids]
        assert remaining == [], f"attempts should be gone: {remaining}"

        # Verify tokens reset to is_used=False
        inv_list2 = requests.get(
            f"{API}/admin/tests/{tid}/invites", headers=admin_headers, timeout=15
        ).json()
        used_after = {i["id"]: i["is_used"] for i in inv_list2 if i["id"] in [c["token_id"] for c in created]}
        assert all(v is False for v in used_after.values()), f"tokens not reset: {used_after}"


# ---------- (2) Answer transcription paths ----------
class TestAnswerTranscriptionPaths:
    def _fresh_attempt(self, admin_headers, test_with_qs):
        inv = _new_invite(admin_headers, test_with_qs["test"]["id"])
        return _start_attempt(inv["jwt"])

    def test_audio_only_no_whisper_friendly_message(self, admin_headers, test_with_qs):
        """Upload audio without client_transcription — must NOT call Whisper and must
        persist a friendly message (no litellm stack trace)."""
        attempt, hdr = self._fresh_attempt(admin_headers, test_with_qs)
        qid = test_with_qs["questions"][0]["id"]
        fake = io.BytesIO(b"\x1a\x45\xdf\xa3" + b"\x00" * 200)
        files = {"file": ("answer.webm", fake, "audio/webm")}
        data = {"question_id": qid, "skipped": "false", "duration_seconds": "4.0"}
        r = requests.post(
            f"{API}/student/attempt/{attempt['id']}/answer",
            data=data, files=files, headers=hdr, timeout=30,
        )
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["skipped"] is False
        assert body["audio_path"] is not None
        assert body.get("transcription_status") == "no_transcript", body
        assert body.get("transcription_source") == "audio_only", body
        transcript = body.get("transcription") or ""
        assert transcript.startswith("[No live transcript"), transcript
        # Must NOT leak any litellm error text
        for bad in ("litellm", "AuthenticationError", "Traceback", "Invalid API Key"):
            assert bad.lower() not in transcript.lower(), f"leaked stack trace text '{bad}': {transcript}"

        # Poll briefly — server must NOT flip it to 'failed' with a litellm trace.
        time.sleep(3)
        rr = requests.get(
            f"{API}/admin/attempts/{attempt['id']}", headers=admin_headers, timeout=15
        )
        assert rr.status_code == 200
        ans = next((a for a in rr.json()["answers"] if a["id"] == body["id"]), None)
        assert ans is not None
        assert ans.get("transcription_status") == "no_transcript", ans
        ptranscript = ans.get("transcription") or ""
        for bad in ("litellm", "AuthenticationError", "Traceback", "Invalid API Key"):
            assert bad.lower() not in ptranscript.lower(), f"admin-side stack trace leak: {ptranscript}"

    def test_browser_transcript_persisted(self, admin_headers, test_with_qs):
        attempt, hdr = self._fresh_attempt(admin_headers, test_with_qs)
        qid = test_with_qs["questions"][0]["id"]
        sample_text = "DNS is the Directorate of Nautical Sciences sponsorship program."
        fake = io.BytesIO(b"\x1a\x45\xdf\xa3" + b"\x00" * 50)
        files = {"file": ("answer.webm", fake, "audio/webm")}
        data = {
            "question_id": qid,
            "skipped": "false",
            "duration_seconds": "6.5",
            "client_transcription": sample_text,
        }
        r = requests.post(
            f"{API}/student/attempt/{attempt['id']}/answer",
            data=data, files=files, headers=hdr, timeout=30,
        )
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["transcription_status"] == "done", body
        assert body["transcription_source"] == "browser", body
        assert body["transcription"] == sample_text

    def test_skipped_answer(self, admin_headers, test_with_qs):
        attempt, hdr = self._fresh_attempt(admin_headers, test_with_qs)
        qid = test_with_qs["questions"][0]["id"]
        r = requests.post(
            f"{API}/student/attempt/{attempt['id']}/answer",
            data={"question_id": qid, "skipped": "true", "duration_seconds": "0"},
            headers=hdr, timeout=30,
        )
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["skipped"] is True
        assert body["audio_path"] is None
        assert body["transcription_status"] == "skipped", body


# ---------- (3) Admin attempt detail exposes env_scan fields ----------
class TestAdminAttemptEnvScan:
    def test_get_attempt_has_env_scan_fields(self, admin_headers, test_with_qs):
        inv = _new_invite(admin_headers, test_with_qs["test"]["id"])
        attempt, _hdr = _start_attempt(inv["jwt"])
        r = requests.get(
            f"{API}/admin/attempts/{attempt['id']}", headers=admin_headers, timeout=15
        )
        assert r.status_code == 200, r.text
        a = r.json()
        # Top-level keys required by admin grade UI
        assert "env_scan_video_path" in a, f"missing env_scan_video_path: {list(a.keys())}"
        assert "env_scan_paths" in a, f"missing env_scan_paths: {list(a.keys())}"
        # Default shape: video path nullable, paths list
        assert a["env_scan_video_path"] is None or isinstance(a["env_scan_video_path"], str)
        assert isinstance(a["env_scan_paths"], list)


# ---------- (4) List attempts — no _id leakage ----------
class TestAdminAttemptsList:
    def test_no_objectid_leak(self, admin_headers, test_with_qs):
        _new_invite(admin_headers, test_with_qs["test"]["id"])
        r = requests.get(f"{API}/admin/attempts", headers=admin_headers, timeout=15)
        assert r.status_code == 200
        items = r.json()
        assert isinstance(items, list)
        for it in items:
            assert "_id" not in it, f"Mongo _id leaked in list: {it.get('_id')}"


# ---------- (5) Submit flow grades no_transcript answers as 0 with friendly feedback ----------
class TestSubmitNoTranscriptGrading:
    def test_submit_no_transcript_answer_graded_zero(self, admin_headers, test_with_qs):
        """End-to-end: create attempt, post an audio-only answer (no_transcript), submit,
        poll until graded, verify ai_score==0 and ai_feedback does NOT contain litellm trace."""
        tid = test_with_qs["test"]["id"]
        qids = [q["id"] for q in test_with_qs["questions"]]
        inv = _new_invite(admin_headers, tid)
        attempt, hdr = _start_attempt(inv["jwt"])

        # Q1: audio-only (no_transcript path)
        fake = io.BytesIO(b"\x1a\x45\xdf\xa3" + b"\x00" * 200)
        files = {"file": ("answer.webm", fake, "audio/webm")}
        r = requests.post(
            f"{API}/student/attempt/{attempt['id']}/answer",
            data={"question_id": qids[0], "skipped": "false", "duration_seconds": "3"},
            files=files, headers=hdr, timeout=30,
        )
        assert r.status_code == 200, r.text

        # Q2: skipped
        r2 = requests.post(
            f"{API}/student/attempt/{attempt['id']}/answer",
            data={"question_id": qids[1], "skipped": "true", "duration_seconds": "0"},
            headers=hdr, timeout=30,
        )
        assert r2.status_code == 200, r2.text

        # Submit
        t0 = time.time()
        s = requests.post(
            f"{API}/student/attempt/{attempt['id']}/submit", headers=hdr, timeout=30
        )
        assert s.status_code == 200, s.text
        assert time.time() - t0 < 10  # background grading returns fast

        # Poll status → submitted
        deadline = time.time() + 90
        final_status = None
        while time.time() < deadline:
            rs = requests.get(
                f"{API}/student/attempt/{attempt['id']}/status", headers=hdr, timeout=15
            )
            assert rs.status_code == 200
            sb = rs.json()
            if sb["status"] == "submitted":
                final_status = sb
                break
            time.sleep(2)
        assert final_status is not None, "grading never completed"

        # Admin view — check answer grading
        ad = requests.get(
            f"{API}/admin/attempts/{attempt['id']}", headers=admin_headers, timeout=15
        )
        assert ad.status_code == 200
        ans_list = ad.json()["answers"]
        no_transcript_ans = [a for a in ans_list if a.get("transcription_status") == "no_transcript"]
        skipped_ans = [a for a in ans_list if a.get("skipped")]
        assert len(no_transcript_ans) >= 1
        assert len(skipped_ans) >= 1

        for a in no_transcript_ans + skipped_ans:
            assert a.get("ai_score") == 0 or a.get("ai_score") == 0.0, a
            fb = (a.get("ai_feedback") or "").lower()
            assert "no answer provided" in fb or "transcription unavailable" in fb, a.get("ai_feedback")
            # Must not contain any litellm/traceback text
            for bad in ("litellm", "authenticationerror", "traceback", "invalid api key", "grade error"):
                assert bad not in fb, f"stack trace leaked in ai_feedback: {a.get('ai_feedback')}"


# ---------- (6) Regression: tests / ranksheet / invites still 200 ----------
class TestRegressionEndpoints:
    def test_admin_tests_list(self, admin_headers):
        r = requests.get(f"{API}/admin/tests", headers=admin_headers, timeout=15)
        assert r.status_code == 200
        assert isinstance(r.json(), list)

    def test_admin_ranksheet(self, admin_headers, test_with_qs):
        r = requests.get(
            f"{API}/admin/tests/{test_with_qs['test']['id']}/ranksheet",
            headers=admin_headers, timeout=15,
        )
        assert r.status_code == 200
        assert "rows" in r.json()

    def test_admin_invites(self, admin_headers, test_with_qs):
        r = requests.get(
            f"{API}/admin/tests/{test_with_qs['test']['id']}/invites",
            headers=admin_headers, timeout=15,
        )
        assert r.status_code == 200
        assert isinstance(r.json(), list)
