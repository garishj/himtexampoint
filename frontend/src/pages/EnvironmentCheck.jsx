import { useEffect, useRef, useState } from "react";
import { useParams, useNavigate } from "react-router-dom";
import { studentApi } from "../lib/api";
import { getCamMicStream, stopAllTracks } from "../lib/media";
import { Button } from "../components/ui/button";
import { Logo, Overline } from "../components/himt/Primitives";
import { toast } from "sonner";
import { Camera, IdCard, Rotate3D, CheckCircle2, ArrowRight, Upload } from "lucide-react";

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
  const [envCaptured, setEnvCaptured] = useState({});
  const videoRef = useRef(null);
  const canvasRef = useRef(null);
  const api = studentApi(token);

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
      setStream(s);
      if (videoRef.current) { videoRef.current.srcObject = s; videoRef.current.play(); }
      setCamOk(true);
      toast.success("Camera & microphone enabled.");
    } catch (e) {
      toast.error("Permission denied for camera/mic.");
    }
  };

  const snapshot = () => {
    if (!videoRef.current || !canvasRef.current) return null;
    const v = videoRef.current;
    const c = canvasRef.current;
    c.width = v.videoWidth || 640;
    c.height = v.videoHeight || 480;
    c.getContext("2d").drawImage(v, 0, 0, c.width, c.height);
    return new Promise((resolve) => c.toBlob(resolve, "image/jpeg", 0.85));
  };

  const uploadIdCard = async (file) => {
    if (!attempt) return;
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
      toast.error("ID upload failed", { id: "ocr" });
    }
  };

  const captureEnv = async (direction) => {
    const blob = await snapshot();
    if (!blob) return toast.error("Camera not ready");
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

  const allEnvDone = !requireEnvScan || DIRECTIONS.every((d) => envCaptured[d]);
  const idOk = !requireId || idUploaded;
  const canProceed = camOk && idOk && allEnvDone;

  const proceed = () => {
    stopAllTracks(stream);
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
              <video ref={videoRef} muted playsInline className="w-full h-full object-cover" />
            </div>
            <canvas ref={canvasRef} className="hidden" />
            {!camOk ? (
              <Button onClick={enableCam} className="w-full mt-4 bg-[#0A2540] text-white rounded-sm" data-testid="enable-cam-btn">
                <Camera size={16} className="mr-2" /> Enable Camera
              </Button>
            ) : (
              <div className="mt-4 flex items-center gap-2 text-sm text-green-700 font-bold">
                <CheckCircle2 size={16} /> Camera & mic active
              </div>
            )}
          </Step>

          {/* ID Card — gated by pc.id_ocr */}
          {requireId && (
            <Step
              number="02"
              icon={IdCard}
              title="Upload student ID card"
              done={idUploaded}
              testid="step-id"
              disabled={!camOk}
            >
            <div className="bg-slate-50 border border-dashed border-slate-300 rounded-sm p-6 text-center">
              {idOCR ? (
                <div className="text-sm">
                  <div className={`font-bold ${idOCR.verified ? "text-green-700" : "text-red-700"}`}>
                    {idOCR.verified ? "Identity verified ✓" : "Identity NOT verified ✕"}
                  </div>
                  <div className="text-slate-600 mt-2 font-mono text-xs" data-testid="id-ocr-details">
                    Detected name: {idOCR.name || "—"}<br />
                    ID #: {idOCR.id_number || "—"}<br />
                    Expected: {idOCR.expected_name || "—"}<br />
                    Match: <span className={idOCR.verified ? "text-green-700 font-bold" : "text-red-700 font-bold"}>
                      {Math.round((idOCR.match_ratio || 0) * 100)}%
                    </span> (need ≥ 75%)
                  </div>
                  {!idOCR.verified && (
                    <div className="mt-3 text-xs text-red-700 bg-red-50 border border-red-200 rounded-sm p-2">
                      The name on your ID does not match the assigned student ({idOCR.expected_name}). Please hold the correct ID clearly in front of the camera and re-upload. The test cannot start until this matches.
                    </div>
                  )}
                </div>
              ) : (
                <>
                  <Upload size={32} className="mx-auto text-slate-400" />
                  <p className="text-sm text-slate-600 mt-2">Hold your college/ID card clearly in front of the camera and upload a photo.</p>
                  <p className="text-[10px] text-slate-500 mt-1 font-mono">The name on the ID must match your assigned name (≥ 75%).</p>
                </>
              )}
              <label className="block mt-3">
                <input
                  type="file" accept="image/*" capture="environment"
                  className="hidden" disabled={!camOk}
                  onChange={(e) => e.target.files[0] && uploadIdCard(e.target.files[0])}
                  data-testid="id-upload-input"
                />
                <span className="inline-block cursor-pointer px-4 py-2 bg-[#2563EB] text-white rounded-sm text-sm font-bold">
                  {idOCR ? "Re-upload ID" : "Choose Image"}
                </span>
              </label>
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
            <p className="text-sm text-slate-600">Capture four directions so we can verify your surroundings.</p>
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
