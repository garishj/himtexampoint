import { useEffect, useRef, useState, useCallback } from "react";
import { useParams, useNavigate } from "react-router-dom";
import { studentApi } from "../lib/api";
import { getCamMicStream } from "../lib/media";
import { setSessionCamStream, startSessionWebcamRecording, hasSessionWebcamRecording } from "../lib/sessionMedia";
import { Button } from "../components/ui/button";
import { Logo, Overline } from "../components/himt/Primitives";
import { toast } from "sonner";
import { Camera, IdCard, Rotate3D, CheckCircle2, ArrowRight, Upload, RefreshCw, Loader2 } from "lucide-react";

const DIRECTIONS = ["Front", "Left", "Right", "Behind"];

export default function EnvironmentCheck() {
  const { token } = useParams();
  const nav = useNavigate();
  const [attempt, setAttempt] = useState(null);
  const [test, setTest] = useState(null);
  const [stream, setStream] = useState(null);
  const [camOk, setCamOk] = useState(false);
  const [idUploaded, setIdUploaded] = useState(false);
  const [idOCR, setIdOCR] = useState(null);
  const [idPreviewUrl, setIdPreviewUrl] = useState(null); // data-URL of last captured ID card shown to student
  const [idUploading, setIdUploading] = useState(false);
  const [envCaptured, setEnvCaptured] = useState({});
  const [scanMode, setScanMode] = useState("phone"); // "phone" | "webcam"
  const [handoffToken, setHandoffToken] = useState(null);
  const [qrUrl, setQrUrl] = useState(null);
  const [phoneReceived, setPhoneReceived] = useState(false);
  const pollRef = useRef(null);
  const videoRef = useRef(null);
  const idVideoRef = useRef(null);
  const canvasRef = useRef(null);
  const api = studentApi(token);

  // Callback refs that IMMEDIATELY bind the live stream to each <video>
  // element as soon as it mounts (and re-bind on remount). A useEffect on
  // [stream] isn't enough on some laptops: if a parent re-render remounts
  // the <video>, the new DOM node has no srcObject and the preview stays
  // black. Callback refs fire on every mount AND on every new stream.
  const bindVideoEl = useCallback((el, refBox) => {
    refBox.current = el;
    if (!el) return;
    if (stream && el.srcObject !== stream) {
      try {
        el.srcObject = stream;
        const p = el.play();
        if (p && typeof p.catch === "function") p.catch(() => {});
      } catch (e) { /* noop */ }
    }
  }, [stream]);

  const mainVideoRefCb = useCallback((el) => bindVideoEl(el, videoRef), [bindVideoEl]);
  const idVideoRefCb   = useCallback((el) => bindVideoEl(el, idVideoRef), [bindVideoEl]);

  // Belt-and-braces: also rebind whenever `stream` toggles (covers the case
  // where callback ref fires before stream state is ready).
  useEffect(() => {
    if (!stream) return;
    [videoRef.current, idVideoRef.current].forEach((v) => {
      if (!v) return;
      try {
        if (v.srcObject !== stream) v.srcObject = stream;
        const p = v.play();
        if (p && typeof p.catch === "function") p.catch(() => {});
      } catch (e) { /* noop */ }
    });
  }, [stream]);

  useEffect(() => {
    (async () => {
      try {
        const { data } = await api.post("/student/attempt/start");
        setAttempt(data);
        // Fetch test (incl. proctoring_config) via the student attempt endpoint
        const { data: full } = await api.get(`/student/attempt/${data.id}`);
        setTest(full.test);
      } catch (e) {
        toast.error(e?.response?.data?.detail || "Cannot start attempt");
      }
    })();
    // eslint-disable-next-line
  }, []);

  const pc = test?.proctoring_config || {};
  const requireId = pc.id_ocr !== false;
  const requireEnvScan = pc.env_scan_360 !== false;

  const enableCam = async () => {
    try {
      const s = await getCamMicStream();
      const v = s.getVideoTracks();
      if (v.length === 0 || v[0].readyState !== "live") {
        s.getTracks().forEach((t) => t.stop());
        toast.error("Camera permission was denied or no webcam detected. Please allow the camera and retry.", { duration: 8000 });
        return;
      }
      setStream(s);
      // Persist the stream at module level so LiveTest can reuse it without
      // triggering another browser permission prompt.
      setSessionCamStream(s);
      // Start session-long webcam recording the moment the candidate grants
      // permission — covers the entire pre-flight + live test + submit window.
      // Chunks are uploaded every ~5s to /recording-chunk so a tab crash or
      // network drop loses at most a few seconds, not the entire session.
      if ((test?.proctoring_config || {}).webcam_recording !== false) {
        try {
          startSessionWebcamRecording({ api, attemptId: attempt?.id });
        } catch (e) { /* noop */ }
      }
      // The useEffect above binds the stream to BOTH preview video elements
      // as soon as setStream triggers a re-render; no direct assignment needed.
      setCamOk(true);
      toast.success("Camera & microphone enabled. Session recording has started.");
    } catch (e) {
      const msg = (e && e.name === "NotAllowedError")
        ? "Camera/microphone permission denied. Enable both in your browser site settings and try again."
        : (e && e.name === "NotFoundError")
          ? "No camera or microphone detected. Connect a webcam and retry."
          : "Permission denied for camera/mic.";
      toast.error(msg, { duration: 8000 });
    }
  };

  /**
   * Wait until the main preview video is actually playing real frames
   * (videoWidth > 0 and readyState >= HAVE_CURRENT_DATA). On slow laptops,
   * drawing the video immediately after stream assignment yields a 0×0 /
   * all-black canvas — which is why so many ID captures were failing OCR.
   * Bail out after ~4s so the UI never hangs.
   */
  const waitForVideoReady = async () => {
    const v = videoRef.current;
    if (!v) return false;
    const deadline = Date.now() + 4000;
    while (Date.now() < deadline) {
      if (v.readyState >= 2 && v.videoWidth > 0 && v.videoHeight > 0) return true;
      await new Promise((r) => setTimeout(r, 120));
    }
    return v.videoWidth > 0;
  };

  const snapshot = async () => {
    if (!videoRef.current || !canvasRef.current) return null;
    const ready = await waitForVideoReady();
    if (!ready) return null;
    const v = videoRef.current;
    const c = canvasRef.current;
    c.width = v.videoWidth || 1280;
    c.height = v.videoHeight || 720;
    c.getContext("2d").drawImage(v, 0, 0, c.width, c.height);
    return new Promise((resolve) => c.toBlob(resolve, "image/jpeg", 0.92));
  };

  const captureIdFromCamera = async () => {
    if (!camOk) return toast.error("Enable the camera first");
    if (idUploading) return;
    toast.loading("Capturing frame…", { id: "ocr" });
    const blob = await snapshot();
    if (!blob || blob.size < 5000) {
      toast.error("Camera frame was not ready. Hold still and tap Capture again.", { id: "ocr", duration: 6000 });
      return;
    }
    // Immediate local preview so student can see exactly what was captured,
    // even before OCR comes back — they can decide to retake if blurred.
    try {
      if (idPreviewUrl) URL.revokeObjectURL(idPreviewUrl);
    } catch (e) { /* noop */ }
    setIdPreviewUrl(URL.createObjectURL(blob));
    await uploadIdCard(new File([blob], "id_card.jpg", { type: "image/jpeg" }));
  };

  const handleIdFileUpload = (file) => {
    if (!file) return;
    try {
      if (idPreviewUrl) URL.revokeObjectURL(idPreviewUrl);
    } catch (e) { /* noop */ }
    setIdPreviewUrl(URL.createObjectURL(file));
    uploadIdCard(file);
  };

  const retakeId = () => {
    try { if (idPreviewUrl) URL.revokeObjectURL(idPreviewUrl); } catch (e) { /* noop */ }
    setIdPreviewUrl(null);
    setIdOCR(null);
    setIdUploaded(false);
  };

  const uploadIdCard = async (file) => {
    if (!attempt) return;
    setIdUploading(true);
    toast.loading("Running OCR on ID card…", { id: "ocr" });
    try {
      const fd = new FormData();
      fd.append("file", file);
      const { data } = await api.post(`/student/attempt/${attempt.id}/id-card`, fd);
      setIdOCR(data.ocr);
      if (data.ocr?.verified) {
        setIdUploaded(true);
        toast.success(`Identity verified (${Math.round((data.ocr.match_ratio || 0) * 100)}% match).`, { id: "ocr" });
      } else {
        setIdUploaded(false);
        const pct = Math.round((data.ocr?.match_ratio || 0) * 100);
        const detected = data.ocr?.name || "(name not detected)";
        toast.error(
          `ID name "${detected}" matched only ${pct}% with "${data.ocr?.expected_name || "assigned student"}". Need ≥75% — please re-upload a clearer photo of the correct student's ID.`,
          { id: "ocr", duration: 8000 },
        );
      }
    } catch (e) {
      toast.error("ID upload failed — please retake.", { id: "ocr", duration: 6000 });
    } finally {
      setIdUploading(false);
    }
  };

  const captureEnv = async (direction) => {
    const blob = await snapshot();
    if (!blob) return toast.error("Camera not ready — hold still and retry.");
    const fd = new FormData();
    fd.append("direction", direction);
    fd.append("file", new File([blob], `${direction}.jpg`, { type: "image/jpeg" }));
    try {
      await api.post(`/student/attempt/${attempt.id}/env-scan`, fd);
      setEnvCaptured((p) => ({ ...p, [direction]: true }));
      toast.success(`${direction} scan captured.`);
    } catch (e) {
      toast.error("Scan upload failed");
    }
  };

  const allEnvDone = !requireEnvScan || (scanMode === "phone" ? phoneReceived : DIRECTIONS.every((d) => envCaptured[d]));

  const generateQrHandoff = async () => {
    if (!attempt) return;
    try {
      const { data } = await api.post(`/student/attempt/${attempt.id}/env-scan-handoff`);
      setHandoffToken(data.handoff_token);
      const url = `${window.location.origin}/env-scan/${data.handoff_token}`;
      setQrUrl(url);
      // Start polling for status
      if (pollRef.current) clearInterval(pollRef.current);
      pollRef.current = setInterval(async () => {
        try {
          const { data: st } = await api.get(`/student/attempt/${attempt.id}/env-scan-status`);
          if (st.received) {
            setPhoneReceived(true);
            clearInterval(pollRef.current);
            toast.success("360° room scan received from phone.");
          }
        } catch (e) {}
      }, 2500);
    } catch (e) {
      toast.error("Could not generate QR code");
    }
  };

  useEffect(() => () => {
    if (pollRef.current) clearInterval(pollRef.current);
    try { if (idPreviewUrl) URL.revokeObjectURL(idPreviewUrl); } catch (e) { /* noop */ }
  }, [idPreviewUrl]);
  const idOk = !requireId || idUploaded;
  const canProceed = camOk && idOk && allEnvDone;

  const proceed = () => {
    // IMPORTANT: do NOT stop the stream — it is stored in sessionMedia and
    // reused by the LiveTest page so the candidate is not prompted twice.
    // The stream and recorder are released on submit via releaseSessionMedia().
    nav(`/exam/${token}/live`);
  };

  return (
    <div className="min-h-screen bg-white">
      <header className="border-b border-slate-200">
        <div className="max-w-[1400px] mx-auto px-6 lg:px-10 h-16 flex items-center justify-between">
          <Logo />
          <Overline>Pre-flight checks</Overline>
        </div>
      </header>

      <main className="max-w-[1400px] mx-auto px-6 lg:px-10 py-10">
        <h1 className="font-display font-black tracking-tighter text-[#0A2540] text-4xl sm:text-5xl">
          Environment & Identity Check
        </h1>
        <p className="text-slate-600 mt-2">
          Complete all three stages to unlock the test.
        </p>

        <div className="mt-10 grid lg:grid-cols-3 gap-6">
          {/* Camera (always on - needed for recording & other checks) */}
          <Step
            number="01"
            icon={Camera}
            title="Enable camera & microphone"
            done={camOk}
            testid="step-camera"
          >
            <div className="bg-black aspect-video rounded-sm overflow-hidden">
              <video ref={mainVideoRefCb} muted playsInline autoPlay className="w-full h-full object-cover" data-testid="env-webcam-preview" />
            </div>
            <canvas ref={canvasRef} className="hidden" />
            {!camOk ? (
              <Button onClick={enableCam} className="w-full mt-4 bg-[#0A2540] text-white rounded-sm" data-testid="enable-cam-btn">
                <Camera size={16} className="mr-2" /> Enable Camera
              </Button>
            ) : (
              <>
                <div className="mt-4 flex items-center gap-2 text-sm text-green-700 font-bold">
                  <CheckCircle2 size={16} /> Camera & mic active
                </div>
                {hasSessionWebcamRecording() && (
                  <div className="mt-2 flex items-center gap-2 text-xs font-mono tracking-wider uppercase text-red-600" data-testid="session-recording-banner">
                    <span className="h-2 w-2 rounded-full bg-red-500 recording-pulse inline-block" />
                    Session recording · running
                  </div>
                )}
              </>
            )}
          </Step>

          {/* ID Card — gated by pc.id_ocr */}
          {requireId && (
            <Step
              number="02"
              icon={IdCard}
              title="Verify your identity (live)"
              done={idUploaded}
              testid="step-id"
              disabled={!camOk}
            >
            <div className="space-y-3">
              {/* Live framing preview with dashed overlay */}
              <div className="relative bg-black aspect-video rounded-sm overflow-hidden">
                <video
                  ref={idVideoRefCb}
                  playsInline muted autoPlay
                  className="absolute inset-0 w-full h-full object-cover"
                  data-testid="id-capture-preview"
                />
                {/* Dashed framing guide */}
                <div className="absolute inset-0 flex items-center justify-center pointer-events-none">
                  <div className="border-2 border-dashed border-white/80 rounded-md w-[78%] aspect-[1.586/1] relative">
                    <span className="absolute -top-3 left-3 bg-[#0A2540] text-white text-[10px] font-bold tracking-[0.2em] px-2 py-0.5 rounded-sm">
                      HOLD ID HERE
                    </span>
                    <span className="absolute -bottom-3 right-3 bg-white text-[#0A2540] text-[10px] font-mono font-bold px-2 py-0.5 rounded-sm border border-slate-300">
                      ID-CARD · 1.586:1
                    </span>
                  </div>
                </div>
                {!camOk && (
                  <div className="absolute inset-0 bg-slate-900/80 flex items-center justify-center text-xs text-white font-mono">
                    Enable the camera first
                  </div>
                )}
              </div>

              {/* Captured ID preview — shown after the student taps Capture
                  so they can *see* what the examiner will receive and retake
                  if blurred / glare / cropped. */}
              {idPreviewUrl && (
                <div className="bg-slate-50 border border-slate-300 rounded-sm p-3" data-testid="captured-id-preview">
                  <div className="flex items-center justify-between mb-2">
                    <span className="text-[10px] font-mono tracking-[0.2em] uppercase text-slate-600 font-bold">
                      Captured · review for clarity
                    </span>
                    {idUploading && <Loader2 size={12} className="animate-spin text-[#2563EB]" />}
                  </div>
                  <img
                    src={idPreviewUrl}
                    alt="Captured ID"
                    className="w-full rounded-sm border border-slate-300 bg-black"
                    data-testid="captured-id-image"
                  />
                  <div className="text-[11px] text-slate-600 mt-2 leading-snug">
                    If the name or photo is blurry, glared, or cut off, tap <b>Retake</b> and hold the ID steady inside the dashed frame.
                  </div>
                  <button
                    onClick={retakeId}
                    disabled={idUploading}
                    className="mt-2 w-full text-xs font-bold tracking-wider uppercase py-2 rounded-sm border border-slate-400 bg-white hover:bg-slate-50 disabled:opacity-50"
                    data-testid="retake-id-btn"
                  >
                    <RefreshCw size={12} className="inline mr-1" /> Retake ID
                  </button>
                </div>
              )}

              {/* Status */}
              {idOCR && (
                <div className="bg-slate-50 border border-slate-200 rounded-sm p-3 text-xs">
                  <div className={`font-bold ${idOCR.verified ? "text-green-700" : "text-red-700"}`}>
                    {idOCR.verified ? "Identity verified ✓" : "Identity NOT verified ✕"}
                  </div>
                  <div className="text-slate-600 mt-1 font-mono" data-testid="id-ocr-details">
                    Detected: {idOCR.name || "—"} · Expected: {idOCR.expected_name || "—"}<br />
                    Match: <span className={idOCR.verified ? "text-green-700 font-bold" : "text-red-700 font-bold"}>
                      {Math.round((idOCR.match_ratio || 0) * 100)}%
                    </span> (need ≥ 75%)
                  </div>
                  {!idOCR.verified && (
                    <div className="mt-2 text-red-700">
                      Re-upload a clearer photo of the correct student's ID. The test cannot start until this matches.
                    </div>
                  )}
                </div>
              )}

              {/* Actions */}
              <div className="flex gap-2">
                <Button
                  onClick={captureIdFromCamera}
                  disabled={!camOk || idUploading}
                  className="flex-1 bg-[#2563EB] text-white rounded-sm disabled:opacity-60"
                  data-testid="capture-id-camera-btn"
                >
                  {idUploading ? <Loader2 size={14} className="mr-1 animate-spin" /> : <Camera size={14} className="mr-1" />}
                  {idUploading ? "Working…" : (idPreviewUrl ? "Recapture" : "Capture from Camera")}
                </Button>
                <label className="flex-1">
                  <input
                    type="file" accept="image/*" capture="environment"
                    className="hidden" disabled={!camOk || idUploading}
                    onChange={(e) => handleIdFileUpload(e.target.files[0])}
                    data-testid="id-upload-input"
                  />
                  <span className={`w-full block text-center cursor-pointer px-4 py-2 border border-slate-300 rounded-sm text-sm font-bold ${(!camOk || idUploading) ? "opacity-50 cursor-not-allowed" : "hover:bg-slate-50"}`}>
                    <Upload size={14} className="inline mr-1" /> Upload photo
                  </span>
                </label>
              </div>
              <p className="text-[10px] text-slate-500 font-mono text-center">
                Hold your ID inside the dashed box · name must match ≥ 75%
              </p>
            </div>
            </Step>
          )}

          {/* 360 scan — gated by pc.env_scan_360 */}
          {requireEnvScan && (
            <Step
              number={requireId ? "03" : "02"}
              icon={Rotate3D}
              title="360° environment scan"
              done={allEnvDone}
              testid="step-360"
              disabled={!camOk}
            >
            <div className="flex gap-2 text-xs font-mono mb-4">
              <button
                className={`flex-1 py-2 rounded-sm border ${scanMode === "phone" ? "bg-[#0A2540] text-white border-[#0A2540]" : "bg-white border-slate-300"}`}
                onClick={() => setScanMode("phone")}
                data-testid="scan-mode-phone"
              >Phone (QR) — recommended</button>
              <button
                className={`flex-1 py-2 rounded-sm border ${scanMode === "webcam" ? "bg-[#0A2540] text-white border-[#0A2540]" : "bg-white border-slate-300"}`}
                onClick={() => setScanMode("webcam")}
                data-testid="scan-mode-webcam"
              >Webcam (4 angles)</button>
            </div>

            {scanMode === "phone" ? (
              <div className="text-sm text-slate-700">
                {!qrUrl ? (
                  <>
                    <p>Scan a QR code with your phone, record a 10-second 360° room sweep, and the video will auto-upload here.</p>
                    <Button
                      onClick={generateQrHandoff}
                      disabled={!camOk || !attempt}
                      className="mt-4 bg-[#2563EB] text-white rounded-sm w-full"
                      data-testid="generate-qr-btn"
                    >
                      <Rotate3D size={14} className="mr-1" /> Generate QR code
                    </Button>
                  </>
                ) : phoneReceived ? (
                  <div className="bg-emerald-50 border border-emerald-300 rounded-sm p-4 text-center">
                    <CheckCircle2 size={32} className="mx-auto text-emerald-600" />
                    <div className="font-bold text-emerald-700 mt-2">360° room scan received ✓</div>
                    <div className="text-xs font-mono text-slate-500 mt-1">You can proceed to the live test.</div>
                  </div>
                ) : (
                  <div className="bg-slate-50 border border-slate-200 rounded-sm p-4 text-center">
                    <img
                      alt="Scan with phone"
                      src={`https://api.qrserver.com/v1/create-qr-code/?size=220x220&margin=10&data=${encodeURIComponent(qrUrl)}`}
                      className="mx-auto rounded-sm bg-white p-2 border border-slate-200"
                      data-testid="qr-image"
                    />
                    <div className="text-xs font-mono text-slate-500 mt-3 break-all px-2">{qrUrl}</div>
                    <div className="mt-3 text-sm text-slate-700">
                      <span className="recording-pulse inline-block w-2 h-2 rounded-full bg-amber-500 mr-2"></span>
                      Waiting for phone upload…
                    </div>
                    <ol className="text-left text-xs font-mono text-slate-600 mt-4 pl-5 list-decimal space-y-1">
                      <li>Open your phone's camera and scan this QR.</li>
                      <li>Tap the link → Allow camera → Start 360° Scan.</li>
                      <li>Slowly rotate your body 360° over 10 seconds.</li>
                      <li>This page will update automatically.</li>
                    </ol>
                  </div>
                )}
              </div>
            ) : (
              <>
                <p className="text-sm text-slate-600">Physically rotate the laptop (or use a mirror) so the webcam points in each direction, then click the matching button.</p>
                <div className="grid grid-cols-2 gap-2 mt-4">
                  {DIRECTIONS.map((d) => (
                    <Button
                      key={d}
                      variant={envCaptured[d] ? "default" : "outline"}
                      onClick={() => captureEnv(d)}
                      disabled={!camOk}
                      className={`rounded-sm ${envCaptured[d] ? "bg-green-600 text-white hover:bg-green-700" : "border-slate-300"}`}
                      data-testid={`scan-${d.toLowerCase()}-btn`}
                    >
                      {envCaptured[d] ? <CheckCircle2 size={14} className="mr-1" /> : null}
                      {d}
                    </Button>
                  ))}
                </div>
              </>
            )}
          </Step>
          )}
        </div>

        <div className="mt-12 p-8 bg-[#0A2540] rounded-sm flex items-center justify-between text-white">
          <div>
            <Overline className="text-white/70">Security acknowledgement</Overline>
            <p className="mt-2 max-w-xl">
              I agree to the rules of examination, including lockdown browser, continuous recording and AI-based proctoring.
            </p>
          </div>
          <Button
            onClick={proceed}
            disabled={!canProceed}
            className="bg-white text-[#0A2540] hover:bg-white/90 rounded-sm px-8 py-6 text-base font-bold disabled:opacity-50"
            data-testid="proceed-to-test-btn"
          >
            Enter Test <ArrowRight size={18} className="ml-2" />
          </Button>
        </div>
      </main>
    </div>
  );
}

function Step({ number, icon: Icon, title, done, children, disabled, testid }) {
  return (
    <div className={`border rounded-sm p-6 bg-white ${done ? "border-green-500" : disabled ? "border-slate-200 opacity-60" : "border-slate-300"}`} data-testid={testid}>
      <div className="flex items-center gap-3">
        <div className={`h-8 w-8 flex items-center justify-center rounded-sm font-mono font-black text-xs ${done ? "bg-green-600 text-white" : "bg-[#0A2540] text-white"}`}>
          {done ? <CheckCircle2 size={14} /> : number}
        </div>
        <div className="font-display font-bold text-[#0A2540] tracking-tight">{title}</div>
        <Icon size={16} className="ml-auto text-slate-400" />
      </div>
      <div className="mt-5">{children}</div>
    </div>
  );
}
