"""HIMT backend pytest suite — covers admin auth, tests, questions, invites, student flow, grading, ranksheet."""
import os
import io
import uuid
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "https://voice-exam-portal-1.preview.emergentagent.com").rstrip("/")
API = f"{BASE_URL}/api"

ADMIN_EMAIL = "admin@himt.edu"
ADMIN_PASSWORD = "himt12345"


# ---------- Fixtures ----------
@pytest.fixture(scope="session")
def admin_token():
    r = requests.post(f"{API}/admin/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD}, timeout=30)
    assert r.status_code == 200, f"Admin login failed: {r.status_code} {r.text}"
    data = r.json()
    assert "token" in data and data["admin"]["email"] == ADMIN_EMAIL
    return data["token"]


@pytest.fixture(scope="session")
def admin_headers(admin_token):
    return {"Authorization": f"Bearer {admin_token}"}


@pytest.fixture(scope="session")
def created_test(admin_headers):
    payload = {
        "title": f"TEST_RVR_{uuid.uuid4().hex[:6]}",
        "description": "Test suite created",
        "question_count": 2,
        "ttr_seconds": 5,
        "answer_duration_seconds": 30,
        "total_duration_minutes": 30,
        "proctoring_enabled": True,
        # Disable ID OCR gate so downstream /questions fetches don't require
        # a captured ID card upload during the automated test run.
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
    r = requests.post(f"{API}/admin/tests", json=payload, headers=admin_headers, timeout=30)
    assert r.status_code == 200, r.text
    return r.json()


@pytest.fixture(scope="session")
def created_questions(admin_headers, created_test):
    tid = created_test["id"]
    out = []
    for i in range(2):
        r = requests.post(
            f"{API}/admin/tests/{tid}/questions",
            json={
                "text": f"Q{i+1}: What is DNS sponsorship?",
                "key_concepts": ["sponsor", "seafarer", "DNS"],
                "ideal_answer": "DNS is Directorate of Nautical Sciences sponsorship.",
                "max_score": 10,
            },
            headers=admin_headers, timeout=30,
        )
        assert r.status_code == 200, r.text
        out.append(r.json())
    return out


@pytest.fixture(scope="session")
def invite(admin_headers, created_test, created_questions):
    r = requests.post(
        f"{API}/admin/tests/{created_test['id']}/invite",
        json={"email": f"TEST_stud_{uuid.uuid4().hex[:6]}@ex.com", "student_name": "TEST Student Alpha"},
        headers=admin_headers, timeout=30,
    )
    assert r.status_code == 200, r.text
    return r.json()


# ---------- Admin auth ----------
class TestAdminAuth:
    def test_login_success(self, admin_token):
        assert isinstance(admin_token, str) and len(admin_token) > 20

    def test_login_invalid(self):
        r = requests.post(f"{API}/admin/login", json={"email": ADMIN_EMAIL, "password": "wrong"}, timeout=15)
        assert r.status_code == 401

    def test_admin_me(self, admin_headers):
        r = requests.get(f"{API}/admin/me", headers=admin_headers, timeout=15)
        assert r.status_code == 200
        assert r.json()["email"] == ADMIN_EMAIL

    def test_admin_me_no_token(self):
        r = requests.get(f"{API}/admin/me", timeout=15)
        assert r.status_code == 401


# ---------- Tests CRUD ----------
class TestTestsCRUD:
    def test_create_and_list(self, admin_headers, created_test):
        r = requests.get(f"{API}/admin/tests", headers=admin_headers, timeout=15)
        assert r.status_code == 200
        ids = [t["id"] for t in r.json()]
        assert created_test["id"] in ids

    def test_get_single(self, admin_headers, created_test):
        r = requests.get(f"{API}/admin/tests/{created_test['id']}", headers=admin_headers, timeout=15)
        assert r.status_code == 200
        assert r.json()["title"] == created_test["title"]

    def test_patch_test(self, admin_headers, created_test):
        # Keep id_ocr disabled to not break downstream student-flow fixtures
        # which rely on /questions returning items without an uploaded ID card.
        pc_disabled = {
            "id_ocr": False,
            "env_scan": True,
            "face_tracking": True,
            "gaze_tracking": True,
            "audio_monitoring": True,
            "screen_share": True,
            "tab_switch_detection": True,
            "copy_paste_blocking": True,
        }
        payload = {
            "title": created_test["title"] + "_UPD",
            "description": "updated",
            "question_count": 3,
            "ttr_seconds": 6,
            "answer_duration_seconds": 25,
            "total_duration_minutes": 20,
            "proctoring_enabled": False,
            "proctoring_config": pc_disabled,
        }
        r = requests.patch(f"{API}/admin/tests/{created_test['id']}", json=payload, headers=admin_headers, timeout=15)
        assert r.status_code == 200
        # Revert some
        requests.patch(
            f"{API}/admin/tests/{created_test['id']}",
            json={**payload, "title": created_test["title"], "question_count": 2, "proctoring_enabled": True, "proctoring_config": pc_disabled},
            headers=admin_headers, timeout=15,
        )

    def test_unauthorized(self):
        r = requests.get(f"{API}/admin/tests", timeout=15)
        assert r.status_code == 401


# ---------- Questions ----------
class TestQuestions:
    def test_list_questions(self, admin_headers, created_test, created_questions):
        r = requests.get(
            f"{API}/admin/tests/{created_test['id']}/questions", headers=admin_headers, timeout=15
        )
        assert r.status_code == 200
        assert len(r.json()) >= 2

    def test_patch_question(self, admin_headers, created_questions):
        qid = created_questions[0]["id"]
        r = requests.patch(
            f"{API}/admin/questions/{qid}",
            json={"text": "Updated Q", "key_concepts": ["x"], "ideal_answer": "y", "max_score": 8},
            headers=admin_headers, timeout=15,
        )
        assert r.status_code == 200
        assert r.json()["max_score"] == 8


# ---------- Invites ----------
class TestInvites:
    def test_invite_created(self, invite):
        assert invite["is_used"] is False
        assert "jwt" in invite and len(invite["jwt"]) > 20

    def test_list_invites(self, admin_headers, created_test, invite):
        r = requests.get(
            f"{API}/admin/tests/{created_test['id']}/invites", headers=admin_headers, timeout=15
        )
        assert r.status_code == 200
        ids = [i["id"] for i in r.json()]
        assert invite["id"] in ids


# ---------- Student flow ----------
class TestStudentFlow:
    def test_verify(self, invite):
        r = requests.post(f"{API}/student/verify", json={"token": invite["jwt"]}, timeout=15)
        assert r.status_code == 200
        data = r.json()
        assert data["email"] == invite["email"]
        assert data["test"]["id"] == invite["test_id"]

    def test_start_attempt(self, invite):
        hdr = {"Authorization": f"Bearer {invite['jwt']}"}
        r = requests.post(f"{API}/student/attempt/start", headers=hdr, timeout=30)
        assert r.status_code == 200, r.text
        a = r.json()
        assert a["status"] == "in_progress"
        assert len(a["question_ids"]) >= 1
        pytest.shared_attempt_id = a["id"]
        pytest.shared_student_token = invite["jwt"]

    def test_one_time_use_returns_existing(self, invite):
        """Starting again with same token should return the existing attempt (one-time-use)."""
        hdr = {"Authorization": f"Bearer {invite['jwt']}"}
        r = requests.post(f"{API}/student/attempt/start", headers=hdr, timeout=30)
        assert r.status_code == 200
        a = r.json()
        assert a["id"] == pytest.shared_attempt_id

    def test_get_attempt_no_leak(self):
        hdr = {"Authorization": f"Bearer {pytest.shared_student_token}"}
        r = requests.get(f"{API}/student/attempt/{pytest.shared_attempt_id}", headers=hdr, timeout=15)
        assert r.status_code == 200
        a = r.json()
        assert "questions" in a
        for q in a["questions"]:
            assert "key_concepts" not in q, "key_concepts leaked to student!"
            assert "ideal_answer" not in q, "ideal_answer leaked to student!"

    def test_student_without_token(self):
        r = requests.get(f"{API}/student/attempt/{pytest.shared_attempt_id}", timeout=15)
        assert r.status_code == 401

    def test_submit_answer_skipped(self):
        """Submit skipped=true with no file."""
        hdr = {"Authorization": f"Bearer {pytest.shared_student_token}"}
        # Get question id
        r = requests.get(f"{API}/student/attempt/{pytest.shared_attempt_id}", headers=hdr, timeout=15)
        qid = r.json()["questions"][0]["id"]
        data = {"question_id": qid, "skipped": "true", "duration_seconds": "0"}
        r = requests.post(
            f"{API}/student/attempt/{pytest.shared_attempt_id}/answer",
            data=data, headers=hdr, timeout=30,
        )
        assert r.status_code == 200, r.text
        assert r.json()["skipped"] is True
        assert r.json()["audio_path"] is None

    def test_submit_answer_with_file(self):
        """Submit answer with a fake webm file."""
        hdr = {"Authorization": f"Bearer {pytest.shared_student_token}"}
        r = requests.get(f"{API}/student/attempt/{pytest.shared_attempt_id}", headers=hdr, timeout=15)
        qs = r.json()["questions"]
        if len(qs) < 2:
            pytest.skip("Need 2 questions")
        qid = qs[1]["id"]
        # Tiny dummy webm bytes (won't actually transcribe but should be accepted)
        fake = io.BytesIO(b"\x1a\x45\xdf\xa3" + b"\x00" * 100)
        files = {"file": ("answer.webm", fake, "audio/webm")}
        data = {"question_id": qid, "skipped": "false", "duration_seconds": "3.5"}
        r = requests.post(
            f"{API}/student/attempt/{pytest.shared_attempt_id}/answer",
            data=data, files=files, headers=hdr, timeout=60,
        )
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["skipped"] is False
        assert body["audio_path"] is not None

    def test_proctoring_event(self):
        hdr = {"Authorization": f"Bearer {pytest.shared_student_token}"}
        r = requests.post(
            f"{API}/student/attempt/{pytest.shared_attempt_id}/proctoring-event",
            json={"type": "tab_switch", "severity": "medium", "details": "test"},
            headers=hdr, timeout=15,
        )
        assert r.status_code == 200
        assert r.json()["type"] == "tab_switch"

    def test_submit_attempt_returns_fast(self):
        """Submit should now return within ~5s with status='grading' (async background grading)."""
        import time
        hdr = {"Authorization": f"Bearer {pytest.shared_student_token}"}
        t0 = time.time()
        r = requests.post(
            f"{API}/student/attempt/{pytest.shared_attempt_id}/submit", headers=hdr, timeout=30,
        )
        elapsed = time.time() - t0
        assert r.status_code == 200, r.text
        assert elapsed < 10, f"/submit took {elapsed:.2f}s — should be <10s with background grading"
        a = r.json()
        # Status should be 'grading' (async) or already 'submitted' (if bg finished super fast)
        assert a["status"] in ("grading", "submitted"), f"Unexpected status: {a['status']}"
        assert a.get("submitted_at") is not None

    def test_attempt_status_endpoint(self):
        """New GET /student/attempt/{id}/status endpoint — student-only, returns minimal payload."""
        hdr = {"Authorization": f"Bearer {pytest.shared_student_token}"}
        r = requests.get(
            f"{API}/student/attempt/{pytest.shared_attempt_id}/status",
            headers=hdr, timeout=15,
        )
        assert r.status_code == 200, r.text
        body = r.json()
        # Minimal projection: id, status, ai_total_score, submitted_at
        assert "id" in body and body["id"] == pytest.shared_attempt_id
        assert "status" in body
        assert "submitted_at" in body
        assert "ai_total_score" in body  # key present, may be None if still grading

    def test_attempt_status_requires_auth(self):
        r = requests.get(f"{API}/student/attempt/{pytest.shared_attempt_id}/status", timeout=15)
        assert r.status_code == 401

    def test_poll_until_graded(self):
        """Poll /status until AI grading completes (should be quick since answers are skipped/tiny)."""
        import time
        hdr = {"Authorization": f"Bearer {pytest.shared_student_token}"}
        deadline = time.time() + 90
        final = None
        while time.time() < deadline:
            r = requests.get(
                f"{API}/student/attempt/{pytest.shared_attempt_id}/status",
                headers=hdr, timeout=15,
            )
            assert r.status_code == 200
            body = r.json()
            if body["status"] == "submitted" and body.get("ai_total_score") is not None:
                final = body
                break
            time.sleep(2)
        assert final is not None, f"AI grading did not complete within 90s; last status={body}"
        assert final["ai_total_score"] is not None


# ---------- Admin grading & ranksheet ----------
class TestGrading:
    def test_admin_get_attempt(self, admin_headers):
        r = requests.get(
            f"{API}/admin/attempts/{pytest.shared_attempt_id}", headers=admin_headers, timeout=60
        )
        assert r.status_code == 200
        a = r.json()
        assert "answers" in a and len(a["answers"]) >= 2
        # After background grading, answers should have ai_score set (not None)
        for ans in a["answers"]:
            assert ans.get("ai_score") is not None, f"ai_score still None for answer {ans['id']}"
            assert ans.get("ai_feedback") is not None
        pytest.shared_answer_ids = [ans["id"] for ans in a["answers"]]

    def test_regrade_ai_returns_fast(self, admin_headers):
        """Regrade-ai should also be async and return immediately."""
        import time
        t0 = time.time()
        r = requests.post(
            f"{API}/admin/attempts/{pytest.shared_attempt_id}/regrade-ai",
            headers=admin_headers, timeout=15,
        )
        elapsed = time.time() - t0
        assert r.status_code == 200, r.text
        assert elapsed < 5, f"regrade-ai took {elapsed:.2f}s — should be <5s with background task"
        body = r.json()
        assert body.get("ok") is True
        assert body.get("status") == "grading"
        # Wait for bg task to finish so next tests see consistent state
        deadline = time.time() + 60
        while time.time() < deadline:
            rr = requests.get(
                f"{API}/admin/attempts/{pytest.shared_attempt_id}",
                headers=admin_headers, timeout=15,
            )
            if rr.status_code == 200 and rr.json().get("status") == "submitted":
                break
            time.sleep(2)

    def test_human_grade(self, admin_headers):
        scores = {aid: 7.0 for aid in pytest.shared_answer_ids}
        r = requests.post(
            f"{API}/admin/attempts/{pytest.shared_attempt_id}/grade",
            json={"scores": scores, "feedback": {aid: "ok" for aid in pytest.shared_answer_ids}},
            headers=admin_headers, timeout=30,
        )
        assert r.status_code == 200
        a = r.json()
        assert a["status"] == "graded"
        assert a["human_total_score"] == round(7.0 * len(scores), 2)
        # final = ai*0.4 + human*0.6
        expected = round((a["ai_total_score"] or 0) * 0.4 + a["human_total_score"] * 0.6, 2)
        assert a["final_score"] == expected

    def test_ranksheet(self, admin_headers, created_test):
        r = requests.get(
            f"{API}/admin/tests/{created_test['id']}/ranksheet", headers=admin_headers, timeout=15
        )
        assert r.status_code == 200
        data = r.json()
        assert "rows" in data and len(data["rows"]) >= 1
        first = data["rows"][0]
        assert first["rank"] == 1


# ---------- Bulk CSV upload (iteration 4) ----------
class TestBulkCsv:
    def test_questions_sample_csv(self, admin_headers):
        r = requests.get(f"{API}/admin/questions/sample-csv", headers=admin_headers, timeout=15)
        assert r.status_code == 200
        assert "text/csv" in r.headers.get("content-type", "")
        text = r.text
        first = text.splitlines()[0]
        assert "text" in first and "key_concepts" in first and "ideal_answer" in first and "max_score" in first

    def test_questions_sample_csv_requires_auth(self):
        r = requests.get(f"{API}/admin/questions/sample-csv", timeout=15)
        assert r.status_code == 401

    def test_bulk_upload_questions(self, admin_headers, created_test):
        csv_text = (
            "text,key_concepts,ideal_answer,max_score\n"
            "TEST_BULK Q1?,a|b|c,ideal one,10\n"
            "TEST_BULK Q2?,x;y;z,ideal two,8\n"
            ",empty,should fail,5\n"  # error row (empty text)
        )
        files = {"file": ("bulk_q.csv", io.BytesIO(csv_text.encode()), "text/csv")}
        r = requests.post(
            f"{API}/admin/tests/{created_test['id']}/questions/bulk",
            headers=admin_headers, files=files, timeout=30,
        )
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["created"] == 2
        assert len(body["errors"]) == 1
        assert body["questions"][0]["key_concepts"] == ["a", "b", "c"]
        # semicolon split should also work
        assert body["questions"][1]["key_concepts"] == ["x", "y", "z"]

    def test_invites_sample_csv(self, admin_headers):
        r = requests.get(f"{API}/admin/invites/sample-csv", headers=admin_headers, timeout=15)
        assert r.status_code == 200
        assert "text/csv" in r.headers.get("content-type", "")
        first = r.text.splitlines()[0]
        assert "student_name" in first and "email" in first

    def test_invites_sample_csv_requires_auth(self):
        r = requests.get(f"{API}/admin/invites/sample-csv", timeout=15)
        assert r.status_code == 401

    def test_bulk_upload_invites(self, admin_headers, created_test):
        u = uuid.uuid4().hex[:4]
        csv_text = (
            "student_name,email\n"
            f"TEST_Bulk A,test_bulk_a_{u}@ex.com\n"
            f"TEST_Bulk B,test_bulk_b_{u}@ex.com\n"
            ",missing_name@ex.com\n"  # error row
        )
        files = {"file": ("bulk_i.csv", io.BytesIO(csv_text.encode()), "text/csv")}
        r = requests.post(
            f"{API}/admin/tests/{created_test['id']}/invites/bulk",
            headers=admin_headers, files=files, timeout=30,
        )
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["created"] == 2
        assert len(body["errors"]) == 1
        for inv in body["invites"]:
            assert "jwt" in inv and len(inv["jwt"]) > 20
            assert inv["is_used"] is False

    def test_bulk_upload_questions_invalid_test(self, admin_headers):
        csv_text = "text,key_concepts,ideal_answer,max_score\nq,a|b,i,10\n"
        files = {"file": ("x.csv", io.BytesIO(csv_text.encode()), "text/csv")}
        r = requests.post(
            f"{API}/admin/tests/NONEXISTENT/questions/bulk",
            headers=admin_headers, files=files, timeout=15,
        )
        assert r.status_code == 404


# ---------- Concurrency (iteration 4) ----------
class TestConcurrency:
    """Ensure multiple /submit requests can be handled in parallel and the event loop
    stays responsive (no blocking)."""

    def test_parallel_submits_and_event_loop_responsive(self, admin_headers, created_test, created_questions):
        import threading
        import time

        # Create 3 invites → 3 attempts, each with 2 skipped answers, then submit in parallel.
        tid = created_test["id"]
        qids = [q["id"] for q in created_questions[:2]]
        attempts = []
        for i in range(3):
            r = requests.post(
                f"{API}/admin/tests/{tid}/invite",
                json={"email": f"TEST_conc_{uuid.uuid4().hex[:6]}@ex.com",
                      "student_name": f"TEST Concurrent {i}"},
                headers=admin_headers, timeout=30,
            )
            assert r.status_code == 200
            inv = r.json()
            hdr = {"Authorization": f"Bearer {inv['jwt']}"}
            sa = requests.post(f"{API}/student/attempt/start", headers=hdr, timeout=30)
            assert sa.status_code == 200
            aid = sa.json()["id"]
            # Submit 2 skipped answers
            for qid in qids:
                requests.post(
                    f"{API}/student/attempt/{aid}/answer",
                    data={"question_id": qid, "skipped": "true", "duration_seconds": "0"},
                    headers=hdr, timeout=30,
                )
            attempts.append((aid, hdr))

        # Fire parallel /submit
        results = {}

        def _do_submit(idx, aid, hdr):
            t0 = time.time()
            r = requests.post(f"{API}/student/attempt/{aid}/submit", headers=hdr, timeout=30)
            results[idx] = (r.status_code, time.time() - t0)

        threads = [threading.Thread(target=_do_submit, args=(i, aid, hdr))
                   for i, (aid, hdr) in enumerate(attempts)]
        for t in threads:
            t.start()
        # While grading in background, hit a lightweight public endpoint to confirm event loop is alive
        time.sleep(0.5)
        t0 = time.time()
        r = requests.get(f"{API}/", timeout=10)
        loop_resp_time = time.time() - t0
        assert r.status_code == 200, "Event loop appears blocked during background grading"
        assert loop_resp_time < 5, f"Root GET took {loop_resp_time:.1f}s — event loop stalled"

        for t in threads:
            t.join(timeout=30)
        for idx, (sc, el) in results.items():
            assert sc == 200, f"submit {idx} failed: {sc}"
            assert el < 15, f"submit {idx} too slow: {el:.1f}s"

        # Poll each attempt until status=='submitted'
        deadline = time.time() + 120
        pending = {aid: hdr for aid, hdr in attempts}
        while pending and time.time() < deadline:
            done = []
            for aid, hdr in pending.items():
                rr = requests.get(f"{API}/student/attempt/{aid}/status", headers=hdr, timeout=15)
                if rr.status_code == 200 and rr.json().get("status") == "submitted":
                    done.append(aid)
            for aid in done:
                pending.pop(aid)
            if pending:
                time.sleep(2)
        assert not pending, f"Attempts stuck grading: {list(pending.keys())}"


# ---------- Iteration 4: batch, export-csv, live-progress, heartbeat ----------
class TestIteration4:
    def test_invite_accepts_batch(self, admin_headers, created_test):
        r = requests.post(
            f"{API}/admin/tests/{created_test['id']}/invite",
            json={"email": f"TEST_batch_{uuid.uuid4().hex[:6]}@ex.com",
                  "student_name": "TEST Batch Student",
                  "batch": "DNS-2026-A"},
            headers=admin_headers, timeout=15,
        )
        assert r.status_code == 200, r.text
        inv = r.json()
        assert inv["batch"] == "DNS-2026-A"
        pytest.shared_batch_invite = inv

    def test_bulk_upload_invites_with_batch(self, admin_headers, created_test):
        u = uuid.uuid4().hex[:4]
        csv_text = (
            "student_name,email,batch\n"
            f"TEST_BatchA,testb_a_{u}@ex.com,DNS-2026-A\n"
            f"TEST_BatchB,testb_b_{u}@ex.com,DNS-2026-B\n"
        )
        files = {"file": ("bulk_b.csv", io.BytesIO(csv_text.encode()), "text/csv")}
        r = requests.post(
            f"{API}/admin/tests/{created_test['id']}/invites/bulk",
            headers=admin_headers, files=files, timeout=30,
        )
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["created"] == 2
        batches = {inv["batch"] for inv in body["invites"]}
        assert batches == {"DNS-2026-A", "DNS-2026-B"}

    def test_invites_sample_csv_has_batch(self, admin_headers):
        r = requests.get(f"{API}/admin/invites/sample-csv", headers=admin_headers, timeout=15)
        assert r.status_code == 200
        first = r.text.splitlines()[0]
        assert "batch" in first

    def test_export_invites_csv(self, admin_headers, created_test):
        r = requests.get(
            f"{API}/admin/tests/{created_test['id']}/invites/export-csv",
            params={"request_host": "https://host.example.com"},
            headers=admin_headers, timeout=30,
        )
        assert r.status_code == 200, r.text
        assert "text/csv" in r.headers.get("content-type", "")
        lines = r.text.splitlines()
        header = lines[0]
        for col in ["student_name", "email", "batch", "status", "test_link", "token", "created_at"]:
            assert col in header, f"Missing column {col} in export header: {header}"
        # At least one row should contain the request_host-prefixed link
        assert any("https://host.example.com/exam/" in ln for ln in lines[1:]), "test_link missing host prefix"

    def test_export_invites_csv_requires_auth(self, created_test):
        r = requests.get(f"{API}/admin/tests/{created_test['id']}/invites/export-csv", timeout=15)
        assert r.status_code == 401

    def test_live_progress_and_heartbeat(self, admin_headers, created_test, created_questions):
        # Create invite with batch
        r = requests.post(
            f"{API}/admin/tests/{created_test['id']}/invite",
            json={"email": f"TEST_live_{uuid.uuid4().hex[:6]}@ex.com",
                  "student_name": "TEST Live Student",
                  "batch": "LIVE-BATCH-1"},
            headers=admin_headers, timeout=15,
        )
        assert r.status_code == 200
        inv = r.json()
        hdr = {"Authorization": f"Bearer {inv['jwt']}"}
        # Start attempt
        sa = requests.post(f"{API}/student/attempt/start", headers=hdr, timeout=30)
        assert sa.status_code == 200
        attempt = sa.json()
        assert attempt.get("batch") == "LIVE-BATCH-1", "attempt didn't inherit batch"
        aid = attempt["id"]

        # Heartbeat
        hb = requests.post(
            f"{API}/student/attempt/{aid}/heartbeat",
            json={"current_question_index": 1},
            headers=hdr, timeout=15,
        )
        assert hb.status_code == 200, hb.text
        assert hb.json().get("ok") is True

        # Live progress
        lp = requests.get(
            f"{API}/admin/tests/{created_test['id']}/live-progress",
            headers=admin_headers, timeout=15,
        )
        assert lp.status_code == 200, lp.text
        data = lp.json()
        assert data["test_id"] == created_test["id"]
        assert "active_count" in data and "grading_count" in data and "submitted_count" in data
        assert "rows" in data
        row = next((r for r in data["rows"] if r["attempt_id"] == aid), None)
        assert row is not None, "new attempt not in live-progress rows"
        assert row["batch"] == "LIVE-BATCH-1"
        assert row["current_question_index"] == 1
        assert row["status"] == "in_progress"
        assert "elapsed_seconds" in row and row["elapsed_seconds"] >= 0
        assert "answered_count" in row
        assert "proctoring_flags_count" in row

    def test_live_progress_requires_auth(self, created_test):
        r = requests.get(f"{API}/admin/tests/{created_test['id']}/live-progress", timeout=15)
        assert r.status_code == 401

    def test_heartbeat_requires_auth(self):
        r = requests.post(
            f"{API}/student/attempt/{uuid.uuid4()}/heartbeat",
            json={"current_question_index": 0}, timeout=15,
        )
        assert r.status_code == 401

    def test_heartbeat_ownership_check(self, admin_headers, created_test):
        # Create invite A and B
        rA = requests.post(
            f"{API}/admin/tests/{created_test['id']}/invite",
            json={"email": f"TEST_ownA_{uuid.uuid4().hex[:4]}@ex.com", "student_name": "A"},
            headers=admin_headers, timeout=15,
        )
        rB = requests.post(
            f"{API}/admin/tests/{created_test['id']}/invite",
            json={"email": f"TEST_ownB_{uuid.uuid4().hex[:4]}@ex.com", "student_name": "B"},
            headers=admin_headers, timeout=15,
        )
        assert rA.status_code == 200 and rB.status_code == 200
        invA, invB = rA.json(), rB.json()
        hdrA = {"Authorization": f"Bearer {invA['jwt']}"}
        hdrB = {"Authorization": f"Bearer {invB['jwt']}"}
        saA = requests.post(f"{API}/student/attempt/start", headers=hdrA, timeout=30)
        assert saA.status_code == 200
        aidA = saA.json()["id"]
        # Student B hits A's heartbeat → 404
        hb = requests.post(
            f"{API}/student/attempt/{aidA}/heartbeat",
            json={"current_question_index": 2},
            headers=hdrB, timeout=15,
        )
        assert hb.status_code == 404, f"Expected 404 ownership reject, got {hb.status_code}"


# ---------- Cleanup ----------
@pytest.fixture(scope="session", autouse=True)
def cleanup(admin_headers, request):
    yield
    # delete test after all tests done
    try:
        tid = getattr(pytest, "shared_test_id", None)
        if tid:
            requests.delete(f"{API}/admin/tests/{tid}", headers=admin_headers, timeout=15)
    except Exception:
        pass
