import { useEffect, useRef, useState, useCallback } from "react";
import { useParams, useNavigate } from "react-router-dom";
import { studentApi } from "../lib/api";
import { getCamMicStream, getScreenStream, pickMime, ChunkedRecorder, VAD, stopAllTracks } from "../lib/media";
import { Button } from "../components/ui/button";
import { Progress } from "../components/ui/progress";
import { Logo, Overline, RecordingDot, VoiceWave } from "../components/himt/Primitives";
import { toast } from "sonner";
import { Mic, Monitor, AlertTriangle, SkipForward, CheckCircle2 } from "lucide-react";

export default function LiveTest() {
  const { token } = useParams();
  const nav = useNavigate();
  const api = studentApi(token);
  const [attempt, setAttempt] = useState(null);
  const [questions, setQuestions] = useState([]);
  const [test, setTest] = useState(null);
  const [qIndex, setQIndex] = useState(0);
  const [phase, setPhase] = useState("loading"); // loading|ready|listening|recording|saving|done
  const [ttrLeft, setTtrLeft] = useState(5);
  const [answerLeft, setAnswerLeft] = useState(30);
  const [vadActive, setVadActive] = useState(false);
  const [vadLevel, setVadLevel] = useState(0);
  const [flags, setFlags] = useState([]);
  const [submitting, setSubmitting] = useState(false);

  const camVideoRef = useRef(null);
  const camStreamRef = useRef(null);
  const screenStreamRef = useRef(null);
  const webcamRecorderRef = useRef(null);
  const screenRecorderRef = useRef(null);
  const answerRecorderRef = useRef(null);
  const vadRef = useRef(null);
  const ttrTimerRef = useRef(null);
  const ansTimerRef = useRef(null);
  const answerStartRef = useRef(0);
  const currentAnswerRecorderStreamRef = useRef(null);

  // Load attempt
  useEffect(() => {
    (async () => {
      try {
        // We need attempt id. attempt start was called in EnvCheck but let's verify again.
        const { data: info } = await api.post("/student/verify", { token });
        if (!info.attempt_id) {
          const { data: started } = await api.post("/student/attempt/start");
          const { data } = await api.get(`/student/attempt/${started.id}`);
          setAttempt(data); setTest(data.test); setQuestions(data.questions);
        } else {
          const { data } = await api.get(`/student/attempt/${info.attempt_id}`);
          setAttempt(data); setTest(data.test); setQuestions(data.questions);
        }
        setPhase("ready");
      } catch (e) {
        toast.error("Failed to load test");
      }
    })();
    // eslint-disable-next-line
  }, [token]);

  const logEvent = useCallback(async (type, severity, details) => {
    setFlags((p) => [...p, { type, severity, details, timestamp: new Date().toISOString() }]);
    try {
      if (attempt) {
        await studentApi(token).post(`/student/attempt/${attempt.id}/proctoring-event`, { type, severity, details });
      }
    } catch (e) {}
  }, [attempt, token]);

  // Lockdown: fullscreen, visibility, blur listeners
  useEffect(() => {
    const onVisibility = () => {
      if (document.hidden) logEvent("tab_switch", "high", "Tab hidden");
    };
    const onBlur = () => logEvent("window_blur", "medium", "Window blurred");
    const onContext = (e) => e.preventDefault();
    document.addEventListener("visibilitychange", onVisibility);
    window.addEventListener("blur", onBlur);
    window.addEventListener("contextmenu", onContext);
    const onFsChange = () => { if (!document.fullscreenElement) logEvent("fullscreen_exit", "high", "Exited fullscreen"); };
    document.addEventListener("fullscreenchange", onFsChange);
    return () => {
      document.removeEventListener("visibilitychange", onVisibility);
      window.removeEventListener("blur", onBlur);
      window.removeEventListener("contextmenu", onContext);
      document.removeEventListener("fullscreenchange", onFsChange);
    };
  }, [logEvent]);

  const startCapturing = async () => {
    try {
      const cam = await getCamMicStream();
      camStreamRef.current = cam;
      if (camVideoRef.current) { camVideoRef.current.srcObject = cam; camVideoRef.current.play(); }

      // Virtual camera heuristic
      const vt = cam.getVideoTracks()[0];
      const lbl = (vt?.label || "").toLowerCase();
      if (lbl.includes("virtual") || lbl.includes("obs") || lbl.includes("snap")) {
        logEvent("virtual_camera", "high", `Suspicious device: ${vt.label}`);
      }

      const scr = await getScreenStream();
      screenStreamRef.current = scr;
      scr.getVideoTracks()[0].onended = () => logEvent("fullscreen_exit", "high", "Screen share stopped");

      // Start main recorders (continuous)
      const camRec = new ChunkedRecorder(cam, pickMime(true));
      camRec.start();
      webcamRecorderRef.current = camRec;
      const scrRec = new ChunkedRecorder(scr, pickMime(true));
      scrRec.start();
      screenRecorderRef.current = scrRec;

      // Try fullscreen
      try { await document.documentElement.requestFullscreen(); } catch (e) {}

      setPhase("listening");
      startQuestion(0);
    } catch (e) {
      toast.error("Camera or screen permission denied — cannot start test.");
    }
  };

  const startQuestion = (idx) => {
    if (idx >= questions.length) return finalize();
    setQIndex(idx);
    setPhase("listening");
    setTtrLeft(test.ttr_seconds);
    setAnswerLeft(test.answer_duration_seconds);
    setVadActive(false);

    // Heartbeat to admin live monitor
    if (attempt) {
      studentApi(token).post(`/student/attempt/${attempt.id}/heartbeat`, { current_question_index: idx }).catch(() => {});
    }

    // VAD
    const audioOnly = new MediaStream(camStreamRef.current.getAudioTracks());
    const vad = new VAD(audioOnly, {
      threshold: 0.025,
      onActive: () => {
        if (phaseRef.current === "listening") beginRecordingAnswer();
      },
    });
    vad.start();
    vadRef.current = vad;

    // Level poller (UI)
    const lvlTick = setInterval(() => {
      if (vadRef.current) {
        setVadLevel(vadRef.current.level || 0);
        setVadActive(vadRef.current.active || false);
      }
    }, 120);

    // TTR countdown
    let left = test.ttr_seconds;
    ttrTimerRef.current = setInterval(() => {
      left -= 1;
      setTtrLeft(left);
      // Check if VAD triggered
      if (vadRef.current?.active && phaseRef.current === "listening") {
        clearInterval(ttrTimerRef.current);
        clearInterval(lvlTick);
        beginRecordingAnswer();
        return;
      }
      if (left <= 0) {
        clearInterval(ttrTimerRef.current);
        clearInterval(lvlTick);
        skipQuestion("No voice detected within TTR");
      }
    }, 1000);
  };

  // Keep phase in ref for handlers inside closures
  const phaseRef = useRef(phase);
  useEffect(() => { phaseRef.current = phase; }, [phase]);

  const beginRecordingAnswer = () => {
    if (phaseRef.current !== "listening") return;
    clearInterval(ttrTimerRef.current);
    setPhase("recording");

    // New recorder for answer audio only
    const audioOnly = new MediaStream(camStreamRef.current.getAudioTracks());
    currentAnswerRecorderStreamRef.current = audioOnly;
    const rec = new ChunkedRecorder(audioOnly, pickMime(false));
    rec.start();
    answerRecorderRef.current = rec;
    answerStartRef.current = Date.now();

    // Answer countdown
    let left = test.answer_duration_seconds;
    setAnswerLeft(left);
    ansTimerRef.current = setInterval(() => {
      left -= 1;
      setAnswerLeft(left);
      if (left <= 0) {
        clearInterval(ansTimerRef.current);
        finishAnswer(false);
      }
    }, 1000);
  };

  const finishAnswer = async (skipped = false) => {
    clearInterval(ansTimerRef.current);
    clearInterval(ttrTimerRef.current);
    vadRef.current?.stop();

    setPhase("saving");
    const question = questions[qIndex];
    const duration = (Date.now() - (answerStartRef.current || Date.now())) / 1000;

    let blob = null;
    if (answerRecorderRef.current) {
      blob = await answerRecorderRef.current.stop();
      answerRecorderRef.current = null;
    }

    try {
      const fd = new FormData();
      fd.append("question_id", question.id);
      fd.append("skipped", String(skipped));
      fd.append("duration_seconds", String(duration));
      if (!skipped && blob) {
        fd.append("file", new File([blob], "answer.webm", { type: blob.type || "audio/webm" }));
      }
      await api.post(`/student/attempt/${attempt.id}/answer`, fd);
    } catch (e) {
      toast.error("Failed to save answer (continuing)");
    }

    // Next question
    const next = qIndex + 1;
    if (next >= questions.length) finalize();
    else startQuestion(next);
  };

  const skipQuestion = (reason) => {
    logEvent("gaze_away", "low", reason || "skipped");
    finishAnswer(true);
  };

  const finalize = async () => {
    setSubmitting(true);
    setPhase("saving");
    try {
      // Stop main recorders
      if (webcamRecorderRef.current) {
        const webcamBlob = await webcamRecorderRef.current.stop();
        if (webcamBlob && webcamBlob.size > 0) {
          const fd = new FormData();
          fd.append("kind", "webcam");
          fd.append("file", new File([webcamBlob], "webcam.webm", { type: webcamBlob.type || "video/webm" }));
          await api.post(`/student/attempt/${attempt.id}/recording`, fd);
        }
      }
      if (screenRecorderRef.current) {
        const screenBlob = await screenRecorderRef.current.stop();
        if (screenBlob && screenBlob.size > 0) {
          const fd = new FormData();
          fd.append("kind", "screen");
          fd.append("file", new File([screenBlob], "screen.webm", { type: screenBlob.type || "video/webm" }));
          await api.post(`/student/attempt/${attempt.id}/recording`, fd);
        }
      }
      await api.post(`/student/attempt/${attempt.id}/submit`);
      setPhase("done");

      stopAllTracks(camStreamRef.current);
      stopAllTracks(screenStreamRef.current);
      if (document.fullscreenElement) { try { document.exitFullscreen(); } catch (e) {} }
      nav(`/exam/${token}/complete`);
    } catch (e) {
      toast.error("Submission failed — please contact admin.");
    } finally { setSubmitting(false); }
  };

  if (phase === "loading" || !test) {
    return <div className="min-h-screen grid place-items-center text-slate-500">Preparing your test…</div>;
  }

  if (phase === "ready") {
    return (
      <div className="min-h-screen bg-white grid place-items-center px-6">
        <div className="max-w-xl w-full text-center">
          <Logo className="justify-center inline-flex" />
          <h1 className="font-display font-black tracking-tighter text-[#0A2540] text-4xl mt-10">
            You're about to enter the exam.
          </h1>
          <p className="text-slate-600 mt-3">
            Clicking Start will enable full-screen lockdown, webcam, microphone and screen sharing.
            Please grant all permissions when prompted.
          </p>
          <Button
            onClick={startCapturing}
            className="mt-8 bg-[#0A2540] text-white rounded-sm px-10 py-6 text-base font-bold"
            data-testid="start-capture-btn"
          >
            <Mic size={18} className="mr-2" /> Start Examination
          </Button>
          <div className="mt-4 text-xs text-slate-500 font-mono">
            A browser prompt will ask you to share your entire screen.
          </div>
        </div>
      </div>
    );
  }

  const question = questions[qIndex];
  const progress = ((qIndex) / questions.length) * 100;

  return (
    <div className="min-h-screen bg-white select-none" style={{ userSelect: "none" }} data-testid="live-test-root">
      {/* Fixed header */}
      <header className="fixed top-0 inset-x-0 z-30 bg-white/95 backdrop-blur border-b border-slate-200">
        <div className="max-w-[1400px] mx-auto px-6 h-14 flex items-center justify-between">
          <div className="flex items-center gap-6">
            <Logo />
            <Overline>Live Examination</Overline>
          </div>
          <div className="flex items-center gap-5">
            <RecordingDot />
            <div className="flex items-center gap-2 text-xs font-mono text-slate-500">
              <Monitor size={14} /> Screen
            </div>
            <div className="flex items-center gap-2 text-xs font-mono text-slate-500">
              <Mic size={14} /> Mic
            </div>
            <div className="text-xs font-mono text-slate-500">
              Q {qIndex + 1}/{questions.length}
            </div>
          </div>
        </div>
        <Progress value={progress} className="h-0.5 rounded-none" />
      </header>

      {/* Mini webcam preview */}
      <div className="fixed top-20 right-6 z-30 w-44 h-28 bg-black rounded-sm border border-slate-200 overflow-hidden shadow-lg">
        <video ref={camVideoRef} muted playsInline className="w-full h-full object-cover" />
        <div className="absolute top-1 left-1">
          <span className="h-2 w-2 rounded-full bg-red-500 recording-pulse inline-block" />
        </div>
      </div>

      {/* Main stage */}
      <main className="pt-28 pb-32 max-w-5xl mx-auto px-6 lg:px-10">
        <Overline className="text-center">
          Question {String(qIndex + 1).padStart(2, "0")} of {String(questions.length).padStart(2, "0")}
        </Overline>
        <h1 className="font-display font-bold tracking-tight text-[#0A2540] text-3xl sm:text-4xl lg:text-5xl mt-6 text-center leading-tight" data-testid="current-question">
          {question?.text}
        </h1>

        {/* State-specific content */}
        <div className="mt-20 flex flex-col items-center">
          {phase === "listening" && (
            <>
              <Overline className={ttrLeft <= 2 ? "text-red-600" : ""}>Start speaking within</Overline>
              <div className={`font-mono font-black text-8xl mt-3 tracking-tighter ${ttrLeft <= 2 ? "timer-critical" : "text-[#0A2540]"}`} data-testid="ttr-countdown">
                {String(ttrLeft).padStart(2, "0")}
              </div>
              <div className="text-sm text-slate-500 mt-2 font-mono">seconds</div>
              <div className="mt-10">
                <VoiceWave active={vadActive} level={vadLevel} />
              </div>
            </>
          )}
          {phase === "recording" && (
            <>
              <Overline className="text-red-600">Recording your answer</Overline>
              <div className={`font-mono font-black text-8xl mt-3 tracking-tighter ${answerLeft <= 5 ? "timer-critical" : "text-[#0A2540]"}`} data-testid="answer-countdown">
                {String(Math.max(0, answerLeft)).padStart(2, "0")}
              </div>
              <div className="text-sm text-slate-500 mt-2 font-mono">seconds remaining</div>
              <div className="mt-8">
                <VoiceWave active={vadActive} level={vadLevel} />
              </div>
              <Button
                onClick={() => finishAnswer(false)}
                variant="outline"
                className="mt-10 rounded-sm border-[#0A2540] text-[#0A2540]"
                data-testid="finish-answer-btn"
              >
                <CheckCircle2 size={14} className="mr-1" /> Finish Answer
              </Button>
              <Button
                variant="ghost"
                onClick={() => skipQuestion("Skipped by candidate")}
                className="mt-2 text-slate-500"
                data-testid="skip-answer-btn"
              >
                <SkipForward size={14} className="mr-1" /> Skip question
              </Button>
            </>
          )}
          {phase === "saving" && (
            <div className="text-center">
              <div className="font-mono text-slate-500 animate-pulse">Saving & transcribing…</div>
            </div>
          )}
          {phase === "done" && (
            <div className="text-center">
              <CheckCircle2 size={48} className="text-green-600 mx-auto" />
              <div className="font-display font-bold text-[#0A2540] text-2xl mt-4">Submitted successfully</div>
            </div>
          )}
        </div>
      </main>

      {/* Flags footer */}
      {flags.length > 0 && (
        <footer className="fixed bottom-0 inset-x-0 bg-red-50 border-t border-red-200 z-20">
          <div className="max-w-[1400px] mx-auto px-6 py-2 flex items-center gap-3 text-xs">
            <AlertTriangle size={14} className="text-red-600" />
            <span className="font-mono font-bold text-red-700">{flags.length} proctoring flag(s)</span>
            <span className="text-red-600 truncate font-mono">Latest: {flags[flags.length - 1]?.type} — {flags[flags.length - 1]?.details}</span>
          </div>
        </footer>
      )}
    </div>
  );
}
