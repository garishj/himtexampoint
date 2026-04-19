"""HIMT backend pytest suite — covers admin auth, tests, questions, invites, student flow, grading, ranksheet."""
import os
import io
import uuid
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "https://speak-assess-hub.preview.emergentagent.com").rstrip("/")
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
        payload = {
            "title": created_test["title"] + "_UPD",
            "description": "updated",
            "question_count": 3,
            "ttr_seconds": 6,
            "answer_duration_seconds": 25,
            "total_duration_minutes": 20,
            "proctoring_enabled": False,
        }
        r = requests.patch(f"{API}/admin/tests/{created_test['id']}", json=payload, headers=admin_headers, timeout=15)
        assert r.status_code == 200
        # Revert some
        requests.patch(
            f"{API}/admin/tests/{created_test['id']}",
            json={**payload, "title": created_test["title"], "question_count": 2, "proctoring_enabled": True},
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
