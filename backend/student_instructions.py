"""HIMT Student Instructions — served as a downloadable HTML/PDF-printable document.

IMPORTANT: this document is intentionally written at a user-facing level. It
MUST NOT expose how violations are detected (tab-switch hooks, audio
fingerprinting, gaze tracking thresholds, etc.) — exposing them gives
candidates a roadmap to cheat. Keep descriptions outcome-focused only.
"""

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
    <div class="sub">v2.0 · 2026</div>
  </div>

  <p>Welcome to the BSM DNS Sponsorship oral assessment. Please read this guide fully <strong>before</strong> your scheduled slot. It walks you through everything you'll see on the day — what to prepare, what happens in the pre-test, and how to answer questions. If you follow the steps below, your assessment will go smoothly.</p>

  <div class="callout">
    <strong>Quick checklist — have these ready:</strong>
    <ul>
      <li>A desktop or laptop with <strong>Google Chrome</strong> or <strong>Microsoft Edge</strong> (latest version). Safari, Firefox, tablets and phones will not work.</li>
      <li>A working <strong>webcam</strong> and <strong>wired microphone/headset</strong>.</li>
      <li>Your <strong>original photo ID</strong> (any valid government-issued ID — Aadhaar, Passport, Driving Licence, Voter ID).</li>
      <li>A <strong>smartphone — mandatory</strong> (you will use it for a brief room scan).</li>
      <li>A quiet, well-lit room with no other people present.</li>
      <li>A stable internet connection.</li>
      <li>Your invite link from the HIMT team (emailed to you).</li>
    </ul>
  </div>

  <h2>1 · System Requirements</h2>
  <table>
    <tr><th>Item</th><th>Requirement</th></tr>
    <tr><td>Browser</td><td>Google Chrome or Microsoft Edge (latest version)</td></tr>
    <tr><td>Device</td><td>Desktop or laptop. <strong>Tablets and phones are not supported.</strong></td></tr>
    <tr><td>Operating System</td><td>Windows 10+ or macOS 11+</td></tr>
    <tr><td>Camera</td><td>Built-in or USB webcam</td></tr>
    <tr><td>Microphone</td><td><strong>Wired</strong> headset / earphones / built-in mic only</td></tr>
    <tr><td>Smartphone</td><td>Mandatory — any Android or iPhone with a working camera</td></tr>
    <tr><td>Internet</td><td>Stable broadband (wired connection preferred)</td></tr>
  </table>

  <div class="warn">
    <strong>Do NOT use:</strong> Safari, Firefox, a tablet, a phone, a Mac with Safari, or any locked-down school/college device. These will not pass the pre-test check and you will be blocked from starting.
  </div>

  <h2>2 · Audio &amp; Headset Rules — Very Important</h2>
  <div class="warn">
    <strong>Wired headsets / earphones only.</strong> Do NOT use AirPods, wireless earbuds, Bluetooth headsets, or any wireless audio device. Bluetooth audio is known to disconnect or switch devices unexpectedly during the test, and <strong>your voice may not be recorded</strong> — which means your answers are lost and scored zero.
  </div>
  <ul>
    <li>✅ <strong>Allowed:</strong> wired 3.5 mm earphones, wired USB headset, or the built-in laptop microphone.</li>
    <li>❌ <strong>Not allowed:</strong> AirPods, any Bluetooth earbuds/headset, wireless collar mics, wireless gaming headsets.</li>
    <li>If you only have wireless headphones, <strong>remove them</strong> and use the laptop's built-in mic — you will be clearly heard.</li>
    <li>Speak directly toward the microphone. Do not cover it with your hand or hair.</li>
  </ul>

  <h2>3 · Before the Test — Preparation</h2>
  <ol>
    <li>Close all other applications, browser tabs, Zoom/Teams/Meet, email, and chat apps.</li>
    <li>Disable browser extensions, especially ad-blockers, password managers, and any screen-share extensions.</li>
    <li>Plug in your laptop to a power source.</li>
    <li>Sit with good lighting on your face. Face a plain wall if possible.</li>
    <li>Keep your photo ID and a glass of water within reach — <strong>nothing else</strong> on the desk.</li>
    <li>Inform people at home that you must not be disturbed.</li>
    <li>Keep your phone fully charged and nearby, with the camera ready.</li>
  </ol>

  <h2>4 · Starting the Test</h2>
  <ol>
    <li><span class="step-pill">01</span> Open the invite link in Chrome or Edge. It looks like: <code>https://&lt;host&gt;/exam/&lt;token&gt;</code>.</li>
    <li><span class="step-pill">02</span> The <strong>Student Gate</strong> page confirms your name and the test title. Review the rules and click <strong>Begin Pre-test</strong>.</li>
    <li><span class="step-pill">03</span> On the <strong>Pre-test</strong> page you'll complete a few short checks in order. You cannot proceed until each one is ✓ green.</li>
  </ol>

  <h2>5 · Pre-test Step 01 — Enable Camera &amp; Microphone</h2>
  <ol>
    <li>Click <strong>Enable Camera &amp; Microphone</strong>.</li>
    <li>Your browser will show a permission request. Click <strong>Allow</strong> for BOTH camera and microphone.</li>
    <li>When the live video preview shows your face, this step is ✓ done.</li>
  </ol>
  <div class="warn">
    If you accidentally click <em>Block</em>, the test will refuse to start. To fix: click the 🔒 icon in the address bar → set Camera &amp; Microphone to <em>Allow</em> → reload the page.
  </div>

  <h2>6 · Pre-test Step 02 — Capture Your ID Card</h2>
  <p>You'll see a live camera preview with a dashed box labelled <strong>"HOLD ID HERE"</strong>.</p>
  <ol>
    <li>Hold your original photo ID steadily inside the dashed box. Make sure the name and photo are clearly readable.</li>
    <li>Click <strong>Capture from Camera</strong>. You'll see an instant confirmation: "ID card captured ✓".</li>
    <li>If the capture is blurry or the ID is partially cut off, click <strong>Retake</strong> and try again.</li>
  </ol>
  <div class="ok">
    Your ID photo is saved as exam evidence. The HIMT evaluator will cross-check it against your registered name during review.
  </div>

  <h2>7 · Pre-test Step 03 — 360° Room Scan (phone required)</h2>
  <p>HIMT needs a brief panoramic view of your room. This is done via your smartphone.</p>
  <ol>
    <li>Click <strong>Generate QR code</strong>. A QR code appears on your laptop.</li>
    <li>Open your phone's camera app and point it at the QR code. Tap the link that appears.</li>
    <li>On the phone page, tap <strong>Allow</strong> when asked for camera permission.</li>
    <li>Hold the phone at arm's length. Tap <strong>Start 360° Scan</strong>.</li>
    <li>A 10-second timer begins. <strong>Slowly rotate your body</strong> in a full circle so the camera sees every wall, the ceiling, and the floor behind your chair.</li>
    <li>When the timer ends, the video auto-uploads and you'll see "✓ Upload complete". The upload progress bar shows how much has sent.</li>
    <li>Your laptop page will automatically say "360° room scan received ✓".</li>
  </ol>
  <div class="warn">
    Do not put your phone away until the laptop confirms the scan was received. If the upload fails, reload the phone page and try again — your laptop's QR stays valid.
  </div>

  <h2>8 · Pre-test Step 04 — Screen-Sharing Check</h2>
  <p>A short dry-run confirms your browser can share the screen (this is how the test is recorded).</p>
  <ol>
    <li>Click <strong>Run screen-share test</strong>.</li>
    <li>A grey dialog opens titled <strong>"Choose what to share"</strong>. Click the <strong>"Entire screen"</strong> tab at the top.</li>
    <li>Click the <strong>thumbnail preview</strong> of your screen — it will highlight in blue.</li>
    <li>Click the blue <strong>Share</strong> button at the bottom-right.</li>
  </ol>
  <div class="warn">
    <strong>If the Share button stays grey:</strong> you haven't selected the preview yet. Click the screen thumbnail first — it must show a blue border — then Share will become clickable.
  </div>
  <div class="callout">
    <strong>macOS users only:</strong> if the Share button remains grey even after clicking the preview, macOS needs to grant Chrome permission to capture the screen. Open <strong>System Settings → Privacy &amp; Security → Screen Recording</strong>, turn on <strong>Google Chrome</strong>, then <strong>quit and reopen Chrome</strong> (Command+Q). The toggle only takes effect after a full restart. Also disconnect Sidecar, AirPlay, or any mirrored display before retrying.
  </div>

  <h2>9 · The Live Test</h2>
  <p>Once all pre-test checks are green, a summary card shows:</p>
  <ul>
    <li>The <strong>response time</strong> for each question (e.g., "Start speaking within 5 seconds").</li>
    <li>The <strong>total number of questions</strong> you'll be asked.</li>
    <li>A reminder: <strong>Answer out loud. There is no typing.</strong></li>
  </ul>
  <p>When you are ready, click <strong>Start Examination</strong>:</p>
  <ol>
    <li>The browser locks into full-screen. The screen-share dialog appears — follow the same steps as in the pre-test check ("Entire screen" → click preview → Share).</li>
    <li>For each question:
      <ul>
        <li>The question appears on screen with a <strong>countdown</strong>.</li>
        <li>You must <strong>begin speaking within the countdown</strong> or the question auto-skips.</li>
        <li>A blue prompt "<strong>→ Speak your answer now</strong>" tells you exactly when to start.</li>
        <li>Speak clearly and to the point.</li>
        <li>Click <strong>Finish Answer</strong> when you are done, or let the timer end naturally.</li>
      </ul>
    </li>
    <li>You may choose to <strong>skip</strong> a question, but a skipped question scores zero.</li>
    <li>When all questions are answered, the test submits automatically and you are taken to the "Test Complete" screen.</li>
  </ol>

  <h2>10 · On-Screen Indicators During the Test</h2>
  <p>You'll see a few small status icons at the top of the screen:</p>
  <ul>
    <li><strong>Recording dot</strong> — confirms the camera and mic are live.</li>
    <li><strong>Connection quality</strong> (Good / Fair / Poor) — shows your internet health. If it turns amber or red, stay calm and continue. The test keeps running; uploads catch up in the background.</li>
    <li><strong>"Uploading · N"</strong> — may appear briefly on slow networks while your recording catches up. This is normal.</li>
    <li><strong>Question counter</strong> (Q 3/10) — shows your progress.</li>
  </ul>
  <div class="callout">
    If you see a red banner saying "Your microphone is silent" — it means your voice is not being captured. Check that your wired headset is properly plugged in (or switch to the built-in mic from your OS sound settings). Then continue the test.
  </div>

  <h2>11 · Rules of the Examination</h2>
  <p>To protect the integrity of the assessment and your own score, please follow these rules:</p>
  <ul>
    <li>Stay seated in front of the webcam for the entire duration.</li>
    <li>Look at the camera or the screen. Do not look away for long periods.</li>
    <li>Speak clearly in English. Only <strong>your</strong> voice should be audible.</li>
    <li>Do not leave your seat once the test has started.</li>
    <li>Do not consult any notes, books, phones, or other people.</li>
    <li>Do not cover the webcam or disconnect the microphone.</li>
    <li>Do not try to exit full-screen, switch tabs, or open other applications.</li>
    <li>Your session is monitored by AI and by a human evaluator. Any violation is recorded and may reduce your score or lead to disqualification.</li>
  </ul>

  <h2>12 · After the Test</h2>
  <ol>
    <li>You'll see a "Test Complete" screen confirming your submission.</li>
    <li>Close the browser tab. Do <strong>NOT</strong> re-open the invite link — it is single-use and already consumed.</li>
    <li>Your attempt is sent to HIMT for grading. You will be informed of your result via email.</li>
  </ol>

  <h2>13 · Common Issues &amp; Fixes</h2>
  <table>
    <tr><th>Problem</th><th>Fix</th></tr>
    <tr><td>"Camera permission denied"</td><td>Click 🔒 in the address bar → Camera: Allow → refresh the page.</td></tr>
    <tr><td>Only audio is captured, no video</td><td>Another app (Zoom / Teams / Meet) has the camera. Close it completely, then refresh.</td></tr>
    <tr><td>My voice is not being recorded</td><td>Disconnect any Bluetooth earbuds/AirPods. Use a wired headset or the built-in mic. Refresh the pre-test.</td></tr>
    <tr><td>Phone QR won't open</td><td>Both laptop and phone must be online. Try switching the phone to mobile data.</td></tr>
    <tr><td>360° scan keeps "waiting"</td><td>Keep the phone page open until the laptop says "received ✓". Slow Wi-Fi can take 10–30 seconds to upload.</td></tr>
    <tr><td>"Share" button is grey in the screen-share dialog</td><td>Click the <em>screen thumbnail</em> first — it must turn blue — then click Share.</td></tr>
    <tr><td>macOS: Share stays grey even after clicking</td><td>System Settings → Privacy &amp; Security → Screen Recording → enable Chrome → Quit &amp; Reopen Chrome.</td></tr>
    <tr><td>Question freezes</td><td>Refresh the page once. Your attempt resumes from the same question.</td></tr>
    <tr><td>Connection pill shows "Poor"</td><td>Stay calm and continue. Move closer to the Wi-Fi router if possible. Your answers are stored and will upload when the connection recovers.</td></tr>
    <tr><td>Can't exit full-screen</td><td>Press <code>Esc</code>. Note that leaving full-screen is logged.</td></tr>
  </table>

  <h2>14 · Support</h2>
  <p>If you hit a blocker you cannot fix, contact your HIMT assessment coordinator on the number shared in your invite email <strong>before</strong> the test starts. Once the test begins, the slot is time-bound and cannot be paused.</p>

  <div class="ft">
    HIMT — Hindustan Institute of Maritime Training · Confidential · Issued to registered candidates only · Reproduction prohibited.
  </div>
</div>
</body>
</html>
"""
