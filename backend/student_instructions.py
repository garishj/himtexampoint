"""HIMT Student Instructions — served as a downloadable HTML/PDF-printable document."""

STUDENT_INSTRUCTIONS_HTML = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>HIMT Oral Assessment — Student Instructions</title>
<style>
  @page { size: A4; margin: 18mm; }
  * { box-sizing: border-box; }
  body { font-family: 'Inter', -apple-system, system-ui, sans-serif; color: #0A2540; line-height: 1.55; margin: 0; padding: 32px; background: #fff; }
  .wrap { max-width: 820px; margin: 0 auto; }
  .hdr { border-bottom: 3px solid #0A2540; padding-bottom: 16px; margin-bottom: 28px; display: flex; justify-content: space-between; align-items: flex-end; gap: 16px; }
  .hdr-left { display: flex; align-items: center; gap: 16px; }
  .hdr-logo { height: 56px; width: 56px; object-fit: contain; flex-shrink: 0; }
  .hdr h1 { font-family: 'Fraunces', Georgia, serif; font-size: 36px; margin: 0; letter-spacing: -0.02em; }
  .hdr .sub { font-family: 'IBM Plex Mono', ui-monospace, monospace; font-size: 11px; color: #64748b; letter-spacing: 0.1em; text-transform: uppercase; }
  h2 { font-family: 'Fraunces', Georgia, serif; font-size: 24px; margin: 36px 0 12px; letter-spacing: -0.01em; border-bottom: 1px solid #e2e8f0; padding-bottom: 8px; }
  h3 { font-size: 16px; margin: 20px 0 8px; color: #0A2540; }
  p { margin: 8px 0; }
  ol, ul { padding-left: 22px; }
  ol li, ul li { margin: 6px 0; }
  .callout { background: #eff6ff; border-left: 4px solid #2563EB; padding: 14px 16px; margin: 18px 0; border-radius: 3px; }
  .warn { background: #fef2f2; border-left: 4px solid #dc2626; padding: 14px 16px; margin: 18px 0; border-radius: 3px; }
  .ok { background: #ecfdf5; border-left: 4px solid #10b981; padding: 14px 16px; margin: 18px 0; border-radius: 3px; }
  code, .mono { font-family: 'IBM Plex Mono', ui-monospace, monospace; font-size: 12.5px; background: #f1f5f9; padding: 2px 5px; border-radius: 3px; }
  table { width: 100%; border-collapse: collapse; margin: 16px 0; font-size: 13px; }
  th, td { padding: 10px 12px; text-align: left; border-bottom: 1px solid #e2e8f0; }
  th { background: #f8fafc; font-size: 11px; text-transform: uppercase; letter-spacing: 0.08em; color: #64748b; }
  .step-pill { display: inline-block; background: #0A2540; color: white; font-family: 'IBM Plex Mono', monospace; font-size: 10px; padding: 2px 8px; border-radius: 99px; letter-spacing: 0.1em; margin-right: 8px; }
  .ft { margin-top: 48px; padding-top: 16px; border-top: 1px solid #e2e8f0; font-size: 11px; color: #64748b; font-family: 'IBM Plex Mono', monospace; }
  .no-print { }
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
        <div class="sub">Student Instructions · Real-time Voice Response (RVR)</div>
      </div>
    </div>
    <div class="sub">v1.0 · 2026</div>
  </div>

  <p>Welcome to the BSM DNS Sponsorship oral assessment. This document walks you through every step — from device setup to final submission. Please read it once fully before your scheduled slot.</p>

  <div class="callout">
    <strong>Quick checklist — have these ready:</strong>
    <ul>
      <li>A desktop or laptop with <strong>Chrome or Edge</strong> (Chromium 110+). Firefox/Safari are not supported.</li>
      <li>A working <strong>webcam and microphone</strong>.</li>
      <li>Your <strong>original photo ID proof</strong> (any valid government-issued or institutional ID — e.g., HIMT / College ID, Aadhaar, Passport, Driving Licence, Voter ID).</li>
      <li>A <strong>smartphone</strong> (optional but recommended for the 360° room scan).</li>
      <li>A quiet, well-lit room with no other people.</li>
      <li>A stable internet connection (minimum 2 Mbps upload).</li>
      <li>Your invite link from HIMT Admin (emailed to you).</li>
    </ul>
  </div>

  <h2>1 · System Requirements</h2>
  <table>
    <tr><th>Item</th><th>Requirement</th></tr>
    <tr><td>Browser</td><td>Google Chrome 110+ or Microsoft Edge 110+ (Chromium)</td></tr>
    <tr><td>Operating System</td><td>Windows 10+, macOS 11+, or ChromeOS</td></tr>
    <tr><td>Camera</td><td>Built-in or USB webcam (720p recommended)</td></tr>
    <tr><td>Microphone</td><td>Built-in or headset microphone (headphones recommended for clarity)</td></tr>
    <tr><td>Internet</td><td>2 Mbps upload, 5 Mbps download, stable (wired preferred)</td></tr>
    <tr><td>Screen</td><td>13" or larger; resolution 1366×768 minimum</td></tr>
  </table>

  <div class="warn">
    <strong>Do NOT use:</strong> a tablet, a phone, a Mac with Safari, Firefox, or any locked-down school device. The test uses browser APIs (getDisplayMedia, Web Speech, fullscreen) that only work on Chromium browsers with webcam permissions.
  </div>

  <h2>2 · Before the Test</h2>
  <ol>
    <li>Close all other applications, browser tabs, Zoom/Teams/Meet, email, and chat apps.</li>
    <li>Disable browser extensions (especially ad-blockers, password managers, and screen-share extensions).</li>
    <li>Plug in your laptop to a power source (test runs 30–60 minutes).</li>
    <li>Sit with good lighting on your face. Face a plain wall if possible.</li>
    <li>Keep your photo ID, a glass of water, and a handkerchief within reach — nothing else on the desk.</li>
    <li>Inform people at home that you should not be disturbed.</li>
  </ol>

  <h2>3 · Starting the Test</h2>
  <ol>
    <li><span class="step-pill">01</span> Open the invite link in Chrome or Edge. It looks like: <code>https://&lt;host&gt;/exam/&lt;token&gt;</code>.</li>
    <li><span class="step-pill">02</span> The <strong>Student Gate</strong> page will confirm your name and the test title. Click <strong>Begin Pre-flight</strong>.</li>
    <li><span class="step-pill">03</span> On the <strong>Environment Check</strong> page, you'll go through 3 gated steps. You cannot proceed until all are complete.</li>
  </ol>

  <h2>4 · Pre-flight Step 01 — Enable Camera & Microphone</h2>
  <ol>
    <li>Click <strong>Enable Camera &amp; Microphone</strong>.</li>
    <li>Your browser will pop up a permission request. Click <strong>Allow</strong> for BOTH camera and microphone.</li>
    <li>Once the live video preview shows your face, this step is ✓ done.</li>
  </ol>
  <div class="warn">
    If you accidentally click <em>Block</em>, the test will refuse to start. To fix: click the 🔒 icon in the address bar → set Camera &amp; Microphone to <em>Allow</em> → reload the page.
  </div>

  <h2>5 · Pre-flight Step 02 — Verify Identity (Live)</h2>
  <p>You'll see a <strong>live camera preview with a dashed box labelled "HOLD ID HERE"</strong>. You have two options:</p>
  <ol>
    <li><strong>Capture from Camera</strong> (recommended): Hold your photo ID steadily inside the dashed box. Click <strong>Capture from Camera</strong>. The snapshot is OCR'd by AI.</li>
    <li><strong>Upload photo</strong>: If your webcam image is blurry, take a clearer photo of your ID with your phone and upload the image file.</li>
  </ol>
  <div class="ok">
    The AI reads the name on your ID and compares it with your assigned name. <strong>A match of ≥ 75% is required.</strong> Case, punctuation, and name order do not matter — only the actual letters.
  </div>
  <div class="warn">
    If verification fails (e.g., wrong person's ID, or name too different), you must re-upload. The test will not start otherwise.
  </div>

  <h2>6 · Pre-flight Step 03 — 360° Room Scan</h2>
  <p>HIMT needs a quick panoramic view of your room to confirm no one else is present, no study material is visible, and no second screen is on.</p>
  <h3>Option A — Mobile phone scan (recommended)</h3>
  <ol>
    <li>Click <strong>Scan with Phone (QR)</strong>. A QR code appears on your laptop.</li>
    <li>Open your phone's camera app and scan the QR code. Tap the link that appears.</li>
    <li>On the phone page, tap <strong>Allow</strong> when asked for camera permission.</li>
    <li>Hold your phone at arm's length. Tap <strong>Start 360° Scan</strong>.</li>
    <li>A 10-second timer begins. <strong>Slowly rotate your body</strong> in a full circle so the phone camera sees every wall, the ceiling, and the floor behind your chair.</li>
    <li>When the timer ends, the video auto-uploads. You'll see "✓ Upload complete — return to your laptop."</li>
    <li>Your laptop page automatically updates to show "Room scan received ✓".</li>
  </ol>
  <h3>Option B — Webcam (fallback, if no phone)</h3>
  <ol>
    <li>Physically pick up your laptop and point the webcam Front, then Left, then Right, then Behind you.</li>
    <li>Click the matching button on screen for each direction to capture a still.</li>
    <li>All four angles must be captured to proceed.</li>
  </ol>

  <h2>7 · The Live Test</h2>
  <ol>
    <li>Once all pre-flight checks are green, click <strong>Enter Live Test</strong>.</li>
    <li>The browser asks permission to <strong>share your screen</strong> — choose "Entire Screen" (not a window or tab).</li>
    <li>The browser enters <strong>fullscreen lockdown</strong>. You cannot switch tabs, minimise, or Alt-Tab. Any attempt is flagged.</li>
    <li>For each question:
      <ul>
        <li>The question appears on screen with a <strong>Time-To-Respond (TTR)</strong> countdown (usually 5 seconds).</li>
        <li>Your voice activity is detected — when you start speaking, recording begins automatically.</li>
        <li>You have a fixed time to answer (usually 30–60 seconds). A countdown is visible.</li>
        <li>Speak clearly and to the point. Your audio is recorded AND transcribed in real-time in your browser.</li>
        <li>When time expires (or you click <strong>Finish Answer</strong>), the system moves to the next question.</li>
      </ul>
    </li>
    <li>You may <strong>skip</strong> a question, but it scores zero.</li>
    <li>When all questions are done, the test submits automatically and you're taken to the "Test Complete" screen.</li>
  </ol>

  <h2>8 · What Is Being Recorded</h2>
  <ul>
    <li>Your webcam video (continuous, full duration).</li>
    <li>Your microphone audio (continuous).</li>
    <li>Your screen (continuous, with a subtle watermark bearing your name, attempt ID, and IP).</li>
    <li>Snapshots of any tab switch / fullscreen exit / suspicious event.</li>
    <li>The 360° room video from your phone (if used).</li>
    <li>A 30-second audio fingerprint to detect background voices.</li>
  </ul>
  <p>All data is encrypted in transit and stored securely by HIMT. It is used only for assessment integrity review.</p>

  <h2>9 · Proctoring Rules — Do's and Don'ts</h2>
  <table>
    <tr><th>✅ Allowed</th><th>❌ Flagged as Violation</th></tr>
    <tr>
      <td>Looking at the camera and screen</td>
      <td>Looking off-screen for &gt; 3 seconds</td>
    </tr>
    <tr>
      <td>Speaking clearly in English</td>
      <td>Someone else speaking / background voices</td>
    </tr>
    <tr>
      <td>Taking a sip of water silently</td>
      <td>Leaving your seat</td>
    </tr>
    <tr>
      <td>Pausing to think (up to 5 sec)</td>
      <td>Tab switching, minimising, Alt-Tab</td>
    </tr>
    <tr>
      <td>Using your original photo ID proof</td>
      <td>Second monitor / external display</td>
    </tr>
    <tr>
      <td></td>
      <td>Reading from notes / phone / book</td>
    </tr>
    <tr>
      <td></td>
      <td>Disconnecting webcam / covering the lens</td>
    </tr>
    <tr>
      <td></td>
      <td>Virtual camera software (OBS, ManyCam, etc.)</td>
    </tr>
  </table>
  <div class="warn">
    Each violation is logged with a severity: <span class="mono">low (1)</span>, <span class="mono">medium (2)</span>, <span class="mono">high (3)</span>. The total severity score reduces your final mark by up to 20%. Repeated high-severity violations can disqualify the attempt.
  </div>

  <h2>10 · After the Test</h2>
  <ol>
    <li>You'll see a "Test Complete" screen confirming submission.</li>
    <li>Close the browser tab. Do NOT re-open the invite link — it's single-use.</li>
    <li>HIMT's AI grades transcripts within minutes. A human evaluator reviews the audio/video and finalises your score.</li>
    <li>You will be notified of your result via email within 5 working days.</li>
  </ol>

  <h2>11 · Common Issues &amp; Fixes</h2>
  <table>
    <tr><th>Problem</th><th>Fix</th></tr>
    <tr><td>"Camera permission denied"</td><td>Click 🔒 in address bar → Camera: Allow → refresh page</td></tr>
    <tr><td>Only audio is captured, no video</td><td>Another app (Zoom/Teams) has the camera. Close it completely and refresh.</td></tr>
    <tr><td>ID name doesn't match</td><td>Re-capture the correct candidate's photo ID with good lighting.</td></tr>
    <tr><td>Phone QR won't open</td><td>Both laptop and phone must be online. Try switching phone to mobile data.</td></tr>
    <tr><td>Question freezes</td><td>Refresh the page once. Your attempt resumes from the same question.</td></tr>
    <tr><td>Transcription looks wrong</td><td>That's expected — your audio is also recorded. The human evaluator listens to the actual speech.</td></tr>
    <tr><td>Can't exit fullscreen</td><td>Press <code>Esc</code>. This is flagged but won't end the test.</td></tr>
  </table>

  <h2>12 · Contact &amp; Support</h2>
  <p>If you hit a blocker you cannot fix, contact your HIMT assessment coordinator on the number shared in your invite email. Do <strong>not</strong> email once the test has started — the slot is time-bound.</p>

  <div class="ft">
    HIMT — Himalayan Institute of Maritime Training · Confidential · Issued to registered candidates only · Reproduction prohibited.
  </div>
</div>
</body>
</html>
"""
