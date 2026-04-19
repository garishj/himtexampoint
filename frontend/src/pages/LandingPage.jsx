import { Link } from "react-router-dom";
import { Button } from "../components/ui/button";
import { Logo, Overline } from "../components/himt/Primitives";
import { Anchor, Eye, Mic, ShieldCheck, ScanLine, Waves } from "lucide-react";

const FeatureRow = ({ icon: Icon, title, desc }) => (
  <div className="flex items-start gap-4 py-6 border-t border-slate-200">
    <div className="h-10 w-10 bg-[#0A2540] text-white flex items-center justify-center rounded-sm shrink-0">
      <Icon size={18} />
    </div>
    <div>
      <h3 className="font-display font-bold text-lg text-[#0A2540] tracking-tight">{title}</h3>
      <p className="text-slate-600 text-sm leading-relaxed mt-1">{desc}</p>
    </div>
  </div>
);

export default function LandingPage() {
  return (
    <div className="min-h-screen bg-white">
      {/* Top bar */}
      <nav className="border-b border-slate-200 bg-white/90 backdrop-blur sticky top-0 z-40">
        <div className="max-w-7xl mx-auto px-6 lg:px-10 h-16 flex items-center justify-between">
          <Logo />
          <div className="flex items-center gap-3">
            <Link to="/admin/login">
              <Button variant="ghost" data-testid="landing-admin-login-btn" className="rounded-sm text-[#0A2540] hover:bg-slate-100">
                Admin Login
              </Button>
            </Link>
            <a href="#features">
              <Button className="bg-[#0A2540] hover:bg-[#0A2540]/90 text-white rounded-sm" data-testid="landing-learn-more-btn">
                Learn More
              </Button>
            </a>
          </div>
        </div>
      </nav>

      {/* Hero */}
      <section className="relative overflow-hidden">
        <div className="absolute inset-0 grid-pattern opacity-60" aria-hidden="true" />
        <div className="relative max-w-7xl mx-auto px-6 lg:px-10 py-20 lg:py-28 grid lg:grid-cols-12 gap-12 items-center">
          <div className="lg:col-span-7">
            <Overline>BSM / DNS Sponsorship Screening</Overline>
            <h1 className="font-display font-black tracking-tighter text-[#0A2540] text-5xl sm:text-6xl lg:text-7xl leading-[0.95] mt-4">
              Oral assessment,<br />
              <span className="text-[#2563EB]">re-imagined for maritime.</span>
            </h1>
            <p className="mt-6 text-slate-600 text-lg max-w-2xl leading-relaxed">
              A secure, AI-proctored voice-response examination platform. Candidates speak their answers —
              HIMT captures, transcribes, and grades them with GPT + Whisper, under strict
              proctoring safeguards.
            </p>
            <div className="flex flex-wrap gap-3 mt-8">
              <Link to="/admin/login">
                <Button size="lg" className="bg-[#0A2540] hover:bg-[#0A2540]/90 text-white rounded-sm px-8" data-testid="hero-admin-cta">
                  Admin Console
                </Button>
              </Link>
              <a href="#features">
                <Button size="lg" variant="outline" className="rounded-sm border-[#0A2540] text-[#0A2540] px-8" data-testid="hero-features-cta">
                  How It Works
                </Button>
              </a>
            </div>
            <div className="mt-10 flex items-center gap-6 text-xs tracking-[0.25em] uppercase text-slate-500 font-bold font-mono">
              <span>01 · Whisper STT</span>
              <span>02 · GPT Grading</span>
              <span>03 · 360° Proctoring</span>
            </div>
          </div>

          <div className="lg:col-span-5">
            <div className="relative border border-slate-200 rounded-sm overflow-hidden bg-slate-50">
              <img
                src="https://images.pexels.com/photos/9159001/pexels-photo-9159001.jpeg?auto=compress&cs=tinysrgb&dpr=2&h=650&w=940"
                alt="Candidate taking oral examination"
                className="w-full h-[420px] object-cover"
              />
              <div className="absolute top-4 left-4 bg-white/95 px-3 py-2 rounded-sm border border-slate-200 flex items-center gap-2">
                <span className="h-2 w-2 bg-red-500 rounded-full recording-pulse" />
                <span className="text-[10px] tracking-[0.25em] font-bold text-[#0A2540] font-mono">LIVE · REC</span>
              </div>
              <div className="absolute bottom-4 left-4 right-4 bg-[#0A2540] text-white p-4 rounded-sm">
                <div className="text-[10px] tracking-[0.25em] uppercase text-white/70 font-bold font-mono">Question 01 / 05</div>
                <div className="font-display font-bold text-lg mt-1 tracking-tight">Explain the function of ballast tanks on a cargo vessel.</div>
                <div className="font-mono text-xs mt-2 text-white/70">⏱ 00:04 to begin speaking</div>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Features */}
      <section id="features" className="border-t border-slate-200 bg-[#F8FAFC]">
        <div className="max-w-7xl mx-auto px-6 lg:px-10 py-20">
          <Overline>Capabilities</Overline>
          <h2 className="font-display font-black tracking-tighter text-[#0A2540] text-4xl sm:text-5xl mt-3 max-w-3xl">
            Built for exam integrity in maritime training.
          </h2>

          <div className="grid md:grid-cols-2 gap-x-12 mt-10">
            <FeatureRow icon={Mic} title="Real-time Voice Response (RVR)" desc="Students speak answers. The 5-second rule auto-skips silence so candidates cannot use phones to look up answers." />
            <FeatureRow icon={Eye} title="Gaze & Focus Detection" desc="Flags when the candidate's eyes leave the screen or the browser loses focus, indicating potential misconduct." />
            <FeatureRow icon={ScanLine} title="ID Card OCR Verification" desc="GPT-4o Vision extracts name and ID number from the uploaded card and cross-verifies against the invited candidate." />
            <FeatureRow icon={ShieldCheck} title="360° Environment Scan" desc="Pre-test hand-off to mobile via QR for a live room scan in four directions, uploaded alongside the attempt." />
            <FeatureRow icon={Waves} title="Audio Fingerprinting" desc="Detects secondary voices, whispers, or playback that may be feeding the candidate answers in the background." />
            <FeatureRow icon={Anchor} title="Hybrid AI + Human Grading" desc="Whisper transcribes, GPT scores, human evaluators verify. Final = (AI × 0.4) + (Human × 0.6)." />
          </div>
        </div>
      </section>

      {/* Footer */}
      <footer className="border-t border-slate-200 bg-white py-10">
        <div className="max-w-7xl mx-auto px-6 lg:px-10 flex flex-col sm:flex-row items-center justify-between gap-4">
          <Logo />
          <div className="text-xs tracking-[0.25em] uppercase font-bold text-slate-500 font-mono">
            Project HIMT · Secure Oral Assessment · © {new Date().getFullYear()}
          </div>
        </div>
      </footer>
    </div>
  );
}
