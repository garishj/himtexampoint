import { useEffect, useRef, useState } from "react";
import { useParams } from "react-router-dom";
import axios from "axios";
import { pickMime, stopAllTracks } from "../lib/media";

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;
const RECORD_SECONDS = 10;

export default function MobileEnvScan() {
  const { handoffToken } = useParams();
  const [phase, setPhase] = useState("loading"); // loading, ready, recording, uploading, done, error
  const [errMsg, setErrMsg] = useState("");
  const [studentName, setStudentName] = useState("");
  const [secondsLeft, setSecondsLeft] = useState(RECORD_SECONDS);
  const [uploadPct, setUploadPct] = useState(0);
  const streamRef = useRef(null);
  const recorderRef = useRef(null);
  const chunksRef = useRef([]);
  const videoRef = useRef(null);
  const tickRef = useRef(null);

  useEffect(() => {
    (async () => {
      try {
        const { data } = await axios.get(`${API}/public/env-scan/${handoffToken}`);
        if (data.status === "consumed") {
          setPhase("done");
          return;
        }
        setStudentName(data.student_name || "");
        setPhase("ready");
      } catch (e) {
        setPhase("error");
        setErrMsg("This link is invalid or has expired. Return to your laptop and generate a new QR code.");
      }
    })();
    return () => {
      clearInterval(tickRef.current);
      stopAllTracks(streamRef.current);
    };
    // eslint-disable-next-line
  }, []);

  const enableCam = async () => {
    try {
      // Smaller capture resolution — a 10-second 360° room sweep is
      // evidence only, not an HD recording. 640x360 @ 15fps keeps the
      // resulting blob well under 2 MB on most phones, so the upload
      // completes in seconds even on shipboard Wi-Fi. Previously the phone
      // was capturing 1280x720 which produced ~8–15 MB webm files.
      const s = await navigator.mediaDevices.getUserMedia({
        video: {
          facingMode: { ideal: "environment" },
          width: { ideal: 640, max: 854 },
          height: { ideal: 360, max: 480 },
          frameRate: { ideal: 15, max: 20 },
        },
        audio: false,
      });
      streamRef.current = s;
      setPhase("armed");
    } catch (e) {
      setPhase("error");
      setErrMsg("Camera permission denied. Please allow camera access and reload this page.");
    }
  };

  // Attach the camera stream to the <video> element whenever both the ref and
  // stream are available. This runs after React mounts the video element for
  // the "armed" / "recording" phases — fixes black-screen bug where the ref
  // was null at the time of assignment inside enableCam().
  useEffect(() => {
    if ((phase === "armed" || phase === "recording") && videoRef.current && streamRef.current) {
      try {
        if (videoRef.current.srcObject !== streamRef.current) {
          videoRef.current.srcObject = streamRef.current;
        }
        const playPromise = videoRef.current.play();
        if (playPromise && typeof playPromise.catch === "function") playPromise.catch(() => {});
      } catch (e) { /* noop */ }
    }
  }, [phase]);

  const startRecording = () => {
    if (!streamRef.current) return;
    chunksRef.current = [];
    const mime = pickMime(true);
    // Cap video bitrate so 10s @ 640×360 produces ~0.5–1 MB blobs. Phone
    // bitrate previously defaulted to ~2–3 Mbps which inflated uploads on
    // weak cellular / shipboard Wi-Fi.
    const opts = {};
    if (mime) opts.mimeType = mime;
    opts.videoBitsPerSecond = 600_000;
    const mr = new MediaRecorder(streamRef.current, opts);
    mr.ondataavailable = (ev) => { if (ev.data && ev.data.size > 0) chunksRef.current.push(ev.data); };
    mr.onstop = uploadRecording;
    mr.start();
    recorderRef.current = mr;
    setPhase("recording");
    setSecondsLeft(RECORD_SECONDS);
    let left = RECORD_SECONDS;
    tickRef.current = setInterval(() => {
      left -= 1;
      setSecondsLeft(left);
      if (left <= 0) {
        clearInterval(tickRef.current);
        try { mr.stop(); } catch (e) {}
      }
    }, 1000);
  };

  const uploadRecording = async () => {
    setPhase("uploading");
    setUploadPct(0);
    try {
      const blob = new Blob(chunksRef.current, { type: recorderRef.current?.mimeType || "video/webm" });
      const fd = new FormData();
      fd.append("file", new File([blob], "env_scan.webm", { type: blob.type }));
      await axios.post(`${API}/public/env-scan/${handoffToken}/upload`, fd, {
        onUploadProgress: (ev) => {
          if (ev && ev.total) {
            setUploadPct(Math.round((ev.loaded * 100) / ev.total));
          } else if (ev && ev.loaded) {
            // Some browsers don't set total — estimate off blob size.
            const est = Math.min(99, Math.round((ev.loaded * 100) / Math.max(1, blob.size)));
            setUploadPct(est);
          }
        },
      });
      setUploadPct(100);
      stopAllTracks(streamRef.current);
      setPhase("done");
    } catch (e) {
      setPhase("error");
      setErrMsg("Upload failed. Check your internet connection and reload this page to try again.");
    }
  };

  return (
    <div className="min-h-screen bg-[#0A2540] text-white flex flex-col" data-testid="mobile-env-scan">
      <div className="p-5 border-b border-white/10">
        <div className="text-[10px] font-mono text-slate-300 tracking-[0.2em] uppercase">HIMT · 360° Room Sweep</div>
        <div className="text-lg font-bold mt-1">{studentName ? `Hello, ${studentName}` : "360° Environment Scan"}</div>
      </div>

      {phase === "loading" && (
        <div className="flex-1 flex items-center justify-center">
          <div className="text-sm text-slate-300">Loading…</div>
        </div>
      )}

      {phase === "error" && (
        <div className="flex-1 flex items-center justify-center p-6 text-center">
          <div>
            <div className="text-red-400 text-3xl mb-3">✕</div>
            <div className="text-base">{errMsg || "Something went wrong."}</div>
          </div>
        </div>
      )}

      {phase === "done" && (
        <div className="flex-1 flex items-center justify-center p-6 text-center">
          <div>
            <div className="text-emerald-400 text-5xl mb-3">✓</div>
            <div className="text-lg font-bold">Upload complete</div>
            <div className="text-sm text-slate-300 mt-2">Return to your laptop — the test will continue automatically.</div>
          </div>
        </div>
      )}

      {phase === "ready" && (
        <div className="flex-1 p-6 flex flex-col">
          <h2 className="text-2xl font-bold mb-3">Room sweep instructions</h2>
          <ol className="text-sm text-slate-200 space-y-2 list-decimal pl-5">
            <li>Hold your phone at arm's length with the <strong>back camera</strong> facing your room.</li>
            <li>Tap <strong>Enable Camera</strong> and allow access.</li>
            <li>Tap <strong>Start 360° Scan</strong> — a 10-second timer begins.</li>
            <li><strong>Slowly rotate your body in a full circle</strong> to show all four walls, the ceiling, and the floor behind you.</li>
            <li>The video uploads automatically when the timer ends.</li>
          </ol>
          <button
            onClick={enableCam}
            className="mt-6 bg-white text-[#0A2540] font-bold py-3 rounded-sm tracking-wide"
            data-testid="enable-phone-cam-btn"
          >
            Enable Camera
          </button>
        </div>
      )}

      {(phase === "armed" || phase === "recording") && (
        <div className="flex-1 flex flex-col">
          <div className="relative flex-1 bg-black">
            <video ref={videoRef} playsInline muted autoPlay className="absolute inset-0 w-full h-full object-cover" />
            {phase === "armed" && (
              <div className="absolute top-6 left-1/2 -translate-x-1/2 bg-amber-500 text-black font-bold text-xs px-3 py-1.5 rounded-full shadow-lg tracking-wide">
                CAMERA READY · TAP BELOW TO START
              </div>
            )}
            {phase === "recording" && (
              <>
                <div className="absolute top-6 left-1/2 -translate-x-1/2 bg-red-600 text-white font-mono text-sm px-3 py-1.5 rounded-full shadow-lg animate-pulse tracking-wide">
                  ● REC · {secondsLeft}s
                </div>
                <div className="absolute inset-x-0 bottom-0 bg-gradient-to-t from-black/90 to-transparent p-4 text-center">
                  <div className="text-sm font-bold">Rotate slowly in a full circle</div>
                  <div className="text-xs text-slate-300 mt-1">Show every wall, ceiling, floor, behind the chair</div>
                </div>
              </>
            )}
          </div>
          {phase === "armed" && (
            <button
              onClick={startRecording}
              className="bg-red-600 text-white font-bold py-4 text-base tracking-wide active:bg-red-700"
              data-testid="start-scan-btn"
            >
              ● Start 360° Scan (10 seconds)
            </button>
          )}
        </div>
      )}

      {phase === "uploading" && (
        <div className="flex-1 flex items-center justify-center p-6 text-center">
          <div className="w-full max-w-xs">
            <div className="text-slate-200 text-lg">Uploading video…</div>
            <div className="mt-4 h-2 w-full bg-white/10 rounded-sm overflow-hidden" data-testid="env-scan-upload-progress">
              <div
                className="h-full bg-emerald-400 transition-all duration-300"
                style={{ width: `${uploadPct}%` }}
              />
            </div>
            <div className="mt-2 font-mono text-xs text-emerald-300">{uploadPct}%</div>
            <div className="text-xs text-slate-400 mt-3 font-mono">Do not close this page</div>
          </div>
        </div>
      )}
    </div>
  );
}
