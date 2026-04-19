import { useParams } from "react-router-dom";
import { Logo, Overline } from "../components/himt/Primitives";
import { CheckCircle2, Anchor } from "lucide-react";

export default function TestComplete() {
  const { token } = useParams();
  return (
    <div className="min-h-screen bg-white grid place-items-center px-6" data-testid="test-complete-root">
      <div className="max-w-xl w-full text-center">
        <Logo className="justify-center inline-flex" />

        <div className="mt-14 mx-auto h-20 w-20 rounded-sm bg-[#0A2540] text-white grid place-items-center">
          <CheckCircle2 size={40} />
        </div>
        <Overline className="mt-6">Examination complete</Overline>
        <h1 className="font-display font-black tracking-tighter text-[#0A2540] text-4xl sm:text-5xl mt-3">
          Your responses are submitted.
        </h1>
        <p className="text-slate-600 mt-3">
          Our AI is transcribing your answers and will run a preliminary grade.
          A human evaluator will finalize your score. You may now close this window.
        </p>

        <div className="mt-10 grid grid-cols-3 gap-3">
          <Stat num="01" label="AI Transcription" />
          <Stat num="02" label="AI Grading" />
          <Stat num="03" label="Human Review" />
        </div>

        <div className="mt-14 flex items-center justify-center gap-2 text-xs tracking-[0.25em] uppercase font-bold text-slate-500 font-mono">
          <Anchor size={14} /> HIMT · Secure Oral Assessment
        </div>
      </div>
    </div>
  );
}

function Stat({ num, label }) {
  return (
    <div className="border border-slate-200 rounded-sm p-4">
      <div className="font-mono font-black text-[#0A2540] text-2xl">{num}</div>
      <div className="text-xs text-slate-600 mt-1">{label}</div>
    </div>
  );
}
