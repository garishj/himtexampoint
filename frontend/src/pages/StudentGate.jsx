import { useEffect, useState } from "react";
import { useParams, useNavigate } from "react-router-dom";
import { api } from "../lib/api";
import { Button } from "../components/ui/button";
import { Logo, Overline } from "../components/himt/Primitives";
import { fmtIST } from "../lib/time";
import { toast } from "sonner";
import { ShieldCheck, Anchor, AlertTriangle } from "lucide-react";

export default function StudentGate() {
  const { token } = useParams();
  const nav = useNavigate();
  const [info, setInfo] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    (async () => {
      try {
        const { data } = await api.post("/student/verify", { token });
        setInfo(data);
        localStorage.setItem("himt_student_token", token);
      } catch (e) {
        setError(e?.response?.data?.detail || "Invalid or expired test link.");
      }
    })();
  }, [token]);

  const begin = () => {
    if (info?.schedule && !info.schedule.is_open) {
      if (info.schedule.not_yet) {
        toast.error("This test is not open yet. Please check the scheduled start time.");
      } else if (info.schedule.expired) {
        toast.error("This test has closed.");
      }
      return;
    }
    if (info.attempt_status === "in_progress") {
      nav(`/exam/${token}/live`);
    } else if (info.attempt_status === "submitted" || info.attempt_status === "graded") {
      nav(`/exam/${token}/complete`);
    } else {
      nav(`/exam/${token}/env`);
    }
  };

  if (error) {
    return (
      <div className="min-h-screen grid place-items-center bg-white p-6">
        <div className="max-w-md text-center border border-red-200 bg-red-50 rounded-sm p-8">
          <AlertTriangle size={40} className="mx-auto text-red-600" />
          <h1 className="font-display font-bold tracking-tight text-2xl text-[#0A2540] mt-4">Access Denied</h1>
          <p className="text-sm text-slate-600 mt-2">{error}</p>
        </div>
      </div>
    );
  }

  if (!info) return <div className="min-h-screen grid place-items-center text-slate-500">Verifying invitation…</div>;

  return (
    <div className="min-h-screen bg-white">
      <header className="border-b border-slate-200">
        <div className="max-w-7xl mx-auto px-6 lg:px-10 h-16 flex items-center"><Logo /></div>
      </header>

      <main className="max-w-5xl mx-auto px-6 lg:px-10 py-16">
        <Overline>Welcome, candidate</Overline>
        <h1 className="font-sans font-semibold tracking-tight text-[#0A2540] text-4xl sm:text-5xl mt-3" data-testid="student-name-heading">
          {info.student_name}
        </h1>
        <p className="text-slate-600 mt-3 text-lg">
          You have been invited to attempt <b>{info.test.title}</b>. Please read the rules carefully before you begin.
        </p>

        <div className="mt-10 grid md:grid-cols-2 gap-6">
          <div className="border border-slate-200 rounded-sm p-6">
            <Overline>Test overview</Overline>
            <ul className="mt-4 space-y-3 text-sm text-slate-700">
              <li className="flex justify-between"><span>Questions</span><span className="font-mono font-bold">{info.test.question_count}</span></li>
              <li className="flex justify-between"><span>Seconds to start speaking</span><span className="font-mono font-bold">{info.test.ttr_seconds}s</span></li>
              <li className="flex justify-between"><span>Max answer duration</span><span className="font-mono font-bold">{info.test.answer_duration_seconds}s</span></li>
              <li className="flex justify-between"><span>Total duration</span><span className="font-mono font-bold">{info.test.total_duration_minutes} min</span></li>
            </ul>
          </div>
          <div className="border border-slate-200 rounded-sm p-6 bg-slate-50">
            <Overline>Rules of examination</Overline>
            <ul className="mt-4 space-y-3 text-sm text-slate-700 list-disc list-inside">
              <li>You must begin speaking within <b>{info.test.ttr_seconds} seconds</b>, or the question will auto-skip.</li>
              <li>Your webcam, microphone and screen will be <b>recorded</b> throughout.</li>
              <li>Do not switch tabs or leave the browser — this will be flagged.</li>
              <li>Do not allow any other voice in the room while answering.</li>
            </ul>
          </div>
        </div>

        <div className="mt-10 flex items-center justify-between p-6 bg-[#0A2540] rounded-sm text-white">
          <div className="flex items-center gap-4">
            <Anchor size={26} />
            <div>
              <div className="font-display font-black text-xl tracking-tight">
                {info.schedule?.not_yet ? "Not yet open" : info.schedule?.expired ? "Test closed" : "Ready?"}
              </div>
              <div className="text-sm text-white/70">
                {info.schedule?.not_yet
                  ? `Opens ${info.test.scheduled_start ? fmtIST(info.test.scheduled_start) : "soon"}`
                  : info.schedule?.expired
                  ? `Closed ${info.test.scheduled_end ? fmtIST(info.test.scheduled_end) : ""}`
                  : "Next: Pre-test environment & identity check."}
              </div>
            </div>
          </div>
          <Button
            onClick={begin}
            disabled={info.schedule && !info.schedule.is_open}
            className="bg-white text-[#0A2540] hover:bg-white/90 rounded-sm px-8 py-6 text-base font-bold disabled:opacity-50"
            data-testid="begin-exam-btn"
          >
            <ShieldCheck size={18} className="mr-2" /> Begin Environment Check
          </Button>
        </div>
      </main>
    </div>
  );
}
