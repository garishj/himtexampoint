# HIMT — Secure Oral Assessment Platform

## Problem Statement
Secure, web-based oral assessment portal for BSM DNS Sponsorship screening. Replaces MCQs with Real-time Voice-Response (RVR): questions displayed, students speak answers on webcam, AI (Whisper+GPT) grades transcripts, human evaluator finalizes.

## Architecture
- Frontend: React 19 + Tailwind + Shadcn UI + Fraunces/Inter/IBM Plex Mono
- Backend: FastAPI + Motor (MongoDB) + emergentintegrations
- LLMs: Whisper (STT), GPT-5.1 (grading), GPT-4o Vision (ID OCR)
- Storage: Emergent Object Storage (videos, audio, ID cards)
- Auth: JWT admin login + one-time JWT student invite links

## Implemented (through iteration 5)
- Admin login (admin@himt.edu / himt12345)
- Tests CRUD with batch assignment (`batches: [DNS-2026-A,...]`)
- Questions CRUD + bulk CSV upload + sample CSV download
- Student invites with batch field, one-time JWT
- Bulk invite CSV upload + sample CSV + export CSV (name, email, batch, link, token)
- Student flow: StudentGate → EnvironmentCheck (camera + ID OCR + 4-dir env scan) → LiveTest (5-sec VAD, webcam + screen + mic recording, proctoring events, heartbeats) → TestComplete (polls status)
- Admin grading split-screen (AI transcription + human score)
- Rank sheet: Final = AI×0.4 + Human×0.6
- Live Monitor tab (auto-refresh every 4s): active/grading/submitted with progress bars, elapsed/idle, flags
- Background AI grading via asyncio.to_thread (event loop stays responsive for N users)
- try/finally ensures attempt.status always flips to submitted
- Logo: real HIMT PNG across the product

## Files
- backend/server.py, storage.py
- frontend/src/App.js, pages/*.jsx, components/himt/Primitives.jsx, lib/{api,media}.js

## Remaining / Backlog
- P1: Email dispatcher (Resend/SendGrid) for invite links
- P1: Virtual camera & audio-fingerprinting detection refinement
- P2: Gaze tracking via MediaPipe FaceMesh
- P2: Watermark overlay with student ID/IP on recordings
- P2: Mobile QR handoff for truly remote 360° scan
- P2: Real WebSocket for live monitor instead of polling
- P2: Test schedule windows (open/close times)

## Test Credentials
See /app/memory/test_credentials.md
