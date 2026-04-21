"""Regression tests for client-error telemetry.

The candidate's browser POSTs to /api/student/attempt/{id}/client-error when
anything goes wrong during startCapturing or at the MediaRecorder layer, so
the invigilator can see the REAL browser + error directly in the grading
view without chasing candidate screenshots.

Context: a recent stale-import regression ("ReferenceError: makeChunkUploader
is not defined") on production was only diagnosable because the user sent a
screenshot. This endpoint closes that gap for the next failure mode.
"""
import os
import uuid

import pytest
import requests


API = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/") + "/api"
assert API != "/api", "REACT_APP_BACKEND_URL must be set"

ADMIN = {"email": "admin@himt.edu", "password": "himt12345"}


@pytest.fixture(scope="module")
def admin_hdr():
    t = requests.post(f"{API}/admin/login", json=ADMIN, timeout=15).json()["token"]
    return {"Authorization": f"Bearer {t}"}


@pytest.fixture(scope="module")
def seeded(admin_hdr):
    t = requests.post(
        f"{API}/admin/tests",
        json={
            "title": f"ERRTELEM_{uuid.uuid4().hex[:6]}",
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
        json={"email": f"err_{uuid.uuid4().hex[:6]}@ex.com", "student_name": "Err Tester"},
        headers=admin_hdr, timeout=15,
    ).json()
    shdr = {"Authorization": f"Bearer {inv['jwt']}"}
    a = requests.post(f"{API}/student/attempt/start", headers=shdr, timeout=15).json()
    yield {"test": t, "attempt": a, "student_hdr": shdr}
    requests.post(
        f"{API}/admin/attempts/bulk-delete",
        json={"ids": [a["id"]]}, headers=admin_hdr, timeout=15,
    )
    requests.delete(f"{API}/admin/tests/{t['id']}", headers=admin_hdr, timeout=15)


class TestClientErrorTelemetry:
    def test_post_persists_and_admin_sees_it(self, seeded, admin_hdr):
        aid = seeded["attempt"]["id"]
        payload = {
            "phase": "screen-pipeline",
            "name": "ReferenceError",
            "message": "makeChunkUploader is not defined",
            "stack": "at startCapturing (LiveTest.jsx:245)",
            "user_agent": "Mozilla/5.0 Chrome/141",
            "browser_info": {"displaySurface": "monitor", "platform": "Win32"},
        }
        r = requests.post(
            f"{API}/student/attempt/{aid}/client-error",
            json=payload, headers=seeded["student_hdr"], timeout=15,
        )
        assert r.status_code == 200
        body = r.json()
        assert body["ok"] is True
        assert body["id"]

        a = requests.get(f"{API}/admin/attempts/{aid}", headers=admin_hdr, timeout=15).json()
        errs = a.get("client_errors") or []
        assert len(errs) >= 1
        latest = errs[-1]
        assert latest["name"] == "ReferenceError"
        assert latest["message"] == "makeChunkUploader is not defined"
        assert latest["browser_info"]["displaySurface"] == "monitor"
        assert latest["ip"]  # server-side fill
        assert latest["at"]

    def test_truncates_oversized_fields(self, seeded, admin_hdr):
        """A malicious/buggy client must not be able to fill Mongo with a 10MB stack."""
        aid = seeded["attempt"]["id"]
        r = requests.post(
            f"{API}/student/attempt/{aid}/client-error",
            json={
                "phase": "x" * 500,
                "name": "y" * 500,
                "message": "z" * 9999,
                "stack": "s" * 99999,
                "user_agent": "u" * 2000,
            },
            headers=seeded["student_hdr"], timeout=15,
        )
        assert r.status_code == 200
        a = requests.get(f"{API}/admin/attempts/{aid}", headers=admin_hdr, timeout=15).json()
        latest = a["client_errors"][-1]
        assert len(latest["phase"]) <= 64
        assert len(latest["name"]) <= 200
        assert len(latest["message"]) <= 2000
        assert len(latest["stack"]) <= 4000
        assert len(latest["user_agent"]) <= 500

    def test_cross_student_cannot_report(self, seeded, admin_hdr):
        """An invite belonging to another candidate MUST NOT be able to
        inject client_errors into this attempt."""
        other = requests.post(
            f"{API}/admin/tests/{seeded['test']['id']}/invite",
            json={"email": f"evil_{uuid.uuid4().hex[:6]}@ex.com", "student_name": "Evil"},
            headers=admin_hdr, timeout=15,
        ).json()
        r = requests.post(
            f"{API}/student/attempt/{seeded['attempt']['id']}/client-error",
            json={"phase": "x", "name": "Y", "message": "Z"},
            headers={"Authorization": f"Bearer {other['jwt']}"}, timeout=15,
        )
        assert r.status_code == 404

    def test_anonymous_blocked(self, seeded):
        r = requests.post(
            f"{API}/student/attempt/{seeded['attempt']['id']}/client-error",
            json={"phase": "x", "name": "Y", "message": "Z"}, timeout=15,
        )
        assert r.status_code in (401, 403)
