"""HIMT Admin Manual — full evaluator & administrator reference, served as a
downloadable HTML/PDF-printable document from /api/admin/docs/admin-manual."""

ADMIN_MANUAL_HTML = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>HIMT Oral Assessment — Admin & Evaluator Manual</title>
<style>
  @page { size: A4; margin: 18mm; }
  * { box-sizing: border-box; }
  body { font-family: 'Inter', -apple-system, system-ui, sans-serif; color: #0A2540; line-height: 1.55; margin: 0; padding: 32px; background: #fff; }
  .wrap { max-width: 900px; margin: 0 auto; }
  .hdr { border-bottom: 3px solid #0A2540; padding-bottom: 16px; margin-bottom: 28px; display: flex; justify-content: space-between; align-items: flex-end; gap: 16px; }
  .hdr-left { display: flex; align-items: center; gap: 16px; }
  .hdr-logo { height: 56px; width: 56px; object-fit: contain; flex-shrink: 0; }
  .hdr h1 { font-family: 'Fraunces', Georgia, serif; font-size: 34px; margin: 0; letter-spacing: -0.02em; }
  .hdr .sub { font-family: 'IBM Plex Mono', ui-monospace, monospace; font-size: 11px; color: #64748b; letter-spacing: 0.1em; text-transform: uppercase; }
  h2 { font-family: 'Fraunces', Georgia, serif; font-size: 24px; margin: 36px 0 12px; letter-spacing: -0.01em; border-bottom: 1px solid #e2e8f0; padding-bottom: 8px; }
  h3 { font-size: 15px; margin: 18px 0 6px; color: #0A2540; letter-spacing: -0.01em; }
  p { margin: 8px 0; }
  ol, ul { padding-left: 22px; }
  ol li, ul li { margin: 6px 0; }
  .callout { background: #eff6ff; border-left: 4px solid #2563EB; padding: 14px 16px; margin: 18px 0; border-radius: 3px; }
  .warn { background: #fef2f2; border-left: 4px solid #dc2626; padding: 14px 16px; margin: 18px 0; border-radius: 3px; }
  .ok { background: #ecfdf5; border-left: 4px solid #10b981; padding: 14px 16px; margin: 18px 0; border-radius: 3px; }
  .tip { background: #fffbeb; border-left: 4px solid #f59e0b; padding: 14px 16px; margin: 18px 0; border-radius: 3px; }
  code, .mono { font-family: 'IBM Plex Mono', ui-monospace, monospace; font-size: 12.5px; background: #f1f5f9; padding: 2px 5px; border-radius: 3px; }
  table { width: 100%; border-collapse: collapse; margin: 16px 0; font-size: 13px; }
  th, td { padding: 9px 12px; text-align: left; border-bottom: 1px solid #e2e8f0; vertical-align: top; }
  th { background: #f8fafc; font-size: 11px; text-transform: uppercase; letter-spacing: 0.08em; color: #64748b; }
  .step-pill { display: inline-block; background: #0A2540; color: white; font-family: 'IBM Plex Mono', monospace; font-size: 10px; padding: 2px 8px; border-radius: 99px; letter-spacing: 0.1em; margin-right: 8px; }
  .kbd { display: inline-block; padding: 1px 6px; border: 1px solid #cbd5e1; border-bottom-width: 2px; border-radius: 3px; background: #f8fafc; font-family: 'IBM Plex Mono', monospace; font-size: 11px; }
  .ft { margin-top: 48px; padding-top: 16px; border-top: 1px solid #e2e8f0; font-size: 11px; color: #64748b; font-family: 'IBM Plex Mono', monospace; }
  .toc ol { counter-reset: item; padding-left: 0; list-style: none; }
  .toc ol li { counter-increment: item; margin: 4px 0; font-size: 13px; }
  .toc ol li:before { content: counter(item, decimal-leading-zero) " · "; font-family: 'IBM Plex Mono', monospace; font-size: 11px; color: #64748b; }
  @media print { .no-print { display: none; } body { padding: 0; } }
  .print-btn { position: fixed; right: 24px; top: 24px; background: #0A2540; color: white; border: 0; padding: 10px 16px; font-family: 'IBM Plex Mono', monospace; font-size: 11px; letter-spacing: 0.15em; text-transform: uppercase; cursor: pointer; border-radius: 3px; }
</style>
</head>
<body>
<button class="print-btn no-print" onclick="window.print()">Print / Save as PDF</button>
<div class="wrap">
  <div class="hdr">
    <div class="hdr-left">
      <img class="hdr-logo" src="https://customer-assets.emergentagent.com/job_speak-assess-hub/artifacts/de1nva03_HIMT%20LOGO-PNG.png" alt="HIMT Logo" />
      <div>
        <h1>HIMT Oral Assessment</h1>
        <div class="sub">Administrator &amp; Evaluator Manual · Real-time Voice Response (RVR)</div>
      </div>
    </div>
    <div class="sub">v1.0 · 2026</div>
  </div>

  <p>This manual walks you — the administrator or evaluator — through every screen of the HIMT platform, from creating a test and inviting candidates to final rank-sheet export and proctoring review. Keep it bookmarked; it is also downloadable as PDF from the admin console header.</p>

  <div class="toc callout">
    <strong>Contents</strong>
    <ol>
      <li>Platform overview &amp; roles</li>
      <li>Logging in &amp; admin console layout</li>
      <li>Tests — create, edit, schedule, delete</li>
      <li>Question Banks — CRUD and CSV bulk import</li>
      <li>Invites — single, bulk CSV, delete</li>
      <li>Attempts — monitor, bulk-delete, open for grading</li>
      <li>Live Monitor — real-time WebSocket tracking</li>
      <li>Grading Workspace — AI evaluation + human override</li>
      <li>Rank Sheet — integrity-adjusted ranking</li>
      <li>Proctoring toggles &amp; severity scoring</li>
      <li>Student flow (what the candidate sees)</li>
      <li>360° room scan — mobile QR handoff</li>
      <li>Downloadable docs &amp; system endpoints</li>
      <li>Capacity, scaling &amp; operational limits</li>
      <li>Troubleshooting playbook</li>
    </ol>
  </div>

  <h2>1 · Platform Overview &amp; Roles</h2>
  <p>HIMT replaces MCQs with a <strong>Real-time Voice-Response (RVR)</strong> model: candidates see a question, speak their answer, and the system transcribes + grades in real time. Three roles interact with the system:</p>
  <table>
    <tr><th>Role</th><th>Access</th><th>Typical actions</th></tr>
    <tr><td><strong>Admin</strong></td><td>JWT login at <code>/admin/login</code></td><td>Create tests, invite candidates, configure proctoring, run grading, export rank sheets, delete attempts.</td></tr>
    <tr><td><strong>Evaluator</strong></td><td>Same admin JWT</td><td>Open an attempt, listen to audio / watch video, override AI scores, add notes, finalise Human Grade.</td></tr>
    <tr><td><strong>Candidate</strong></td><td>One-time JWT invite link (72-hour expiry)</td><td>Pre-flight (cam + mic + ID OCR + 360° scan), live test, submit.</td></tr>
  </table>
  <p>Everything is one browser tab. No downloads, no desktop client, no Electron wrapper.</p>

  <h2>2 · Logging In &amp; Admin Console Layout</h2>
  <ol>
    <li>Navigate to <code>/admin/login</code>. Default seed credentials are: <code>admin@himt.edu</code> / <code>himt12345</code>. <strong>Change the password by rotating the seed in the backend before go-live.</strong></li>
    <li>On successful login you land on the <strong>Control Room</strong> dashboard — your single source of truth.</li>
  </ol>
  <p>The top bar always shows:</p>
  <ul>
    <li><strong>HIMT logo</strong> → home</li>
    <li><strong>Evaluator Console</strong> overline</li>
    <li>Your email (logged-in admin)</li>
    <li><strong>Student Guide</strong> download (HTML, print-to-PDF)</li>
    <li><strong>Admin Manual</strong> download (this document, HTML → Print → PDF)</li>
    <li><strong>Logout</strong></li>
  </ul>
  <p>The main workspace is a vertical stack of <strong>Stat Cards</strong> (test count, active batches, attempts, graded) and a tabbed control: <em>Tests · Question Banks · Invites · Attempts · Live Monitor · Rank Sheet</em>. Click any test row to make it "active" — the remaining tabs scope themselves to that test.</p>

  <h2>3 · Tests — Create, Edit, Schedule, Delete</h2>
  <h3>3.1 Create a new test</h3>
  <ol>
    <li><span class="step-pill">01</span> Click <strong>+ New Test</strong>.</li>
    <li><span class="step-pill">02</span> Fill the form:
      <ul>
        <li><strong>Title</strong> — required; shown to candidates on the invite page.</li>
        <li><strong>Description</strong> — internal admin note; not shown to candidates.</li>
        <li><strong>Question count</strong> — how many questions each candidate sees.</li>
        <li><strong>TTR seconds</strong> — max seconds a candidate gets before they must start speaking. Typical: 5-10s.</li>
        <li><strong>Answer duration</strong> — hard time cap for each answer (in seconds).</li>
        <li><strong>Total duration (minutes)</strong> — displayed to candidates; used for scheduling windows.</li>
        <li><strong>Batches</strong> — free-text tags (e.g. <code>Batch-A-2026</code>). Only candidates invited under a matching batch can start this test.</li>
        <li><strong>Scheduled start / end</strong> — IST timestamps. Outside this window, invites fail with "Test not open yet" / "Test closed".</li>
      </ul>
    </li>
    <li><span class="step-pill">03</span> <strong>Question selection</strong> — pick one of:
      <ul>
        <li>Pull N questions from a Question Bank (recommended — every candidate gets a different random sample).</li>
        <li>Specify exact question IDs (every candidate gets the same set).</li>
        <li>Mix both.</li>
      </ul>
    </li>
    <li><span class="step-pill">04</span> <strong>Proctoring toggles</strong> (9 checkboxes — see §10 for what each one does).</li>
    <li><span class="step-pill">05</span> Save. The test appears in the Tests tab with a live <em>Attempts</em> counter.</li>
  </ol>

  <h3>3.2 Edit</h3>
  <p>Click the pencil icon. All fields are editable <strong>before</strong> the test opens. After the test opens, only metadata changes (title, description, batches) take effect for future attempts — already-started attempts keep the question set they were served.</p>

  <h3>3.3 Delete</h3>
  <p>Trash icon → confirmation modal. Cascades invites &amp; attempts for that test.</p>

  <h2>4 · Question Banks</h2>
  <p>Question Banks are collections of questions reusable across tests. Every bank is independent — creating, editing, or deleting a bank never breaks an in-progress test.</p>
  <h3>4.1 Create / edit a bank</h3>
  <ol>
    <li>Open the <strong>Question Banks</strong> tab.</li>
    <li>Click <strong>+ New Bank</strong>, give it a name (e.g. "BSM Ship Operations — 2026").</li>
    <li>Add questions one at a time, or click <strong>Bulk Import CSV</strong>.</li>
  </ol>
  <h3>4.2 CSV format for bulk import</h3>
  <p>UTF-8 CSV with these columns (header row required):</p>
  <table>
    <tr><th>Column</th><th>Example</th><th>Notes</th></tr>
    <tr><td><code>text</code></td><td>"Explain the function of ballast tanks."</td><td>Required. The question read out to the candidate.</td></tr>
    <tr><td><code>key_concepts</code></td><td>"stability|trim|draft"</td><td>Pipe-separated keywords the AI uses as grading anchors.</td></tr>
    <tr><td><code>max_score</code></td><td>10</td><td>Integer. Default 10.</td></tr>
  </table>
  <h3>4.3 Auto-migrated banks</h3>
  <p>Tests created in earlier versions had questions stored <em>per-test</em>. On first admin load after upgrade, those questions are moved into new banks named <em>"Migrated · &lt;test title&gt;"</em> so nothing is lost. These banks have a small "migrated" badge and are safe to rename or merge.</p>

  <h2>5 · Invites</h2>
  <h3>5.1 Single invite</h3>
  <p>Tests tab → pick a test → Invites tab → <strong>+ Invite Student</strong>. Fill name, email, and batch. A one-time JWT link is generated (valid 72 hours) — copy the link or use the envelope icon to open your mail client.</p>
  <h3>5.2 Bulk CSV invite</h3>
  <p>Use the <strong>Upload CSV</strong> button. Required columns: <code>student_name, email, batch</code>. Duplicates (same email + test) are skipped silently.</p>
  <h3>5.3 Export &amp; delete</h3>
  <p><strong>Export CSV</strong> gives you a spreadsheet of every invite (name, email, batch, link, used flag). <strong>Bulk delete</strong> lets you multi-select invites; any in-progress attempts tied to deleted invites are also removed.</p>
  <div class="warn">
    Once a candidate has submitted an attempt, deleting the invite does <em>not</em> delete the attempt record. To clear the attempt too, use the Attempts tab's Bulk Delete.
  </div>

  <h2>6 · Attempts</h2>
  <p>Every time a candidate begins a test, an <strong>attempt</strong> is created. The Attempts tab shows one row per attempt with:</p>
  <ul>
    <li><strong>Candidate name + email</strong></li>
    <li><strong>Status</strong> — <code>in_progress</code> · <code>grading</code> · <code>submitted</code> · <code>graded</code></li>
    <li><strong>AI score</strong> — auto-filled after submission</li>
    <li><strong>Human score</strong> — filled by you in the grading workspace</li>
    <li><strong>Final score</strong> — computed as <code>AI × 0.4 + Human × 0.6</code></li>
    <li><strong>Flags</strong> — proctoring events count (red if &gt; 3)</li>
    <li><strong>Submitted time</strong> (IST)</li>
    <li><strong>Grade</strong> button → opens the full grading workspace (§8)</li>
  </ul>
  <h3>6.1 Bulk-delete attempts</h3>
  <p>Tick one or more rows → a red banner appears → click <strong>Delete X attempt(s)</strong>. This:</p>
  <ol>
    <li>Removes each attempt record.</li>
    <li>Removes all associated answers, audio, webcam, screen, and 360° scan videos.</li>
    <li>Resets the invite <code>is_used</code> flag so the candidate can re-attempt when re-invited.</li>
    <li>Updates the Rank Sheet automatically.</li>
  </ol>
  <p>Deletion is irreversible — confirmation modal asks you to review before committing.</p>

  <h2>7 · Live Monitor</h2>
  <p>Real-time dashboard showing every <em>in-progress</em> attempt for the active test. Each candidate card displays:</p>
  <ul>
    <li>Name &amp; current question index (Q 3 / 5)</li>
    <li>Last heartbeat timestamp</li>
    <li>Live proctoring flag count (colour-coded severity)</li>
    <li>Connection state — <span class="mono">WS · Real-time</span> (WebSocket push every 2.5s) or <span class="mono">Polling · 4s</span> (REST fallback if WS fails).</li>
  </ul>
  <p>Click a candidate card to open their grading workspace in read-only mode — useful to intervene mid-test if a high-severity flag triggers.</p>

  <h2>8 · Grading Workspace</h2>
  <p>Split-screen layout: <strong>AI evaluation on the left</strong>, <strong>Human review on the right</strong>, per question.</p>
  <h3>8.1 Header</h3>
  <p>Candidate name, status, AI/Human/Final scores, proctoring flag count, and an <em>ID Verified</em> badge indicating whether the OCR step passed.</p>
  <h3>8.2 Recordings row</h3>
  <ul>
    <li><strong>Webcam Recording</strong> — continuous from first question to submit.</li>
    <li><strong>Screen Recording</strong> — watermarked with candidate name, attempt ID, IP and timestamp (diagonal tiled overlay). Proves authenticity and deters tampering.</li>
    <li><strong>360° Environment Scan</strong> — if the candidate used the mobile QR handoff, this is a 10-second panoramic video of their room. Otherwise, 4 still captures (front/left/right/behind) from the laptop webcam.</li>
  </ul>
  <h3>8.3 Per-question blocks</h3>
  <p>Each question shows:</p>
  <ul>
    <li><strong>Transcription</strong> — tagged as <em>Browser STT · real-time</em> (free, captured by Web Speech API in the candidate's Chrome), <em>Audio only · listen &amp; grade</em> (no live transcript captured, you must listen and score manually), or <em>Whisper</em> (server-side fallback, disabled by default).</li>
    <li><strong>Audio player</strong> — the raw candidate answer.</li>
    <li><strong>AI Score</strong> — GPT-5.1 scores out of 10 with short feedback.</li>
    <li><strong>Human Score input</strong> — you can accept, override, or zero out. Step is 0.5.</li>
    <li><strong>Evaluator notes</strong> — free-text justification.</li>
  </ul>
  <h3>8.4 Saving a grade</h3>
  <ol>
    <li>Fill every human score and notes field.</li>
    <li>Click <strong>Save Human Grade</strong> — the attempt status flips to <code>graded</code>, final score is computed, and the candidate moves up/down on the Rank Sheet.</li>
    <li>If AI scores need to be re-run (e.g., you updated key concepts), click <strong>Re-run AI Grading</strong>.</li>
  </ol>

  <h2>9 · Rank Sheet</h2>
  <p>Per-test sortable list of every <em>submitted</em> or <em>graded</em> attempt. Formula printed at the top:</p>
  <div class="callout">
    <strong>Final = AI × 0.4 + Human × 0.6</strong><br />
    <strong>Integrity penalty = min(20%, severity × 1.5)</strong><br />
    <strong>Integrity-adjusted = Final × (1 − penalty / 100)</strong>
  </div>
  <p>Severity is calculated per attempt: <code>low = 1 · medium = 2 · high = 3</code>, summed across all proctoring flags.</p>
  <p>Rows are sorted by <strong>Integrity-adjusted score</strong> (descending). A candidate with a high AI+Human score but many flags will drop below a cleaner candidate with slightly lower raw scores — that is intentional, mirroring DNS eligibility conventions.</p>
  <p>Use the browser's print preview (or export CSV button — coming in P1) to share the rank sheet with sponsorship committees.</p>

  <h2>10 · Proctoring Toggles &amp; Severity Scoring</h2>
  <p>Each test has 9 independently-toggleable proctors. All nine default to <strong>ON</strong>.</p>
  <table>
    <tr><th>Toggle</th><th>What it does</th><th>Typical severity</th></tr>
    <tr><td><code>id_ocr</code></td><td>Captures ID via webcam or upload, OCR's the name via GPT-4o Vision, requires ≥ 75% fuzzy match to candidate's registered name before allowing test to start.</td><td>Blocker, not flagged</td></tr>
    <tr><td><code>env_scan_360</code></td><td>Enforces either mobile-QR panoramic video OR 4-direction webcam stills before test start.</td><td>Blocker, not flagged</td></tr>
    <tr><td><code>webcam_recording</code></td><td>Continuous webcam capture from Q1 to submit.</td><td>—</td></tr>
    <tr><td><code>screen_recording</code></td><td>Continuous screen capture (Entire Screen only) with watermark.</td><td>—</td></tr>
    <tr><td><code>tab_switch_detection</code></td><td>Logs every visibility change or window blur.</td><td>medium</td></tr>
    <tr><td><code>fullscreen_lockdown</code></td><td>Forces browser fullscreen at test start. Exiting is logged.</td><td>high</td></tr>
    <tr><td><code>gaze_detection</code></td><td>Uses Chromium FaceDetector API to flag gaze-off and multiple-face events.</td><td>medium / high</td></tr>
    <tr><td><code>virtual_camera_detection</code></td><td>Heuristic that flags OBS / ManyCam / XSplit / Snap devices by device label.</td><td>high</td></tr>
    <tr><td><code>audio_fingerprinting</code></td><td>Flags a faint, sustained audio level during TTR — typical of someone else softly whispering the answer.</td><td>medium</td></tr>
  </table>
  <div class="tip">
    Severity scoring is cumulative: every flag contributes. A 3-flag attempt with one <em>high</em> and two <em>medium</em> scores sums to <code>3 + 2 + 2 = 7</code> severity, triggering a <code>min(20, 7 × 1.5) = 10.5%</code> integrity penalty.
  </div>

  <h2>11 · Student Flow (What the Candidate Sees)</h2>
  <p>End-to-end flow. Useful to reference when a candidate calls support.</p>
  <ol>
    <li><strong>Invite email</strong> — one-time link (72-hour expiry).</li>
    <li><strong>Student Gate</strong> — confirms name, shows rules, "Begin Environment Check".</li>
    <li><strong>Environment Check</strong> — 3 gated steps:
      <ul>
        <li>Enable camera &amp; microphone.</li>
        <li>ID verification — 75% fuzzy name match on OCR.</li>
        <li>360° scan (mobile QR or webcam stills).</li>
      </ul>
    </li>
    <li><strong>Live Test</strong> — click Start → browser prompts for screen share (must be <em>Entire Screen</em> — tab/window pick is auto-rejected) → fullscreen lockdown → question-by-question voice response.</li>
    <li><strong>Test Complete</strong> — automatic submit, recordings uploaded, AI grading runs in the background.</li>
  </ol>

  <h2>12 · 360° Room Scan — Mobile QR Handoff</h2>
  <p>Preferred path for the environment scan:</p>
  <ol>
    <li>Candidate clicks <strong>Scan with Phone (QR)</strong>.</li>
    <li>Laptop shows a QR code. Candidate opens phone camera, scans, opens link.</li>
    <li>Mobile page: allow camera → <strong>Start 360° Scan</strong> → 10-second panoramic sweep.</li>
    <li>Video auto-uploads; laptop UI flips to "Room scan received ✓" via polling.</li>
  </ol>
  <p>Admin sees the full video embedded in the grading workspace.</p>

  <h2>13 · Downloadable Docs &amp; Key Endpoints</h2>
  <table>
    <tr><th>Resource</th><th>Path</th><th>Access</th></tr>
    <tr><td>Student Instructions (HTML→PDF)</td><td><code>GET /api/admin/docs/student-instructions</code></td><td>Admin JWT</td></tr>
    <tr><td>Admin Manual (this doc)</td><td><code>GET /api/admin/docs/admin-manual</code></td><td>Admin JWT</td></tr>
    <tr><td>Invite list CSV export</td><td><code>GET /api/admin/tests/{id}/invites/export-csv</code></td><td>Admin JWT</td></tr>
    <tr><td>Live Monitor WebSocket</td><td><code>WS /api/ws/admin/live-progress/{test_id}?token=&lt;jwt&gt;</code></td><td>Admin JWT via query string</td></tr>
    <tr><td>Rank sheet JSON</td><td><code>GET /api/admin/tests/{id}/ranksheet</code></td><td>Admin JWT</td></tr>
    <tr><td>Bulk-delete attempts</td><td><code>POST /api/admin/attempts/bulk-delete</code></td><td>Admin JWT, body <code>{ids: [...]}</code></td></tr>
  </table>

  <h2>14 · Capacity, Scaling &amp; Operational Limits</h2>
  <p>The HIMT stack is FastAPI (single Uvicorn worker by default) + async MongoDB (Motor) + object storage + GPT-5.1 via Emergent LLM key. Empirical guidance:</p>
  <table>
    <tr><th>Deployment mode</th><th>Safe concurrent test-takers</th><th>Bottleneck above that</th></tr>
    <tr><td>Single container, 1 worker (current default)</td><td><strong>25 – 40</strong></td><td>Upload throughput (screen + webcam at ~10fps) saturates the event loop.</td></tr>
    <tr><td>Single container, 2 workers (<code>--workers 2</code>)</td><td><strong>50 – 80</strong></td><td>MongoDB write contention on the <code>answers</code> collection during submit spikes.</td></tr>
    <tr><td>Single container, 4 workers + 8 vCPU</td><td><strong>100 – 150</strong></td><td>Object storage bandwidth; grading queue length.</td></tr>
    <tr><td>Horizontally scaled (N pods behind a load balancer + shared Mongo + shared object store)</td><td><strong>500+</strong></td><td>MongoDB cluster size; OpenAI rate limits on the grading path.</td></tr>
  </table>
  <p>Key factors that affect capacity:</p>
  <ul>
    <li><strong>Webcam + screen recording</strong> — every candidate uploads ~100–300 MB of video over the test duration.</li>
    <li><strong>Web Speech API transcription is free and runs in the candidate's browser</strong> — zero server cost.</li>
    <li><strong>GPT grading runs as a background task</strong> — submit returns immediately; grading completes asynchronously. You can ride through a burst of 100 submissions with only a few seconds of grading queue.</li>
    <li><strong>WebSocket live monitor</strong> broadcasts every 2.5s — scales with admins × active candidates. Practical ceiling: 5 admins × 200 candidates = 1,000 msgs/5s, well within a single worker's reach.</li>
  </ul>
  <div class="tip">
    <strong>Rule of thumb for sizing:</strong> plan for ~40 concurrent candidates per container worker. For batches of 100+, scale horizontally — 2–3 backend pods with MongoDB in replica set is the sweet spot.
  </div>

  <h2>15 · Troubleshooting Playbook</h2>
  <table>
    <tr><th>Symptom</th><th>Likely cause</th><th>Fix</th></tr>
    <tr><td>Candidate sees "Test not open yet"</td><td><code>scheduled_start</code> is in the future.</td><td>Edit the test and back-date the start, or wait.</td></tr>
    <tr><td>ID OCR rejects a legitimate candidate</td><td>Poor photo or registered name differs from ID.</td><td>Ask candidate to re-capture in better light. If still &lt; 75% match, disable <code>id_ocr</code> for a specific re-attempt and re-invite.</td></tr>
    <tr><td>Transcription shows "Audio only — listen &amp; grade"</td><td>Browser Web Speech API couldn't capture (rare — no-internet window, mic busy, non-Chromium browser).</td><td>Evaluator plays audio and scores manually. Backend never falls back to broken Whisper.</td></tr>
    <tr><td>Screen share prompt picks a tab — test blocks</td><td>Candidate chose "Chrome Tab" instead of "Entire Screen".</td><td>Click <em>Start Examination</em> again; the chooser appears — pick the full monitor tile.</td></tr>
    <tr><td>WebSocket monitor shows "Polling · 4s"</td><td>Corporate proxy strips WS upgrades.</td><td>REST fallback runs automatically at 4s interval. Safe to continue.</td></tr>
    <tr><td>Deleted attempt still on Rank Sheet</td><td>Browser cached the old ranksheet.</td><td>The Attempts → Rank Sheet auto-refresh triggers on bulk delete; if not, switch tabs once or hard-reload.</td></tr>
    <tr><td>Candidate gets a blank webcam preview</td><td>Another app has the camera (Zoom / Teams / Meet).</td><td>Close the other app, click <em>Enable Camera</em> again.</td></tr>
    <tr><td>AI grade is 0 despite audio present</td><td>No live transcript captured — grader skips AI scoring rather than hallucinate.</td><td>Evaluator listens and enters Human Score directly.</td></tr>
  </table>

  <div class="ft">
    HIMT — Hindustan Institute of Maritime Training · Admin Manual · Confidential · Issued to platform administrators only · Reproduction prohibited.
  </div>
</div>
</body>
</html>
"""
