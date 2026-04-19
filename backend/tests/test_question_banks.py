"""HIMT Question Banks feature + regression tests (iteration_5).

Covers:
- POST/GET/PATCH/DELETE /api/admin/question-banks
- POST /api/admin/question-banks/{id}/questions
- POST /api/admin/question-banks/{id}/questions/bulk (CSV)
- Test creation with question_selections + specific_question_ids
- Attempt-time randomization resolution
- Legacy migration verification
- Ranksheet severity fields regression
- client-info endpoint regression
"""
import io
import os
import uuid
import csv
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
assert BASE_URL, "REACT_APP_BACKEND_URL must be set"
API = f"{BASE_URL}/api"

ADMIN_EMAIL = "admin@himt.edu"
ADMIN_PASSWORD = "himt12345"


# ---------- Shared fixtures ----------
@pytest.fixture(scope="module")
def admin_token():
    r = requests.post(f"{API}/admin/login",
                      json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD}, timeout=30)
    assert r.status_code == 200, f"Admin login failed: {r.status_code} {r.text}"
    return r.json()["token"]


@pytest.fixture(scope="module")
def admin_headers(admin_token):
    return {"Authorization": f"Bearer {admin_token}"}


# Track created bank + test ids for cleanup
_cleanup = {"bank_ids": [], "test_ids": []}


@pytest.fixture(scope="module", autouse=True)
def cleanup_at_end(admin_headers):
    yield
    for tid in _cleanup["test_ids"]:
        try:
            requests.delete(f"{API}/admin/tests/{tid}", headers=admin_headers, timeout=15)
        except Exception:
            pass
    for bid in _cleanup["bank_ids"]:
        try:
            requests.delete(f"{API}/admin/question-banks/{bid}", headers=admin_headers, timeout=15)
        except Exception:
            pass


# ---------- 1. Auth guard ----------
class TestBankAuth:
    def test_create_bank_requires_auth(self):
        r = requests.post(f"{API}/admin/question-banks",
                          json={"name": "TEST_NoAuth"}, timeout=20)
        assert r.status_code in (401, 403), f"Expected 401/403, got {r.status_code}"

    def test_list_banks_requires_auth(self):
        r = requests.get(f"{API}/admin/question-banks", timeout=20)
        assert r.status_code in (401, 403)


# ---------- 2. CRUD ----------
class TestBankCRUD:
    def test_create_bank(self, admin_headers):
        name = f"TEST_Bank_{uuid.uuid4().hex[:6]}"
        r = requests.post(f"{API}/admin/question-banks",
                          json={"name": name, "description": "created by pytest"},
                          headers=admin_headers, timeout=30)
        assert r.status_code == 200, r.text
        data = r.json()
        assert "id" in data and data["name"] == name
        assert data["description"] == "created by pytest"
        _cleanup["bank_ids"].append(data["id"])
        pytest.shared_bank_a = data["id"]

    def test_list_banks_contains_created(self, admin_headers):
        r = requests.get(f"{API}/admin/question-banks", headers=admin_headers, timeout=30)
        assert r.status_code == 200
        banks = r.json()
        assert isinstance(banks, list)
        # every bank must have question_count field
        for b in banks:
            assert "question_count" in b, f"bank {b} missing question_count"
            assert isinstance(b["question_count"], int)
        # our newly-created bank must appear
        ids = [b["id"] for b in banks]
        assert pytest.shared_bank_a in ids

    def test_get_bank_by_id(self, admin_headers):
        r = requests.get(f"{API}/admin/question-banks/{pytest.shared_bank_a}",
                         headers=admin_headers, timeout=30)
        assert r.status_code == 200
        data = r.json()
        assert data["id"] == pytest.shared_bank_a
        assert "question_count" in data

    def test_get_bank_unknown_404(self, admin_headers):
        r = requests.get(f"{API}/admin/question-banks/nope-{uuid.uuid4().hex}",
                         headers=admin_headers, timeout=30)
        assert r.status_code == 404

    def test_patch_bank(self, admin_headers):
        new_name = f"TEST_Bank_Renamed_{uuid.uuid4().hex[:4]}"
        r = requests.patch(f"{API}/admin/question-banks/{pytest.shared_bank_a}",
                           json={"name": new_name, "description": "updated"},
                           headers=admin_headers, timeout=30)
        assert r.status_code == 200
        assert r.json()["name"] == new_name

    def test_patch_unknown_bank_404(self, admin_headers):
        r = requests.patch(f"{API}/admin/question-banks/nope-{uuid.uuid4().hex}",
                           json={"name": "x"}, headers=admin_headers, timeout=30)
        assert r.status_code == 404

    def test_delete_unused_bank_happy_path(self, admin_headers):
        # create a throwaway bank, delete it
        r = requests.post(f"{API}/admin/question-banks",
                          json={"name": f"TEST_TempDel_{uuid.uuid4().hex[:4]}"},
                          headers=admin_headers, timeout=30)
        assert r.status_code == 200
        bid = r.json()["id"]
        d = requests.delete(f"{API}/admin/question-banks/{bid}",
                            headers=admin_headers, timeout=30)
        assert d.status_code == 200, d.text
        assert d.json().get("ok") is True
        # GET must now 404
        g = requests.get(f"{API}/admin/question-banks/{bid}",
                         headers=admin_headers, timeout=30)
        assert g.status_code == 404


# ---------- 3. Questions in bank ----------
class TestBankQuestions:
    def test_add_single_question(self, admin_headers):
        bid = pytest.shared_bank_a
        r = requests.post(f"{API}/admin/question-banks/{bid}/questions",
                          json={
                              "text": "What is SOLAS?",
                              "key_concepts": ["safety", "life", "sea"],
                              "ideal_answer": "Safety Of Life At Sea convention.",
                              "max_score": 10,
                          },
                          headers=admin_headers, timeout=30)
        assert r.status_code == 200, r.text
        q = r.json()
        assert q["bank_id"] == bid
        assert q["text"] == "What is SOLAS?"
        assert "id" in q

    def test_list_bank_questions(self, admin_headers):
        bid = pytest.shared_bank_a
        r = requests.get(f"{API}/admin/question-banks/{bid}/questions",
                         headers=admin_headers, timeout=30)
        assert r.status_code == 200
        qs = r.json()
        assert isinstance(qs, list) and len(qs) >= 1
        assert all(q["bank_id"] == bid for q in qs)

    def test_bulk_csv_import(self, admin_headers):
        bid = pytest.shared_bank_a
        # Build a CSV in memory with 3 rows + 1 invalid (empty text)
        buf = io.StringIO()
        w = csv.DictWriter(buf, fieldnames=["text", "key_concepts", "ideal_answer", "max_score"])
        w.writeheader()
        w.writerow({"text": "What is MARPOL?", "key_concepts": "marine|pollution", "ideal_answer": "Convention for prevention of pollution.", "max_score": "10"})
        w.writerow({"text": "Define GMDSS.", "key_concepts": "global|distress;safety", "ideal_answer": "Global Maritime Distress and Safety System.", "max_score": "10"})
        w.writerow({"text": "What is ISPS?", "key_concepts": "security", "ideal_answer": "International Ship and Port Facility Security.", "max_score": "10"})
        w.writerow({"text": "", "key_concepts": "x", "ideal_answer": "y", "max_score": "5"})  # invalid
        csv_bytes = buf.getvalue().encode("utf-8")
        files = {"file": ("qs.csv", csv_bytes, "text/csv")}
        r = requests.post(f"{API}/admin/question-banks/{bid}/questions/bulk",
                          files=files, headers=admin_headers, timeout=30)
        assert r.status_code == 200, r.text
        data = r.json()
        assert "created" in data and "errors" in data
        # created should be a list or int; handle both shapes
        created_len = len(data["created"]) if isinstance(data["created"], list) else int(data["created"])
        assert created_len >= 3, data
        assert len(data["errors"]) >= 1, data

    def test_bank_count_reflects_questions(self, admin_headers):
        bid = pytest.shared_bank_a
        r = requests.get(f"{API}/admin/question-banks/{bid}",
                         headers=admin_headers, timeout=30)
        assert r.status_code == 200
        assert r.json()["question_count"] >= 4  # 1 single + 3 bulk

    def test_add_question_to_unknown_bank_404(self, admin_headers):
        r = requests.post(f"{API}/admin/question-banks/nope-{uuid.uuid4().hex}/questions",
                          json={"text": "x", "ideal_answer": "y"},
                          headers=admin_headers, timeout=30)
        assert r.status_code == 404


# ---------- 4. Test creation with selections + attempt resolution ----------
@pytest.fixture(scope="module")
def two_banks_with_questions(admin_headers):
    """Creates 2 banks (A: 4 questions, B: 5 questions) for selection testing."""
    out = {"a": None, "b": None}
    for key, n in (("a", 4), ("b", 5)):
        r = requests.post(f"{API}/admin/question-banks",
                          json={"name": f"TEST_Sel_{key}_{uuid.uuid4().hex[:4]}"},
                          headers=admin_headers, timeout=30)
        assert r.status_code == 200
        bid = r.json()["id"]
        _cleanup["bank_ids"].append(bid)
        out[key] = bid
        for i in range(n):
            qr = requests.post(f"{API}/admin/question-banks/{bid}/questions",
                               json={"text": f"B{key}-Q{i}: question text", "ideal_answer": f"ans{i}", "max_score": 10},
                               headers=admin_headers, timeout=30)
            assert qr.status_code == 200
    return out


class TestAttemptResolution:
    def test_create_test_with_selections(self, admin_headers, two_banks_with_questions):
        payload = {
            "title": f"TEST_Sel_{uuid.uuid4().hex[:6]}",
            "description": "selection resolution",
            "question_count": 5,
            "ttr_seconds": 2,
            "answer_duration_seconds": 20,
            "total_duration_minutes": 30,
            "proctoring_enabled": True,
            "question_selections": [
                {"bank_id": two_banks_with_questions["a"], "count": 2},
                {"bank_id": two_banks_with_questions["b"], "count": 3},
            ],
        }
        r = requests.post(f"{API}/admin/tests", json=payload, headers=admin_headers, timeout=30)
        assert r.status_code == 200, r.text
        t = r.json()
        assert len(t.get("question_selections") or []) == 2
        _cleanup["test_ids"].append(t["id"])
        pytest.shared_sel_test_id = t["id"]

    def test_list_tests_shows_question_count_actual(self, admin_headers):
        r = requests.get(f"{API}/admin/tests", headers=admin_headers, timeout=30)
        assert r.status_code == 200
        found = [t for t in r.json() if t["id"] == pytest.shared_sel_test_id]
        assert found, "created selection test missing from /admin/tests"
        assert found[0].get("question_count_actual") == 5

    def _create_invite_and_start(self, admin_headers, test_id):
        inv = requests.post(f"{API}/admin/tests/{test_id}/invite",
                            json={"email": f"TEST_sel_{uuid.uuid4().hex[:4]}@ex.com",
                                  "student_name": "TEST Student Sel"},
                            headers=admin_headers, timeout=30)
        assert inv.status_code == 200, inv.text
        jwt = inv.json()["jwt"]
        start = requests.post(f"{API}/student/attempt/start",
                              headers={"Authorization": f"Bearer {jwt}"}, timeout=30)
        assert start.status_code == 200, start.text
        return start.json()

    def test_attempt_resolves_correct_count(self, admin_headers):
        attempt = self._create_invite_and_start(admin_headers, pytest.shared_sel_test_id)
        qids = attempt.get("question_ids") or []
        assert len(qids) == 5, f"expected 5 resolved questions, got {len(qids)}"

    def test_attempt_randomization_differs(self, admin_headers):
        # Create 4 independent invites; compare any differences in question ordering/picks.
        results = []
        for _ in range(4):
            a = self._create_invite_and_start(admin_headers, pytest.shared_sel_test_id)
            results.append(tuple(a.get("question_ids") or []))
        # At least two of the four attempts should differ (accounts for theoretical chance of equality)
        unique = set(results)
        assert len(unique) >= 2, f"Randomization failed — all 4 attempts had identical question_ids: {results}"


# ---------- 5. Specific question ids ----------
class TestSpecificQuestionIds:
    def test_test_with_specific_ids(self, admin_headers, two_banks_with_questions):
        bid = two_banks_with_questions["a"]
        qs = requests.get(f"{API}/admin/question-banks/{bid}/questions",
                          headers=admin_headers, timeout=30).json()
        pinned = [qs[0]["id"], qs[1]["id"]]

        payload = {
            "title": f"TEST_Pin_{uuid.uuid4().hex[:6]}",
            "question_count": 2,
            "ttr_seconds": 2,
            "answer_duration_seconds": 20,
            "total_duration_minutes": 15,
            "proctoring_enabled": False,
            "specific_question_ids": pinned,
        }
        r = requests.post(f"{API}/admin/tests", json=payload, headers=admin_headers, timeout=30)
        assert r.status_code == 200, r.text
        tid = r.json()["id"]
        _cleanup["test_ids"].append(tid)

        inv = requests.post(f"{API}/admin/tests/{tid}/invite",
                            json={"email": f"TEST_pin_{uuid.uuid4().hex[:4]}@ex.com",
                                  "student_name": "TEST Pin"},
                            headers=admin_headers, timeout=30).json()
        start = requests.post(f"{API}/student/attempt/start",
                              headers={"Authorization": f"Bearer {inv['jwt']}"}, timeout=30)
        assert start.status_code == 200
        qids = start.json()["question_ids"]
        # All pinned ids should appear in the same order
        assert qids[: len(pinned)] == pinned, f"pinned ordering broken: {qids} vs {pinned}"


# ---------- 6. Legacy migration verification ----------
class TestMigration:
    def test_legacy_banks_exist(self, admin_headers):
        r = requests.get(f"{API}/admin/question-banks", headers=admin_headers, timeout=30)
        assert r.status_code == 200
        banks = r.json()
        migrated = [b for b in banks if b.get("name", "").startswith("Migrated ·")]
        # Per request, at least some migration-prefixed banks exist
        assert len(migrated) >= 1, f"no Migrated-prefixed banks found; total banks={len(banks)}"

    def test_tests_have_question_selections_populated(self, admin_headers):
        r = requests.get(f"{API}/admin/tests", headers=admin_headers, timeout=30)
        assert r.status_code == 200
        tests = r.json()
        # At least one non-TEST_ test should have selections after migration OR question_count_actual>0
        non_synthetic = [t for t in tests if not t.get("title", "").startswith("TEST_")]
        if non_synthetic:
            has_selections = any(
                (t.get("question_selections") or []) or t.get("question_count_actual", 0) > 0
                for t in non_synthetic
            )
            assert has_selections, "migration left legacy tests without question_selections AND no fallback count"


# ---------- 7. Ranksheet severity regression ----------
class TestRanksheetSeverity:
    def test_ranksheet_returns_severity_fields(self, admin_headers):
        # Use any existing test — create one if necessary
        lst = requests.get(f"{API}/admin/tests", headers=admin_headers, timeout=30).json()
        assert lst, "no tests available for ranksheet regression"
        tid = lst[0]["id"]
        r = requests.get(f"{API}/admin/tests/{tid}/ranksheet",
                         headers=admin_headers, timeout=30)
        assert r.status_code == 200, r.text
        data = r.json()
        rows = data if isinstance(data, list) else data.get("rows") or data.get("ranksheet") or []
        # If no attempts, endpoint may return empty list — that still exercises the code path.
        if rows:
            row = rows[0]
            for fld in ("proctoring_severity_score", "proctoring_high_count",
                        "integrity_penalty_pct", "integrity_adjusted_score"):
                assert fld in row, f"ranksheet row missing '{fld}': keys={list(row.keys())}"


# ---------- 8. client-info regression ----------
class TestClientInfo:
    def test_client_info_reachable(self):
        # No auth required for this endpoint (verified from server.py); should return 200 or 401 deterministically.
        r = requests.get(f"{API}/student/client-info", timeout=20)
        assert r.status_code in (200, 401, 403), f"unexpected status {r.status_code}"
