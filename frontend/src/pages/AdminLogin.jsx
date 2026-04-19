import { useState } from "react";
import { useNavigate, Link } from "react-router-dom";
import { api } from "../lib/api";
import { Button } from "../components/ui/button";
import { Input } from "../components/ui/input";
import { Label } from "../components/ui/label";
import { Logo, Overline } from "../components/himt/Primitives";
import { toast } from "sonner";
import { ArrowLeft, Shield } from "lucide-react";

export default function AdminLogin() {
  const navigate = useNavigate();
  const [email, setEmail] = useState("admin@himt.edu");
  const [password, setPassword] = useState("himt12345");
  const [loading, setLoading] = useState(false);

  const onSubmit = async (e) => {
    e.preventDefault();
    setLoading(true);
    try {
      const { data } = await api.post("/admin/login", { email, password });
      localStorage.setItem("himt_admin_token", data.token);
      localStorage.setItem("himt_admin", JSON.stringify(data.admin));
      toast.success("Welcome back, Admin.");
      navigate("/admin");
    } catch (err) {
      toast.error(err?.response?.data?.detail || "Login failed");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen grid lg:grid-cols-2">
      {/* Left */}
      <div className="flex flex-col p-8 lg:p-14">
        <div className="flex items-center justify-between">
          <Logo />
          <Link to="/">
            <Button variant="ghost" size="sm" className="rounded-sm text-slate-600" data-testid="admin-back-btn">
              <ArrowLeft size={14} className="mr-1" /> Back
            </Button>
          </Link>
        </div>

        <div className="flex-1 flex items-center">
          <div className="w-full max-w-md">
            <Overline>Secure Access</Overline>
            <h1 className="font-display font-black tracking-tighter text-[#0A2540] text-4xl sm:text-5xl mt-3">
              Admin Console
            </h1>
            <p className="text-slate-600 mt-3">
              Manage tests, invite candidates, evaluate oral responses, and generate rank sheets.
            </p>

            <form onSubmit={onSubmit} className="mt-8 space-y-5" data-testid="admin-login-form">
              <div className="space-y-2">
                <Label htmlFor="email" className="text-xs tracking-[0.2em] uppercase font-bold text-slate-500">Email</Label>
                <Input
                  id="email"
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  className="rounded-sm border-slate-300 h-11"
                  data-testid="admin-email-input"
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="password" className="text-xs tracking-[0.2em] uppercase font-bold text-slate-500">Password</Label>
                <Input
                  id="password"
                  type="password"
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="rounded-sm border-slate-300 h-11"
                  data-testid="admin-password-input"
                />
              </div>
              <Button
                type="submit"
                disabled={loading}
                className="w-full h-11 bg-[#0A2540] hover:bg-[#0A2540]/90 text-white rounded-sm font-bold tracking-wide"
                data-testid="admin-login-submit-btn"
              >
                {loading ? "Authenticating..." : "Enter Console"}
              </Button>
            </form>

            <div className="mt-6 p-4 border border-slate-200 rounded-sm bg-slate-50 flex items-start gap-3">
              <Shield size={18} className="text-[#0A2540] shrink-0 mt-0.5" />
              <div className="text-xs text-slate-600 leading-relaxed">
                <div className="font-bold text-[#0A2540] mb-1">Demo credentials (pre-filled)</div>
                admin@himt.edu · himt12345
              </div>
            </div>
          </div>
        </div>

        <div className="text-xs tracking-[0.25em] uppercase text-slate-400 font-bold font-mono">
          HIMT · Project Maritime · Evaluator Terminal
        </div>
      </div>

      {/* Right */}
      <div className="hidden lg:block relative bg-[#0A2540]">
        <img
          src="https://images.unsplash.com/photo-1774009561035-d2ed36545884?crop=entropy&cs=srgb&fm=jpg&ixid=M3w3NDQ2NDJ8MHwxfHNlYXJjaHwxfHxtYXJpdGltZSUyMHNoaXAlMjBtaW5pbWFsfGVufDB8fHx8MTc3NjU5ODM5N3ww&ixlib=rb-4.1.0&q=85"
          alt=""
          className="absolute inset-0 w-full h-full object-cover opacity-60"
        />
        <div className="absolute inset-0 bg-gradient-to-tr from-[#0A2540] via-[#0A2540]/60 to-transparent" />
        <div className="relative h-full p-14 flex flex-col justify-end text-white">
          <Overline className="text-white/70">Maritime. Rigorous. Fair.</Overline>
          <div className="font-display font-black tracking-tighter text-5xl mt-3 max-w-md">
            Every candidate. Every answer. Every proctoring flag.
          </div>
          <div className="mt-6 font-mono text-xs tracking-[0.25em] uppercase text-white/60">
            v1.0 · RVR Protocol · Whisper + GPT
          </div>
        </div>
      </div>
    </div>
  );
}
