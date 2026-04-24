# HIMT — Secure Oral Assessment Platform

## Problem Statement
Secure, web-based oral assessment portal for BSM DNS Sponsorship screening. Replaces MCQs with Real-time Voice-Response (RVR): questions displayed, students speak answers on webcam, AI (STT+GPT) grades transcripts, human evaluator finalizes. Includes extensive proctoring (360° env scan, ID OCR, lockdown browser, gaze tracking, audio fingerprinting) and an Admin/Evaluator dashboard.

## Architecture (refactored Feb 2026)
- **Frontend**: React 19 + Tailwind + Shadcn UI (Fraunces / Inter / IBM Plex Mono)
- **Backend**: FastAPI + Motor (MongoDB) + emergentintegrations — *modular router layout*:
  - `server.py` — thin app assembler (startup/shutdown, router mounting, CORS, ~130 LOC)
  - `core.py` — shared: `db`, env, auth deps (`require_admin`, `require_student`), helpers (`now_iso`, `make_token`, `decode_token`, `hash_pwd`), `resolve_questions_for_test`, `save_upload`
  - `models.py` — all Pydantic request/response models
  - `grading.py` — background tasks: `grade_attempt_task`, `_grade_answer`, `transcribe_answer_task`, `build_live_progress`
  - `routers/admin_routes.py` — all `/admin/*` endpoints (login, tests, banks, invites, attempts, grading, ranksheet, docs, health, live-progress REST)
  - `routers/student_routes.py` — all `/student/*` endpoints (verify, attempt lifecycle, ID OCR, env-scan, answer, recording, proctoring-event, submit, heartbeat, env-scan-handoff)
  - `routers/public_routes.py` — `/public/*` (phone env-scan upload), `/files/{path}`, `/`
  - `routers/websockets.py` — `register_websockets(app)` wires `/api/ws/admin/live-progress/{test_id}`
- **STT**: Browser Web Speech API (zero-cost, real-time, en-IN). Server-side Whisper only when `ENABLE_SERVER_WHISPER=1`.
- **Grading LLM**: GPT-5.1 via Emergent LLM key; GPT-4o Vision for ID OCR
- **Storage**: Emergent Object Storage (videos, audio, ID cards)
- **Auth**: JWT admin login + one-time JWT student invite links

## Implemented — 24 Apr 2026 late (invite-for-wrong-test bugfix)
Garish reported: admin created an invite for the Sample test's "SampleIII" batch, but the invite link opened "Engineering Test". Root cause was `attachAndSelectBatch` in `InvitesPanel` silently auto-attaching a batch from another test onto the currently-active test and creating the invite under it — no confirmation, no visible indicator.

**Fixes**:
- **Prominent "For test: {title}" banner** above the Create-invite form so the admin always sees which test they are creating invites for. Unmissable — dark navy bar in the form header.
- **Explicit confirmation dialog** when the admin picks a batch from "Other batches (auto-attach)" group: shows the exact test title and warns that the invite will go under that test (not the test where the batch originated). OK to proceed, Cancel to abort.
- `InvitesPanel` now receives `testTitle` prop sourced from the tests array in `AdminDashboard`.
- 27/27 refactor + iteration-6 regression tests pass.


## Implemented — 24 Apr 2026 evening (Service Account fallback)
OAuth path kept choking on Workspace consent-screen config. Added a second auth mode that bypasses OAuth entirely — the **Service Account + shared folder** flow most production Drive integrations use.
- `drive_storage.py` now supports two modes keyed by `mode: "oauth"` vs `mode: "service_account"`. `_service_from_doc` builds `SAcreds.from_service_account_info` for SA mode and skips token-refresh bookkeeping (SA creds auto-refresh transparently).
- `_ensure_root_folder` is SA-aware: for service accounts the folder_id is explicitly provided by the admin at connect time (SA's own Drive is empty and useless; the admin's real Workspace account owns the folder and shares it with the SA email).
- **New endpoint `POST /admin/drive/service-account`** accepts a multipart upload of the JSON key file + a `folder_id` query param; validates the JSON has `client_email` + `private_key`, then smoke-tests the connection by listing that folder's contents before committing. Bad folder / missing share rolls back with a helpful error.
- **Frontend dialog** (click Connect Drive → opens a modal) walks the admin through the 7-step setup with inline links to Google Cloud Console → IAM → Service Accounts and drive.google.com, a file picker for the JSON, and a folder-ID input. On success the pill flips to green.
- OAuth mode still exists and works (same endpoint), but the UI now prefers SA because it's bulletproof.
- 13/13 refactor-regression tests pass.


## Implemented — 24 Apr 2026 afternoon (Google Drive as primary storage)
The Emergent Object Storage outage dragged on. Shipped a full Google Drive integration so HIMT can ride out the outage (and any future one) on a 500 GB Workspace Drive they already own.
- **OAuth2 "Login with Google" flow** (scope `drive.file` — safest; only files our app creates). Admin connects once from the Admin Dashboard; credentials persist in `db.drive_credentials` (`owner: "global"`).
- **`drive_storage.py`** module: `put_to_drive`, `get_from_drive`, `get_range_from_drive` (supports byte-range passthrough for video scrubbing), `drive_status` (live quota), `disconnect`, auto-refresh of expired access tokens.
- **Async wrappers in `storage.py`**: `put_async` / `get_async` / `get_range_async` → route through Drive when connected, else fall through to existing cloud → local-disk logic. `core.save_upload`, `routers/public_routes.py` `/files/{path}`, `routers/admin_routes.py` download route, and `routers/student_routes.py` recording-finalize all migrated.
- **Admin endpoints**: `GET /admin/drive/connect`, `GET /admin/drive/callback`, `GET /admin/drive/status`, `POST /admin/drive/disconnect`.
- **Frontend `DrivePill`** in Admin Dashboard header: shows "Connect Drive" when disconnected, shows live usage/quota (e.g. "Drive: 0.2/15 GB") when connected. Click to disconnect.
- **ENV additions**: `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_DRIVE_REDIRECT_URI`, `FRONTEND_URL`. OAuth consent screen type: Internal (Workspace — no verification needed).
- **Requirements added**: `google-api-python-client==2.185.0`, `google-auth-httplib2==0.2.0`, `google-auth-oauthlib==1.2.2`.
- Regression: 31/31 pass. Connect button verified live on 1600×900 admin viewport.
- **User action remaining**: click "Connect Drive" in the Admin Dashboard, sign in as project@himtcollege.com, approve access. Then all new exam uploads will land in the "HIMT Exam Recordings" folder in that Drive.


## Implemented — 24 Apr 2026 (Mic Check pre-flight)
- **Pre-exam Mic Check added to Environment Check (Step 01)**. After the candidate enables camera+mic, a new `mic-check-panel` appears with a "Test My Mic" button. Clicking records 4 s from the already-granted session stream, runs a real-time AudioContext VU meter, measures peak RMS, and plays the clip back so the student HEARS their own voice before the exam starts.
  - Threshold: peak RMS ≥ 0.02 → passes (green check, Proceed unlocked).
  - Below threshold → clear guidance to switch mic device and retest.
  - Works with wired, USB, Bluetooth and built-in mics — NO device is blocked.
  - Gated into `canProceed`, so a candidate cannot enter the test without proving the mic captures their voice.
  - Directly addresses the bug where wired-headset students at the last exam had their spoken answers lost.
- 13/13 refactor-regression tests pass.


## Implemented — 23 Apr 2026 late (monolithic recording + ranksheet cleanup)
- **Ranksheet stripped of severity/penalty/adjusted columns**. Formula simplified to `Final = AI × 0.4 + Human × 0.6`. Admin-visible columns now: Rank · Candidate · AI · Human · Final · Max · Status · Action. Backend unchanged (fields still persisted so nothing breaks).
- **Webcam + screen recording switched to MONOLITHIC** (no more chunking). `sessionMedia.js` now runs a single `MediaRecorder` with NO `timeslice` from Environment Check until submit; accumulated `ondataavailable` blobs become ONE webm on `stop()`. On submit, `POST /recording` uploads the full session in one request (5× exp-backoff retries, 4-min timeout per attempt). Eliminates the 14-30 s truncation bug caused by chunk uploads queuing up under network stress. Verified live: 60 MB upload → 200 OK in 9.3 s → admin byte-range playback works.
- **Answer audio now retries 5× with exp-backoff** (800 ms → 12.8 s) on upload failure — previously silently dropped. User-facing toast tells the invigilator if the answer didn't persist after all retries.
- **Screen recording** also switched to monolithic (400 kbps @ 10 fps watermarked).
- **Removed dead code**: `/recording-finalize` call from LiveTest (backend endpoint remains for backward-compat); `screenChunkUploaderRef`; `getSessionWebcamChunkUploader`; `makeChunkUploader` import.
- 31/31 regression tests pass.


## Implemented — 23 Apr 2026 evening (circuit breaker + low-bitrate recording)
Root cause diagnosed for Garish Jerome's "webcam only recorded 30 seconds" + "360° preview is black" reports: during the Object Storage outage, every single PUT was taking ~7s (3 retries × 1/2/4s backoff) before falling back to disk. With a webcam chunk every 5s, the upload queue permanently grew, timed out at 45s per chunk, and only ~30s of the session survived.

**Fixes**:
- **Circuit breaker in `storage.py`**: after 2 consecutive cloud-PUT failures the breaker OPENS — all subsequent writes short-circuit straight to local disk (0 retries, ~0.15 s each vs ~7 s). After a 60 s cool-down it half-opens and probes Object Storage; on success normal cloud writes resume. Verified live with 20 chunks: first 2 took ~3.5s each (probing), the remaining 18 averaged **0.15s each** — well under the 5s timeslice.
- **Webcam capture downsampled to 640×360 @ 15fps / 250 kbps**: `getCamMicStream()` + `sessionMedia.startSessionWebcamRecording`. A full 30-minute session now produces ~60 MB total and each 5 s chunk is ~150 KB — tiny enough to upload in under a second on shipboard Wi-Fi.
- **Guard against `attempt?.id` being undefined in `EnvironmentCheck.jsx`**: if the candidate clicks "Enable Camera" before `/student/attempt/start` has returned, we now show a "please wait 2 seconds" toast instead of silently starting a recorder that has nowhere to upload chunks.
- **Admin pill API** `/api/admin/health/storage` now exposes `circuit_breaker_open` so operators can see the breaker state at a glance.
- **End-to-end verification**: real chunk upload → `recording-finalize` concatenates 20 chunks into a 2.2 MB final file in 0.12 s; 360° env-scan 1 MB upload succeeds, `/api/files/{path}` serves full + byte-range (206) with correct `video/webm` MIME. 31/31 regression tests pass.


## Implemented — 23 Apr 2026 (critical storage-outage resilience)
- **Emergent Object Storage outage mitigation**: Confirmed live outage — PUT endpoint returning `500 Internal Server Error` 100% of attempts (init still works). Was blocking every ID upload, 360° scan video, chunked recording and answer audio.
- **`storage.py` redesigned** with transparent **local-disk fallback** at `/app/backend/uploads/{path}`:
  - `put_object` retries Object Storage 3× with exp backoff (1s/2s/4s) and stale-key recovery on 403, then silently falls back to disk. Never raises.
  - `get_object` and `get_object_range` prefer the local copy first (so files written during the outage are readable by admins immediately), then Object Storage.
  - Range-request slicing implemented for disk-backed files → admin video scrubber still works on fallback-stored session recordings.
  - Sidecar `.ct` files preserve content-type so served MIME stays correct.
- **Uniform interface** — no callers changed. `save_upload`, `admin/student/public` routers, grading pipeline all keep working without edits.
- **Verified end-to-end** through public env-scan upload → DB records updated → file retrievable via `/api/files/{path}` with both full and `Range` downloads.
- Regression: 31/31 non-Whisper backend tests pass.
- **Sent escalation to support@emergent.sh** (user action) — the root-cause fix lives on the Emergent Object Storage side.


## Implemented — 23 Apr 2026 (MobileEnvScan hotfix)
- **Single-viewport mobile layout**: `MobileEnvScan.jsx` now uses `h-[100svh]` with `env(safe-area-inset-bottom)` padding so content fits in one view on every mobile browser without scrolling.
- **Red "Start 360° Scan" button repositioned**: moved from the page-bottom edge (where Samsung/Android nav bars were clipping it) into a gradient overlay inside the camera preview — large, high-contrast, impossible to miss.
- **360° upload resilience**: Added exponential-backoff retry (4 attempts: 1s, 2s, 4s) for the phone-side upload. Retained blob in memory so user doesn't need to re-record. Added "Try Again" button after retries exhausted. 404/400 errors (invalid/consumed links) short-circuit without pointless retries.
- **Backend**: `public_env_scan_upload` now catches storage exceptions and returns **503** (not 500) so clients correctly treat Emergent Object Storage flakes as transient. Exceptions are logged with attempt_id + handoff_token for easier triage.


## Implemented — Feb 2026 (iteration 10)
### Refactor (this iteration)
- **P0 Refactor**: `server.py` split from 1662 lines into 8 small, focused modules. All public URLs preserved — 0 regressions. Verified with 96/96 pytest (backend_test.py + test_iteration5_bugfixes.py + test_question_banks.py + test_refactor_regression.py).
- WebSocket `/api/ws/admin/live-progress/{test_id}` still mounted correctly via `register_websockets(app)` helper.

### Test-taker-reported bug fixes (this iteration)
- **Camera feed black-screen in Environment Check & LiveTest**: replaced brittle `useEffect`-on-stream binding with callback-refs that re-bind `srcObject` on every mount (covers remount races on some Windows laptops). Applied to `EnvironmentCheck.jsx` main + ID preview `<video>` elements and the `LiveTest.jsx` mini webcam preview.
- **ID capture failing silently**: `snapshot()` now `await`s a `waitForVideoReady()` loop (videoWidth > 0 & readyState ≥ 2) up to 4s before drawing — prevents all-black canvas captures that OCR could never resolve.
- **Captured ID preview**: students now see the exact JPEG that was sent to OCR, with a prominent "Retake ID" button. Lets them spot blur / glare / cropped ID before being rejected.
- **Submission resilience**: `finalize()` in `LiveTest.jsx` now retries each recording upload 3× with exp-backoff and no longer strands the candidate on failure — a new `submit_failed` phase shows an "Retry Submission" button + clear instructions ("Do NOT close this tab"). Submission API call itself is also retried 3×.

### Auto-close tab on TestComplete
- Visible 10-second countdown → `window.close()` → graceful fallback copy when close is blocked.

## Implemented — prior iterations
- Admin login (admin@himt.edu / himt12345), Evaluator Console dashboard
- Tests CRUD with batch assignment, IST-scheduled windows, proctoring toggles (9)
- Question Banks: separate collection; CSV bulk import; one-shot legacy migration
- Test-time question selection: random sample per attempt via `question_selections`
- Student invites with batch field, one-time JWT; bulk CSV upload / export
- Student flow: StudentGate → EnvironmentCheck (camera + ID OCR + 4-dir env scan OR phone QR 360° scan) → LiveTest (5-sec VAD, webcam + watermarked screen + mic recording, proctoring events, heartbeats) → TestComplete (auto-close)
- Continuous session recording starts in EnvironmentCheck via `lib/sessionMedia.js` singleton; persists through LiveTest; released only on submit
- Force `Entire Screen` share + auto-fullscreen lockdown
- Silent STT: Web Speech API runs in background (auto-restarts on end)
- Watermarked screen recording: canvas-composited diagonal tiling w/ Name · Attempt ID · IP + timestamp badge
- 9 proctoring toggles wired end-to-end
- Live Monitor: WebSocket live-progress @ 2.5s with REST polling fallback
- Rank sheet with integrity scoring (severity penalty, cap 20%)
- Bulk delete attempts + auto-refresh ranksheet
- Admin HTML docs: Student Instructions + Admin Manual (download → Print → Save PDF)
- 360° scan video + captured ID shown in Admin Attempt Grade

## Key API (unchanged post-refactor)
- `/api/admin/login`, `/api/admin/me`
- `/api/admin/tests` (CRUD), `/api/admin/tests/{id}/ranksheet`
- `/api/admin/question-banks` (CRUD + /questions + /questions/bulk)
- `/api/admin/tests/{id}/invite`, `/api/admin/invites/bulk-delete`, `/api/admin/tests/{id}/invites/export-csv`
- `/api/admin/tests/{id}/live-progress`, `/api/ws/admin/live-progress/{id}?token=…`
- `/api/admin/attempts`, `/api/admin/attempts/bulk-delete`, `/api/admin/attempts/{id}/grade`, `/api/admin/attempts/{id}/regrade-ai`
- `/api/admin/docs/student-instructions`, `/api/admin/docs/admin-manual`
- `/api/student/verify`, `/api/student/attempt/start`, `/api/student/attempt/{id}`
- `/api/student/attempt/{id}/{id-card,env-scan,answer,recording,submit,heartbeat,proctoring-event,env-scan-handoff,env-scan-status}`
- `/api/student/client-info`
- `/api/public/env-scan/{token}` (GET + POST upload)
- `/api/files/{path}` (auth via Bearer or `?auth=<jwt>` for `<video src>`)

## Key DB schema
- `tests`: id, title, scheduled_start/end, proctoring_config, question_selections, specific_question_ids, batches
- `question_banks`: id, name, description, is_auto_migrated
- `questions`: id, bank_id OR test_id (legacy), text, key_concepts, ideal_answer, max_score
- `tokens`: id, jwt, email, student_name, batch, test_id, is_used, used_at, expires_at
- `attempts`: id (unique), token_id (unique), test_id, status (in_progress|grading|submitted|graded), id_card_path, id_ocr, env_scan_paths, env_scan_video_path, webcam_recording_path, screen_recording_path, proctoring_flags, ai_total_score, human_total_score, final_score, question_ids, current_question_index, last_activity_at
- `answers`: id, attempt_id, question_id, audio_path, transcription, transcription_status, transcription_source, ai_score, human_score, feedback
- `env_scan_handoffs`: id (unique), attempt_id, consumed_at, video_path
- `files`: id, storage_path, attempt_id, content_type, size, is_deleted

## Remaining / Backlog
- **P1**: Email dispatcher (Resend/SendGrid) for invite links + scheduled reminders (24h, 1h prior)
- **P2**: Embed Mobile QR directly into invite email to reduce onboarding friction
- **P2**: "Device Preflight" panel on StudentGate (mic / cam / network test before commitment)
- **P2**: MediaPipe FaceMesh refinement for gaze (vs. current FaceDetector)
- **P2**: Admin "Duplicate Test" action (clone questions + proctoring → new batch/schedule)
- **P3**: Wrap `/heartbeat` body in Pydantic `HeartbeatIn` model (currently accepts raw dict for backwards-compat — `network` field already validated)
- **P3**: Move CORS middleware registration before `include_router` (style)

## Recently resolved (Feb 2026 iteration 19 — download button hotfix)
- ✅ **Download button was silent-failing**: the hand-rolled `fetch()` in `RecordingCard` swallowed errors in a `catch (_e) {}` block. Rewrote to use the shared `adminApi()` axios instance with `responseType: "blob"` + proper toast-surfaced errors, disabled state while in-flight, and explicit DOM-attached `<a>` click for reliable download event firing. Verified via Playwright: click → `DOWNLOAD FIRED: Sunaina Sangeet_Webcam.webm`.

## Recently resolved (Feb 2026 iteration 18 — Student Guide v2 rewrite)
- ✅ **Student Guide (`/app/backend/student_instructions.py`) rewritten** for the current flow:
  - Added mandatory **"Audio & Headset Rules"** section (#2): wired headsets / earphones only; AirPods, Bluetooth earbuds, wireless collar mics explicitly prohibited. Includes "if you only have wireless, remove them and use the built-in mic" guidance.
  - Removed all cheat-roadmap technical terms the old doc leaked: audio fingerprint, IP watermark, OBS/ManyCam, virtual camera software, Alt-Tab/Tab-switch references, severity 1/2/3 numbers, "getDisplayMedia", Web Speech API, gaze tracking mechanics.
  - Removed the obsolete "Webcam (4 angles) fallback" section — phone QR is now the single path.
  - Removed ID-name OCR match % (we capture only, no verify).
  - Renamed "Pre-flight" → "Pre-test" throughout.
  - Added macOS screen-recording help for the grey-Share button case.
  - Added sections for new on-screen indicators: connection-quality pill, chunk-upload queue badge, mic-silence warning banner.
  - Removed the explicit "violations table" and replaced with neutral "Rules of the Examination" (tells candidates what TO do without revealing detection internals).
- Refactor regression: 13/13 pass; `/api/admin/docs/student-instructions` still gated by admin JWT + serves HTML with `Content-Disposition: attachment`.

## Recently resolved (Feb 2026 iteration 17 — 7-issue candidate-experience sprint)
- ✅ **#2 Question-count hard cap** (`/app/backend/routers/student_routes.py` + `core.py`): Admin-set `question_count` now ALWAYS caps the resolved list, regardless of `question_selections` / `specific_question_ids`. Previously the cap was skipped whenever bank-selections existed → admin set 10, overlapping banks delivered 17 to the candidate. Verified: bank-sel count=4 + question_count=3 ⇒ exactly 3 questions.
- ✅ **#4 Mic silence / earpod resilience** (`/app/frontend/src/lib/micHealth.js` + LiveTest wiring): new `startMicHealthMonitor()` watches the session mic via AudioContext, listens for `track.onended` + `navigator.mediaDevices.devicechange`, and surfaces a persistent red banner when the mic goes silent for 6+ seconds. Catches the "I connected my earpods mid-test and nothing was recording" scenario.
- ✅ **#3 Video streaming (true Range) + candidate-named download**: `/api/files/{path}` now passes the client's `Range` header through to the object-storage backend first (server-side slicing, no full-file load). Falls back to in-memory slicing only when storage returns 200. New endpoint `GET /admin/attempts/{id}/download/{kind}` streams webcam/screen/env_scan/id_card artifacts with `Content-Disposition: filename="Kirtan S Vakil_Webcam.webm"`. Per-recording **Download** buttons added to the Admin grading page.
- ✅ **#5 Dashboard lazy-load**: `useEffect` dispatches API calls per **active tab** only (no more parallel `invites+attempts+ranksheet` barrage on every test switch). Ranksheet loads only when the Rank Sheet tab is clicked.
- ✅ **#6 Low-network chunk resilience**: `makeChunkUploader` now runs **5 retries with 800ms → 12.8s exponential backoff** (was 2 retries). Per-chunk timeout 45s. Added `onQueueChange` callback powering a new HUD pill "**Uploading · N**" so low-signal candidates see their recordings catching up.
- ✅ **#7 TTR instructions before the test**: big "What to expect" card on the Start-Examination screen showing the test's actual `ttr_seconds` + total question count + "Answer out loud, no typing". Mid-test a blue pulsing `→ Speak your answer now` prompt appears during the TTR window.
- ✅ **#1 Loading skeleton**: new `testsLoading` flag + spinner skeleton on the Tests tab so slow-network admins no longer see the misleading "No tests yet" empty state while `/admin/tests` is still in flight.

**Backend regression**: 111/123 pass; 12 failures are all transient object-storage-backend 500s (`objstore/api/v1/storage/objects/...` 500 errors caused by the storage backend flaking, not by this iteration's code). The new 5-retry chunk uploader actually HARDENS real candidates against exactly this class of failure.

## Recently resolved (Feb 2026 iteration 16 — All-tests view + video seek + AI score editing)
- ✅ **"All tests" aggregate view**: new option at the top of the Active Test dropdown. When selected, Attempts tab shows every attempt across every test (445 historical attempts across 131 tests were always in the DB — they were just hidden by the single-test filter). Added **Search, Test filter, Status filter** toolbar + new Test column in table. Invites + Rank Sheet + Live Monitor tabs display a polite "pick a single test" hint in this mode (they're inherently per-test). **No data was ever deleted** — confirmed via curl (`/admin/attempts` returns 445 rows across 131 distinct test_ids).
- ✅ **Video scrub / seek (HTTP Range)**: `/api/files/{path}` now serves `206 Partial Content` responses with `Content-Range` + `Accept-Ranges: bytes` headers. Caps range chunks at 4 MB. `<video controls preload="metadata" playsInline>` now scrubs forward/back on webcam + screen + 360° scan videos. Previously the endpoint returned the entire file as a 200 OK blob, so browsers couldn't random-access.
- ✅ **Editable AI score** (`AdminAttemptGrade.jsx` + backend `HumanGradeIn`): per-answer AI score is now a number Input (0 → max_score, step 0.5) + editable AI feedback textarea. Overridden answers carry `ai_score_overridden=true` + `ai_score_overridden_by` on the answer doc + an amber "OVERRIDDEN" badge in the UI. `POST /admin/attempts/{id}/grade` now optionally accepts `ai_scores` + `ai_feedback` dicts; `ai_total_score` is recomputed from persisted answers so `final_score = 0.4 × AI + 0.6 × Human` stays accurate. Unedited answers are NOT marked overridden (diff-based payload).
- 123/123 backend pytest pass.

## Recently resolved (Feb 2026 iteration 15 — global batch dropdown + test-aware sample CSV)
- ✅ **Batch dropdown now shows global batches** (`AdminDashboard.jsx` InvitesPanel + new backend `/admin/batches`): previously the dropdown only listed batches on the currently-selected test, forcing admins to retype labels they'd already used on other tests. Now it shows two groups — "Assigned to this test" + "Other batches (auto-attach)" — and picking an "other" batch auto-PATCHes it onto the current test's `batches` array in a single click.
- ✅ **Sample CSV uses real batches** (`/admin/invites/sample-csv?test_id=...`): the downloaded template now cycles 6 sample rows across the current test's actual configured batches (e.g. `GME30, NCV-A, NCV-B`). Previously the template was hardcoded with `DNS-2026-A/B` placeholders admins had to find-and-replace. Falls back to the generic template when the test has no batches assigned.
- 122/123 backend pytest pass (1 network-flake timeout on chunked finalize; retry passes cleanly — unrelated to this change).

## Recently resolved (Feb 2026 iteration 14 — macOS Chrome screen-share fix)
- ✅ **Root-cause fix**: `getScreenStream()` in `/app/frontend/src/lib/media.js` was sending 4 experimental Chromium-only constraints (`displaySurface: "monitor"`, `monitorTypeSurfaces`, `selfBrowserSurface`, `surfaceSwitching`, `systemAudio`) that caused macOS Chrome to keep the native picker's "Share" button permanently greyed-out on candidates with Sidecar iPad, AirPlay receivers, mirrored displays, or secondary monitors. Simplified to a minimal `{video: {frameRate: {ideal: 10}}, audio: false}` call; kept the "entire screen" enforcement via post-track-settings check. Reported by real candidate Kirtan S Vakil, resolved.
- ✅ **Pre-test screen-share capability probe** (`EnvironmentCheck.jsx` Step 03/04 "Test screen sharing"): candidate runs a one-click dry-run that calls `getDisplayMedia()` and stops the stream immediately. If it fails, a 25s hard-timeout surfaces a **macOS Help Modal** (`MacOsScreenHelp`) with illustrated System Settings → Privacy → Screen Recording instructions + Sidecar/AirPlay disclaimer. This catches the issue BEFORE the candidate commits to the exam.
- ✅ **macOS reminder banner** on LiveTest ready screen (only shown when `navigator.platform` matches Mac/iPhone/iPad + screen_recording enabled) telling candidates to verify Screen Recording permission and quit/reopen Chrome.
- 123/123 backend pytest still green.

## Recently resolved (Feb 2026 iteration 13 — ID capture-only + pre-test rename + seamless 360° upload)
- ✅ **ID verification removed** (OCR / name-match deleted). `/student/attempt/{id}/id-card` now just saves the captured photo and returns `{verified: true, captured_only: true}` instantly — no GPT-4o call, no 30–45s wait, no false-reject loop for candidates with slightly stylized IDs. Admin still sees the captured ID image in the grading view for manual cross-check; the OCR metadata panel was removed and replaced with a "Registered candidate" panel.
- ✅ **LiveTest enter-exam gate trimmed**: removed steps 5 ("webcam + mic already running") and 6 ("Web Speech API transcription"). Only the 4 essential screen-share steps remain. Renamed "pre-flight" → "pre-test" everywhere on the ready screen.
- ✅ **Seamless 360° scan upload**:
  - Phone-side capture reduced from 1280×720 @ 2–3 Mbps to 640×360 @ 600 kbps → 10s blob ~0.5–1 MB (was 8–15 MB).
  - `axios onUploadProgress` wired into MobileEnvScan with a live progress bar (0→100%).
  - Desktop polling interval tightened from 2500ms → 1200ms so the desktop flips to "received" within ~1s of the phone finishing.
- 123/123 pytest regression continues to pass.

## Recently resolved (Feb 2026 iteration 12 — browser gate + UX polish)
- ✅ **Browser lockdown at StudentGate** (`/app/frontend/src/lib/browser.js` + `StudentGate.jsx`): Safari / Firefox / mobile / any non-Chromium browser is blocked BEFORE the invalid-token check with a red "Unsupported browser" card + "Download Chrome" + "Download Edge" buttons + copy-link guidance. Eliminates macOS Safari getDisplayMedia failures forever (the root cause reported in the WhatsApp screenshot: `getDisplayMedia` is fundamentally unreliable on Safari). Industry-standard pattern (Proctorio, Examity, ProctorU all do this).
- ✅ **"Smartphone required" messaging on StudentGate**: new row in "Rules of examination" + prominent amber banner above the CTA. Candidates know before booking their slot.
- ✅ **Webcam (4-angle) 360° scan removed** (`EnvironmentCheck.jsx`): phone-QR handoff is now the only supported 360° path. Eliminates the unreliable "rotate your laptop" UX and simplifies the pre-flight. Amber "Smartphone required" banner inside Step 03 reinforces the requirement. The `captureEnv` function is stubbed out as a no-op (backend `/env-scan` endpoint still exists for backwards compat).
- ✅ **Active-step pill + "Next:" hint on EnvironmentCheck** (`Step` component): current step gets a pulsing blue "→ DO THIS NOW" ribbon + ring glow; completed steps get a dashed divider + "Done → Next: X" caption so candidates always know what's next.
- ✅ **LiveTest "About to enter the exam" rewrite**: numbered step-by-step cards explicitly spell out the Chrome Share-dialog flow (click Entire Screen tab → click the preview thumbnail → click blue Share). Addresses the Windows-Chrome confusion where candidates got stuck staring at a greyed-out Share button because they hadn't selected the preview.

## Recently resolved (Feb 2026 iteration 11 — connection quality + disqualify + exports)
- ✅ **Connection-quality meter (LiveTest HUD + Admin Live Monitor)**: new `/app/frontend/src/lib/netQuality.js` measures RTT via `/api/ping` + reads `navigator.connection` (downlink, effectiveType). Classifies into `good|fair|poor`. Pill in LiveTest header + pill on each Live Monitor card. Piggybacks on heartbeat so admins see shipboard Wi-Fi degradation in real time. Initial recording bitrate picked from the first measurement (safe — no mid-test MediaRecorder restarts). Sustained-poor warning toast after 30s.
- ✅ **Disqualify / Reinstate candidate**: new `POST /admin/attempts/{id}/disqualify {reason}` + `POST /admin/attempts/{id}/reinstate`. DQ rows forced to the bottom of the ranksheet with red DQ badge + reason displayed. Accessible from both AdminAttemptGrade (red header button + DQ banner) and RanksheetPanel (per-row Disqualify button). Scores preserved on DQ so reinstate is lossless.
- ✅ **Batch-wise Excel + PDF ranksheet export**: `/admin/tests/{id}/ranksheet/export.xlsx` (openpyxl — styled headers, DQ rows shaded) and `/admin/tests/{id}/ranksheet/export.pdf` (printable A3 landscape HTML with auto-print script — matches existing admin-manual pattern). Both accept optional `?batch=` filter. Wired into RanksheetPanel toolbar (batch dropdown + Excel/PDF buttons).
- ✅ **VAD.stop() idempotent** (`frontend/src/lib/media.js`): state-guarded `ctx.close()` + Promise rejection swallowed + refs nulled, silences `InvalidStateError` telemetry noise.
- 123/123 pytest regression GREEN (109 pre-existing + 14 new).

## Recently resolved (Feb 2026 iteration 10 — carryover fixes)
- ✅ **"Test not found" stale-id regression — fixed forever** (user screenshot: admin tried to add a batch → got red "Test not found" toast):
  - **Root cause**: `activeTestId` was set once to `tests[0].id` and never reconciled. If that test was later deleted (another session, bulk-delete, whatever), EVERY subsequent GET/PATCH on `/admin/tests/{stale-id}` 404'd — admin was stuck staring at red toasts.
  - **Fix in `loadTests`**: functional setState reconciles the current selection against the server's list and auto-falls back to `tests[0].id` when the prior selection is gone.
  - **Fix in the dashboard's dependent fetch useEffect**: 404 specifically → clear `activeTestId` + re-sync, instead of a generic "Failed to refresh".
  - **Fix in `InvitesPanel`**: catches 404 on GET /tests/{id} and on PATCH save-batches → sets `testMissing=true` and invokes `onTestMissing` callback.
  - **New amber banner**: tells the admin exactly what happened and points them at the Tests tab — no more dead-ends.
- ✅ **HIMT favicon / tab icon** — local `himt-favicon.png` + `favicon.ico` + `Primitives.Logo` now sources from `/himt-logo-256.png`.
- ✅ **Inline batch creation on the Invites tab** — `+ Add batches` toggle opens a mini-form that PATCHes merged batches into the test and re-populates the dropdown instantly.
- ✅ **Test edit PATCH not saving** — `TestPatchIn` flipped to `extra="ignore"`.
- ✅ **Tab title** — `<title>HIMT Oral Assessment</title>`.
- ✅ **StudentGate neatly formatted** — tighter rhythm, balanced cards, iconography.
- ✅ **Production `ReferenceError: makeChunkUploader`** — re-added missing imports.
- ✅ **Client-error telemetry** — `POST /client-error` + `window.onerror`/`unhandledrejection` hooks + red admin panel.
- ✅ **"Camera or screen permission denied" false-positive** — `displaySurface` check tightened.
- ✅ **Chunked incremental recording uploads** — 5-sec chunks + server-side concat.
- ✅ **LiveTest race conditions** — sync refs + idempotent `POST /submit`.

## Known External Issue
- Emergent LLM proxy's upstream OpenAI Whisper key returns `sk-proj-*** invalid`. Chat (GPT-4o, GPT-5.1) unaffected. Bypassed by browser Web Speech API as primary STT. Server-side Whisper behind `ENABLE_SERVER_WHISPER=1` env flag.

## Test Credentials
See `/app/memory/test_credentials.md`.

## Testing
- 96/96 pytest backend regression (backend_test.py 45 + test_iteration5_bugfixes.py 15 + test_question_banks.py 23 + test_refactor_regression.py 13). Run:
  ```
  REACT_APP_BACKEND_URL=<url> pytest /app/backend/tests/ -v -o asyncio_mode=auto
  ```
