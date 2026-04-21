"""Regression tests for chunked recording uploads + server-side finalize.

Context: test-takers reported "webcam/screen recording not displayed in admin
portal" because the pre-existing implementation uploaded one monolithic
blob (often hundreds of MB) at submit time — any network blip, tab close,
or MediaRecorder glitch meant the entire session was lost.

Fix: `ChunkedRecorder` now flushes a chunk every ~5s via `onChunk`, each
chunk is POSTed to `/recording-chunk`, and at submit time the client calls
`/recording-finalize` which concatenates all chunks into a single .webm
and sets `{kind}_recording_path`.

These tests drive that new path end-to-end.
"""
import os
import uuid

import pytest
import requests


API = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/") + "/api"
assert API != "/api", "REACT_APP_BACKEND_URL must be set"

ADMIN = {"email": "admin@himt.edu", "password": "himt12345"}


@pytest.fixture(scope="module")
def admin_token():
    r = requests.post(f"{API}/admin/login", json=ADMIN, timeout=15)
    r.raise_for_status()
    return r.json()["token"]


@pytest.fixture(scope="module")
def admin_hdr(admin_token):
    return {"Authorization": f"Bearer {admin_token}"}


@pytest.fixture(scope="module")
def seeded(admin_hdr):
    """Create a test + question + invite + attempt for chunk upload tests."""
    t = requests.post(
        f"{API}/admin/tests",
        json={
            "title": f"TEST_CHUNK_{uuid.uuid4().hex[:6]}",
            "proctoring_config": {"id_ocr": False, "env_scan_360": False},
        },
        headers=admin_hdr, timeout=15,
    ).json()
    requests.post(
        f"{API}/admin/tests/{t['id']}/questions",
        json={"text": "Q1", "key_concepts": [], "ideal_answer": "", "max_score": 10},
        headers=admin_hdr, timeout=15,
    )
    invite = requests.post(
        f"{API}/admin/tests/{t['id']}/invite",
        json={"email": f"chunk_{uuid.uuid4().hex[:6]}@ex.com", "student_name": "Chunk Tester"},
        headers=admin_hdr, timeout=15,
    ).json()
    student_hdr = {"Authorization": f"Bearer {invite['jwt']}"}
    attempt = requests.post(f"{API}/student/attempt/start", headers=student_hdr, timeout=15).json()
    yield {"test": t, "invite": invite, "attempt": attempt, "student_hdr": student_hdr}
    # Cleanup
    requests.post(
        f"{API}/admin/attempts/bulk-delete",
        json={"ids": [attempt["id"]]}, headers=admin_hdr, timeout=15,
    )
    requests.delete(f"{API}/admin/tests/{t['id']}", headers=admin_hdr, timeout=15)


class TestChunkedRecording:
    def test_upload_webcam_chunks_in_order(self, seeded):
        """Three sequential chunks upload + persist in order."""
        attempt_id = seeded["attempt"]["id"]
        hdr = seeded["student_hdr"]
        for i in range(3):
            data = bytes([i]) * (200 * 1024)  # 200KB each, distinct byte pattern
            r = requests.post(
                f"{API}/student/attempt/{attempt_id}/recording-chunk",
                data={"kind": "webcam", "idx": i},
                files={"file": (f"c{i}.webm", data, "video/webm")},
                headers=hdr, timeout=15,
            )
            assert r.status_code == 200, r.text
            assert r.json()["idx"] == i
            assert r.json()["size"] == 200 * 1024

    def test_upload_screen_chunks(self, seeded):
        attempt_id = seeded["attempt"]["id"]
        hdr = seeded["student_hdr"]
        for i in range(2):
            r = requests.post(
                f"{API}/student/attempt/{attempt_id}/recording-chunk",
                data={"kind": "screen", "idx": i},
                files={"file": (f"s{i}.webm", bytes([9 - i]) * (100 * 1024), "video/webm")},
                headers=hdr, timeout=15,
            )
            assert r.status_code == 200, r.text

    def test_reject_bad_kind(self, seeded):
        attempt_id = seeded["attempt"]["id"]
        r = requests.post(
            f"{API}/student/attempt/{attempt_id}/recording-chunk",
            data={"kind": "audio_bad", "idx": 0},
            files={"file": ("x.webm", b"0" * 100, "video/webm")},
            headers=seeded["student_hdr"], timeout=15,
        )
        assert r.status_code == 400

    def test_other_student_cannot_upload_chunks(self, seeded, admin_hdr):
        """A different invite's token MUST NOT be able to upload to this attempt."""
        evil_invite = requests.post(
            f"{API}/admin/tests/{seeded['test']['id']}/invite",
            json={"email": f"evil_{uuid.uuid4().hex[:6]}@ex.com", "student_name": "Evil"},
            headers=admin_hdr, timeout=15,
        ).json()
        r = requests.post(
            f"{API}/student/attempt/{seeded['attempt']['id']}/recording-chunk",
            data={"kind": "webcam", "idx": 99},
            files={"file": ("x.webm", b"0" * 100, "video/webm")},
            headers={"Authorization": f"Bearer {evil_invite['jwt']}"}, timeout=15,
        )
        assert r.status_code == 404

    def test_finalize_concatenates_webcam(self, seeded, admin_hdr):
        attempt_id = seeded["attempt"]["id"]
        r = requests.post(
            f"{API}/student/attempt/{attempt_id}/recording-finalize",
            data={"kind": "webcam"},
            headers=seeded["student_hdr"], timeout=30,
        )
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["ok"] is True
        assert body["chunks"] == 3
        assert body["size"] == 3 * 200 * 1024
        # Attempt doc now has webcam_recording_path pointing at the assembled file
        a = requests.get(f"{API}/admin/attempts/{attempt_id}", headers=admin_hdr, timeout=15).json()
        assert a["webcam_recording_path"] == body["path"]

    def test_finalize_concatenates_screen(self, seeded, admin_hdr):
        attempt_id = seeded["attempt"]["id"]
        r = requests.post(
            f"{API}/student/attempt/{attempt_id}/recording-finalize",
            data={"kind": "screen"},
            headers=seeded["student_hdr"], timeout=30,
        )
        assert r.status_code == 200, r.text
        assert r.json()["ok"] is True
        assert r.json()["chunks"] == 2
        a = requests.get(f"{API}/admin/attempts/{attempt_id}", headers=admin_hdr, timeout=15).json()
        assert a["screen_recording_path"] is not None

    def test_finalize_is_idempotent_and_reassembles(self, seeded, admin_hdr):
        """Calling finalize twice is safe — produces a fresh assembly each time."""
        attempt_id = seeded["attempt"]["id"]
        r1 = requests.post(
            f"{API}/student/attempt/{attempt_id}/recording-finalize",
            data={"kind": "webcam"}, headers=seeded["student_hdr"], timeout=30,
        ).json()
        r2 = requests.post(
            f"{API}/student/attempt/{attempt_id}/recording-finalize",
            data={"kind": "webcam"}, headers=seeded["student_hdr"], timeout=30,
        ).json()
        assert r1["ok"] is True and r2["ok"] is True
        assert r1["size"] == r2["size"] == 3 * 200 * 1024

    def test_finalize_with_no_chunks(self, seeded, admin_hdr):
        """A fresh attempt with zero uploaded chunks returns ok=False, not a 500."""
        fresh_invite = requests.post(
            f"{API}/admin/tests/{seeded['test']['id']}/invite",
            json={"email": f"fresh_{uuid.uuid4().hex[:6]}@ex.com", "student_name": "Fresh"},
            headers=admin_hdr, timeout=15,
        ).json()
        hdr = {"Authorization": f"Bearer {fresh_invite['jwt']}"}
        fresh = requests.post(f"{API}/student/attempt/start", headers=hdr, timeout=15).json()
        r = requests.post(
            f"{API}/student/attempt/{fresh['id']}/recording-finalize",
            data={"kind": "webcam"}, headers=hdr, timeout=15,
        )
        assert r.status_code == 200
        assert r.json()["ok"] is False
        # Cleanup
        requests.post(
            f"{API}/admin/attempts/bulk-delete",
            json={"ids": [fresh["id"]]}, headers=admin_hdr, timeout=15,
        )


class TestSubmitIdempotency:
    def test_double_submit_no_double_grading(self, admin_hdr):
        """POST /submit twice MUST NOT re-trigger grading (submitted_at preserved)."""
        t = requests.post(
            f"{API}/admin/tests",
            json={
                "title": f"TEST_IDEM_{uuid.uuid4().hex[:6]}",
                "proctoring_config": {"id_ocr": False, "env_scan_360": False},
            },
            headers=admin_hdr, timeout=15,
        ).json()
        requests.post(
            f"{API}/admin/tests/{t['id']}/questions",
            json={"text": "Q", "key_concepts": [], "ideal_answer": "", "max_score": 10},
            headers=admin_hdr, timeout=15,
        )
        inv = requests.post(
            f"{API}/admin/tests/{t['id']}/invite",
            json={"email": f"idem_{uuid.uuid4().hex[:6]}@x.com", "student_name": "I"},
            headers=admin_hdr, timeout=15,
        ).json()
        shdr = {"Authorization": f"Bearer {inv['jwt']}"}
        a = requests.post(f"{API}/student/attempt/start", headers=shdr, timeout=15).json()
        r1 = requests.post(f"{API}/student/attempt/{a['id']}/submit", headers=shdr, timeout=15).json()
        r2 = requests.post(f"{API}/student/attempt/{a['id']}/submit", headers=shdr, timeout=15).json()
        assert r1["submitted_at"] == r2["submitted_at"], "submit is not idempotent"
        # Cleanup
        requests.post(
            f"{API}/admin/attempts/bulk-delete",
            json={"ids": [a["id"]]}, headers=admin_hdr, timeout=15,
        )
        requests.delete(f"{API}/admin/tests/{t['id']}", headers=admin_hdr, timeout=15)
