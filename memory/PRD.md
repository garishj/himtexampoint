# HIMT — Secure Oral Assessment Platform

## Problem Statement
Secure, web-based oral assessment portal for BSM DNS Sponsorship screening. Replaces MCQs with Real-time Voice-Response (RVR): questions displayed, students speak answers on webcam, AI (STT+GPT) grades transcripts, human evaluator finalizes.

## Architecture
- Frontend: React 19 + Tailwind + Shadcn UI + Fraunces/Inter/IBM Plex Mono
- Backend: FastAPI + Motor (MongoDB) + emergentintegrations
- STT: **Browser Web Speech API** (free, real-time, zero server cost, en-IN locale). Server-side Whisper used only as fallback.
- Grading LLM: GPT-5.1 via Emergent LLM key; GPT-4o Vision for ID OCR
- Storage: Emergent Object Storage (videos, audio, ID cards)
- Auth: JWT admin login + one-time JWT student invite links

## Implemented (through iteration 8 — Feb 2026)
- Admin login (admin@himt.edu / himt12345), Evaluator Console dashboard
- Tests CRUD with batch assignment, IST-scheduled windows, proctoring toggles (9)
- **Question Banks**: separate collection. Create/list/update/delete banks + per-bank questions + CSV bulk import. One-shot auto-migration of legacy per-test questions into "Migrated · {title}" banks.
- **Test-time question selection**: `question_selections: [{bank_id, count}]` + optional `specific_question_ids`. Random sample per attempt — each student gets a different pick.
- Student invites with batch field, one-time JWT; bulk CSV upload/export
- Student flow: StudentGate → EnvironmentCheck (camera + ID OCR + 4-dir env scan) → LiveTest (5-sec VAD, webcam + **watermarked** screen + mic recording, proctoring events, heartbeats) → TestComplete
- **Watermarked screen recording**: canvas compositing with student Name + Attempt ID + IP diagonal tiling + timestamp badge
- **Proctoring**: 9 toggles wired end-to-end (ID OCR, env scan, webcam, screen, tab-switch, fullscreen lockdown, gaze via FaceDetector, virtual camera, audio fingerprinting)
- **Live Monitor**: WebSocket `/api/ws/admin/live-progress/{test_id}?token=<jwt>` streams every 2.5s with automatic 4-second fallback to REST polling. UI badge shows "WS · Real-time" or "Polling · 4s".
- **Rank sheet with integrity scoring**: Final = AI×0.4 + Human×0.6; Severity = Σ(low=1, medium=2, high=3); Penalty = min(20%, severity×1.5); Integrity-adjusted = final × (1 − penalty/100). Rows sorted by adjusted score.
- **Fast transcription pipeline**: `POST /api/student/attempt/{id}/answer` accepts `client_transcription` form field (from browser Web Speech API) — returns immediately. Only falls back to server Whisper via FastAPI BackgroundTasks if the client didn't supply one. Grading waits up to 60s for pending transcriptions before finalizing.
- Background AI grading via asyncio.to_thread (event loop stays responsive)
- try/finally ensures attempt.status always flips to submitted
- **UI polish (Feb 2026)**: StudentGate name heading switched from heavy display serif (Fraunces) to clean sans-serif semibold.
- **Camera feed fix (Feb 2026)**: Fixed black-screen bug on MobileEnvScan and LiveTest webcam preview — `srcObject` was being assigned to a still-unmounted `<video>` ref. Moved assignment into a `useEffect` gated on `phase`. Mobile armed-state now shows a yellow "CAMERA READY" banner; recording REC badge moved to top-center for visibility.

## Key API
- `/api/admin/question-banks` (CRUD + per-bank /questions + /questions/bulk)
- `/api/admin/tests/{id}` with `question_selections` + `specific_question_ids`
- `/api/student/attempt/{id}/answer` — now accepts `client_transcription` (free browser STT)
- `/api/student/client-info` — returns {ip, student_id, name} for watermark
- `/api/ws/admin/live-progress/{test_id}?token=` — admin WebSocket live monitor
- `/api/admin/tests/{id}/ranksheet` — integrity_adjusted_score, severity, penalty fields

## Files
- backend/server.py (1400+ lines; migration block on startup)
- frontend/src/pages/AdminDashboard.jsx (QuestionBanksPanel, BankSelectionEditor, LiveMonitorPanel with WS)
- frontend/src/pages/LiveTest.jsx (watermarked screen stream, browser STT, non-blocking submit)
- frontend/src/lib/media.js (createWatermarkedScreenStream helper)
- frontend/src/pages/AdminAttemptGrade.jsx (transcription source badge)

## Known External Issue
- Emergent LLM proxy's upstream OpenAI Whisper key returns `sk-proj-*** invalid`. Chat (GPT-4o, GPT-5.1) unaffected. Bypassed by using browser Web Speech API as primary STT. Backend accepts `OPENAI_API_KEY` env override for optional direct OpenAI use.

## Remaining / Backlog
- P1: Email dispatcher (Resend/SendGrid) for invite links
- P2: MediaPipe FaceMesh refinement for gaze (vs. FaceDetector)
- P2: Mobile QR handoff for remote 360° scan
- P2: Schedule reminder email trigger (24h and 1h prior to test)
- Refactor: split server.py into /routers/ (admin, student, grading, ws)

## Test Credentials
See /app/memory/test_credentials.md
