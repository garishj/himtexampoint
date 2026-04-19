import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { studentApi } from "../lib/api";
import { Logo, Overline } from "../components/himt/Primitives";
import { CheckCircle2, Anchor, Loader2 } from "lucide-react";

export default function TestComplete() {
  const { token } = useParams();
  const [status, setStatus] = useState("grading");
  const [attemptId, setAttemptId] = useState(null);

  useEffect(() => {
    let alive = true;
    let iv;
    (async () => {
      try {
        const api = studentApi(token);
        const { data: info } = await api.post("/student/verify", { token });
        if (!alive) return;
        setAttemptId(info.attempt_id);
        const poll = async () => {
          try {
            const { data } = await api.get(`/student/attempt/${info.attempt_id}/status`);
            if (!alive) return;
            setStatus(data.status);
            if (data.status === "submitted" || data.status === "graded") clearInterval(iv);
          } catch (e) {}
        };
        await poll();
        iv = setInterval(poll, 4000);
      } catch (e) {}
    })();
    return () => { alive = false; if (iv) clearInterval(iv); };
  }, [token]);

  const done = status === "submitted" || status === "graded";

  return (
    <div className="min-h-screen bg-white grid place-items-center px-6" data-testid="test-complete-root">
      <div className="max-w-xl w-full text-center">
        <Logo className="justify-center inline-flex" />

        <div className={`mt-14 mx-auto h-20 w-20 rounded-sm grid place-items-center ${done ? "bg-green-600" : "bg-[#0A2540]"} text-white`}>
          {done ? <CheckCircle2 size={40} /> : <Loader2 size={40} className="animate-spin" />}
        </div>
        <Overline className="mt-6">
          {done ? "AI evaluation complete" : "Your responses are being evaluated"}
        </Overline>
        <h1 className="font-display font-black tracking-tighter text-[#0A2540] text-4xl sm:text-5xl mt-3">
          {done ? "All done." : "Hang tight…"}
        </h1>
        <p className="text-slate-600 mt-3">
          {done
            ? "Our AI has transcribed and scored your answers. A human evaluator will finalize your score shortly."
            : "Our AI is transcribing and grading your answers. You may close this window — your results are saved."}
        </p>

        <div className="mt-10 grid grid-cols-3 gap-3">
          <Stat num="01" label="AI Transcription" active={status !== "loading"} />
          <Stat num="02" label="AI Grading" active={done} />
          <Stat num="03" label="Human Review" active={status === "graded"} />
        </div>

        <div className="mt-14 flex items-center justify-center gap-2 text-xs tracking-[0.25em] uppercase font-bold text-slate-500 font-mono">
          <Anchor size={14} /> HIMT · Secure Oral Assessment
        </div>

        {attemptId && (
          <div className="mt-6 text-[10px] tracking-[0.2em] uppercase text-slate-400 font-mono" data-testid="attempt-id-display">
            Attempt · {attemptId.slice(0, 8)}
          </div>
        )}
      </div>
    </div>
  );
}

function Stat({ num, label, active }) {
  return (
    <div className={`border rounded-sm p-4 ${active ? "border-[#0A2540] bg-slate-50" : "border-slate-200"}`}>
      <div className={`font-mono font-black text-2xl ${active ? "text-[#0A2540]" : "text-slate-400"}`}>{num}</div>
      <div className="text-xs text-slate-600 mt-1">{label}</div>
    </div>
  );
}
