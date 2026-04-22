"""Iteration 6 — new feature tests:
 1. GET /api/ping (unauth RTT probe)
 2. Heartbeat accepts + persists network telemetry
 3. live-progress includes network field
 4. Disqualify/Reinstate endpoints
 5. Ranksheet DQ-bottom sort + batch filter + xlsx + pdf/html exports
"""
import io
import os
import uuid
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
API = f"{BASE_URL}/api"
ADMIN_EMAIL = "admin@himt.edu"
ADMIN_PASSWORD = "himt12345"


@pytest.fixture(scope="module")
def admin_token():
    r = requests.post(f"{API}/admin/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD}, timeout=30)
    assert r.status_code == 200, r.text
    return r.json()["token"]


@pytest.fixture(scope="module")
def admin_headers(admin_token):
    return {"Authorization": f"Bearer {admin_token}"}


@pytest.fixture(scope="module")
def test_setup(admin_headers):
    """Creates a fresh test + 1 question + 2 invites, starts 2 attempts."""
    # Create test (disable id_ocr so we can fetch questions cleanly)
    tdoc = {
        "title": f"TEST_ITER6_{uuid.uuid4().hex[:6]}",
        "description": "iter6 test",
        "question_count": 1,
        "ttr_seconds": 1,
        "answer_duration_seconds": 10,
        "total_duration_minutes": 10,
        "proctoring_enabled": False,
        "batches": ["BATCH-A", "BATCH-B"],
        "proctoring_config": {
            "id_ocr": False, "env_scan_360": False, "webcam_recording": False,
            "screen_recording": False, "tab_switch_detection": False,
            "fullscreen_lockdown": False, "gaze_detection": False,
            "virtual_camera_detection": False, "audio_fingerprinting": False,
        },
    }
    r = requests.post(f"{API}/admin/tests", json=tdoc, headers=admin_headers, timeout=30)
    assert r.status_code == 200, r.text
    test_id = r.json()["id"]

    # Add a question
    qdoc = {"text": "What is SOLAS?", "key_concepts": ["safety"], "ideal_answer": "SOLAS", "max_score": 10}
    r = requests.post(f"{API}/admin/tests/{test_id}/questions", json=qdoc, headers=admin_headers, timeout=30)
    assert r.status_code == 200

    # Invite 2 students in different batches
    invites = []
    for i, batch in enumerate(["BATCH-A", "BATCH-B"]):
        idoc = {"email": f"TEST_iter6_{i}@ex.com", "student_name": f"TEST Iter6 {i}", "batch": batch}
        r = requests.post(f"{API}/admin/tests/{test_id}/invite", json=idoc, headers=admin_headers, timeout=30)
        assert r.status_code == 200, r.text
        invites.append(r.json())

    # Start attempts via student tokens
    attempts = []
    for inv in invites:
        sheaders = {"Authorization": f"Bearer {inv['jwt']}"}
        r = requests.post(f"{API}/student/attempt/start", headers=sheaders, timeout=30)
        assert r.status_code == 200, r.text
        attempts.append({"attempt": r.json(), "jwt": inv["jwt"]})

    yield {"test_id": test_id, "attempts": attempts}

    # Cleanup
    requests.delete(f"{API}/admin/tests/{test_id}", headers=admin_headers, timeout=30)


# ---------- /api/ping ----------
def test_ping_unauth_200():
    r = requests.get(f"{API}/ping", timeout=10)
    assert r.status_code == 200
    body = r.json()
    assert "t" in body
    assert isinstance(body["t"], str)


# ---------- Heartbeat w/ network telemetry ----------
class TestHeartbeatNetwork:
    def test_heartbeat_persists_network(self, test_setup, admin_headers):
        att = test_setup["attempts"][0]
        sheaders = {"Authorization": f"Bearer {att['jwt']}"}
        net = {
            "ping_ms": 42,
            "downlink_mbps": 5.2,
            "effective_type": "4g",
            "quality": "good",
        }
        r = requests.post(
            f"{API}/student/attempt/{att['attempt']['id']}/heartbeat",
            json={"current_question_index": 0, "network": net},
            headers=sheaders, timeout=30,
        )
        assert r.status_code == 200, r.text
        assert r.json().get("ok") is True

        # Verify persistence via admin view
        r2 = requests.get(f"{API}/admin/attempts/{att['attempt']['id']}", headers=admin_headers, timeout=30)
        assert r2.status_code == 200
        doc = r2.json()
        assert "network" in doc
        assert doc["network"]["ping_ms"] == 42
        assert doc["network"]["downlink_mbps"] == 5.2
        assert doc["network"]["effective_type"] == "4g"
        assert doc["network"]["quality"] == "good"
        assert "at" in doc["network"]

    def test_live_progress_includes_network(self, test_setup, admin_headers):
        test_id = test_setup["test_id"]
        r = requests.get(f"{API}/admin/tests/{test_id}/live-progress", headers=admin_headers, timeout=30)
        assert r.status_code == 200
        data = r.json()
        rows = data.get("rows") or data
        assert isinstance(rows, list)
        # at least one row should have network set (the one we heartbeat'd)
        net_rows = [r for r in rows if r.get("network")]
        assert len(net_rows) >= 1, f"expected network on at least one live-progress row, got: {rows}"
        n = net_rows[0]["network"]
        assert n.get("quality") in ("good", "fair", "poor")

    def test_heartbeat_without_network_still_works(self, test_setup):
        att = test_setup["attempts"][1]
        sheaders = {"Authorization": f"Bearer {att['jwt']}"}
        r = requests.post(
            f"{API}/student/attempt/{att['attempt']['id']}/heartbeat",
            json={"current_question_index": 0},
            headers=sheaders, timeout=30,
        )
        assert r.status_code == 200


# ---------- Disqualify / Reinstate ----------
class TestDisqualifyReinstate:
    def test_disqualify_success(self, test_setup, admin_headers):
        att_id = test_setup["attempts"][0]["attempt"]["id"]
        r = requests.post(
            f"{API}/admin/attempts/{att_id}/disqualify",
            json={"reason": "Looked off-camera repeatedly"},
            headers=admin_headers, timeout=30,
        )
        assert r.status_code == 200, r.text
        doc = r.json()
        assert doc["disqualified"] is True
        assert doc["disqualified_reason"] == "Looked off-camera repeatedly"
        assert "disqualified_at" in doc and doc["disqualified_at"]
        assert doc.get("disqualified_by_email") == ADMIN_EMAIL

    def test_disqualify_short_reason_rejected(self, test_setup, admin_headers):
        att_id = test_setup["attempts"][1]["attempt"]["id"]
        r = requests.post(
            f"{API}/admin/attempts/{att_id}/disqualify",
            json={"reason": "x"},
            headers=admin_headers, timeout=30,
        )
        assert r.status_code == 422

    def test_disqualify_not_found(self, admin_headers):
        r = requests.post(
            f"{API}/admin/attempts/does-not-exist/disqualify",
            json={"reason": "test reason"},
            headers=admin_headers, timeout=30,
        )
        assert r.status_code == 404

    def test_reinstate_clears_fields(self, test_setup, admin_headers):
        att_id = test_setup["attempts"][0]["attempt"]["id"]
        r = requests.post(
            f"{API}/admin/attempts/{att_id}/reinstate",
            headers=admin_headers, timeout=30,
        )
        assert r.status_code == 200, r.text
        doc = r.json()
        # All DQ fields must be gone ($unset)
        assert "disqualified" not in doc
        assert "disqualified_reason" not in doc
        assert "disqualified_at" not in doc
        assert "disqualified_by_email" not in doc
        assert "disqualified_by" not in doc


# ---------- Ranksheet w/ DQ & batch & exports ----------
class TestRanksheet:
    def test_ranksheet_dq_at_bottom_and_rank_null(self, test_setup, admin_headers):
        test_id = test_setup["test_id"]
        # Re-DQ first attempt
        att_id_dq = test_setup["attempts"][0]["attempt"]["id"]
        r = requests.post(
            f"{API}/admin/attempts/{att_id_dq}/disqualify",
            json={"reason": "ranksheet DQ test"},
            headers=admin_headers, timeout=30,
        )
        assert r.status_code == 200

        r = requests.get(f"{API}/admin/tests/{test_id}/ranksheet", headers=admin_headers, timeout=30)
        assert r.status_code == 200
        rows = r.json()["rows"]
        assert isinstance(rows, list) and len(rows) >= 2

        # DQ row should be at bottom
        assert rows[-1]["disqualified"] is True, f"Last row should be DQ: {rows[-1]}"
        assert rows[-1]["rank"] is None
        assert rows[-1]["disqualified_reason"] == "ranksheet DQ test"

        # Non-DQ rows should come before
        for r_row in rows[:-1]:
            assert r_row["disqualified"] is False

    def test_ranksheet_batch_filter(self, test_setup, admin_headers):
        test_id = test_setup["test_id"]
        r = requests.get(f"{API}/admin/tests/{test_id}/ranksheet?batch=BATCH-B", headers=admin_headers, timeout=30)
        assert r.status_code == 200
        data = r.json()
        assert data["batch"] == "BATCH-B"
        for row in data["rows"]:
            assert row["batch"] == "BATCH-B"

    def test_ranksheet_export_xlsx(self, test_setup, admin_headers):
        test_id = test_setup["test_id"]
        r = requests.get(
            f"{API}/admin/tests/{test_id}/ranksheet/export.xlsx",
            headers=admin_headers, timeout=60,
        )
        assert r.status_code == 200
        assert "spreadsheetml" in r.headers.get("content-type", ""), r.headers
        assert len(r.content) > 500
        # Validate file is a valid xlsx by parsing
        import openpyxl
        wb = openpyxl.load_workbook(io.BytesIO(r.content))
        ws = wb.active
        # Headers at row 5, data from row 6
        headers_row = [ws.cell(row=5, column=c).value for c in range(1, 15)]
        assert "Rank" in headers_row
        assert "Candidate" in headers_row
        assert "DQ Reason" in headers_row
        # At least one data row at row 6
        assert ws.cell(row=6, column=1).value is not None

    def test_ranksheet_export_xlsx_with_batch(self, test_setup, admin_headers):
        test_id = test_setup["test_id"]
        r = requests.get(
            f"{API}/admin/tests/{test_id}/ranksheet/export.xlsx?batch=BATCH-A",
            headers=admin_headers, timeout=60,
        )
        assert r.status_code == 200
        assert "spreadsheetml" in r.headers.get("content-type", "")

    def test_ranksheet_export_pdf_html(self, test_setup, admin_headers):
        test_id = test_setup["test_id"]
        r = requests.get(
            f"{API}/admin/tests/{test_id}/ranksheet/export.pdf",
            headers=admin_headers, timeout=60,
        )
        assert r.status_code == 200
        assert "text/html" in r.headers.get("content-type", "")
        body = r.text
        assert "HIMT" in body
        assert "DNS Eligibility Rank Sheet" in body
        assert "window.print" in body  # auto-print script
        # Legend present
        assert "Severity" in body

    def test_ranksheet_export_pdf_with_batch(self, test_setup, admin_headers):
        test_id = test_setup["test_id"]
        r = requests.get(
            f"{API}/admin/tests/{test_id}/ranksheet/export.pdf?batch=BATCH-A",
            headers=admin_headers, timeout=60,
        )
        assert r.status_code == 200
        assert "BATCH-A" in r.text
