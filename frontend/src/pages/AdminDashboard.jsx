import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { adminApi, API } from "../lib/api";
import { Button } from "../components/ui/button";
import { Input } from "../components/ui/input";
import { Label } from "../components/ui/label";
import { Textarea } from "../components/ui/textarea";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "../components/ui/tabs";
import {
  Dialog, DialogContent, DialogHeader, DialogTitle, DialogTrigger, DialogFooter,
} from "../components/ui/dialog";
import { Select, SelectTrigger, SelectValue, SelectContent, SelectItem } from "../components/ui/select";
import { Badge } from "../components/ui/badge";
import { Table, TableHeader, TableRow, TableHead, TableBody, TableCell } from "../components/ui/table";
import { Progress } from "../components/ui/progress";
import { Checkbox } from "../components/ui/checkbox";
import { Logo, Overline, StatCard } from "../components/himt/Primitives";
import { fmtIST, fmtISTTime, toISTDatetimeLocal, fromISTDatetimeLocal } from "../lib/time";
import { toast } from "sonner";
import {
  LogOut, Plus, ClipboardList, UsersRound, Trophy,
  Copy, Trash2, Pencil, Mail, Link as LinkIcon, Bot, Upload, Download,
  CheckCircle2, Activity, ListChecks, Library, X, Wifi, WifiOff, Ban, FileSpreadsheet, FileText,
  Cloud, CloudOff, HardDrive,
} from "lucide-react";

const emptyTest = {
  title: "",
  description: "",
  question_count: 5,
  ttr_seconds: 5,
  answer_duration_seconds: 30,
  total_duration_minutes: 30,
  proctoring_enabled: true,
  batches: [],
  scheduled_start: "",
  scheduled_end: "",
  question_selections: [],      // [{bank_id, count}]
  specific_question_ids: [],    // pinned ids
  proctoring_config: {
    id_ocr: true,
    env_scan_360: true,
    webcam_recording: true,
    screen_recording: true,
    tab_switch_detection: true,
    fullscreen_lockdown: true,
    gaze_detection: true,
    virtual_camera_detection: true,
    audio_fingerprinting: true,
  },
};

const PROCTORING_LABELS = {
  id_ocr: "ID Card OCR Verification",
  env_scan_360: "360° Environment Scan",
  webcam_recording: "Webcam Recording",
  screen_recording: "Screen Recording",
  tab_switch_detection: "Tab-switch Detection",
  fullscreen_lockdown: "Fullscreen Lockdown",
  gaze_detection: "Gaze / Focus Detection",
  virtual_camera_detection: "Virtual Camera Detection",
  audio_fingerprinting: "Audio Fingerprinting",
};

const toDatetimeLocal = (iso) => toISTDatetimeLocal(iso);
const fromDatetimeLocal = (local) => fromISTDatetimeLocal(local);

const emptyQuestion = { text: "", key_concepts: [], ideal_answer: "", max_score: 10 };

// ---------- Storage Health Pill ----------
// Polls /admin/health/storage every 30s. Turns amber when uploads have had
// to fall back to local disk — signal to admins that Emergent Object
// Storage is flaking and the exam portal is running on the safety net.
function StorageHealthPill() {
  const [h, setH] = useState(null);
  useEffect(() => {
    let cancelled = false;
    const tick = async () => {
      try {
        const { data } = await adminApi().get("/admin/health/storage");
        if (!cancelled) setH(data);
      } catch (e) { /* silent */ }
    };
    tick();
    const id = setInterval(tick, 30_000);
    return () => { cancelled = true; clearInterval(id); };
  }, []);
  if (!h) return null;
  const degraded = h.status === "degraded";
  const title = degraded
    ? `Object Storage is flaky — ${h.pending_local_files} file(s) saved to local disk. Email support@emergent.sh.`
    : `Object Storage healthy — ${h.cloud_writes} cloud uploads this session.`;
  return (
    <div
      title={title}
      data-testid="storage-health-pill"
      className={[
        "flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px] font-mono border",
        degraded
          ? "bg-amber-50 border-amber-300 text-amber-800"
          : "bg-emerald-50 border-emerald-300 text-emerald-800",
      ].join(" ")}
    >
      {degraded ? <CloudOff size={12} /> : <Cloud size={12} />}
      <span className="uppercase tracking-wider">
        Storage: {degraded ? "Degraded" : "OK"}
      </span>
      {degraded && h.pending_local_files > 0 && (
        <span className="ml-1 bg-amber-200 text-amber-900 px-1.5 rounded-sm">
          {h.pending_local_files}
        </span>
      )}
    </div>
  );
}

// Google Drive connection pill — shows whether an admin has connected their
// Workspace Drive as the durable storage backend. Clicking launches the
// OAuth flow (when disconnected) or shows quota (when connected).
function DrivePill() {
  const [d, setD] = useState(null);
  const [loading, setLoading] = useState(false);
  const fetchStatus = async () => {
    try {
      const { data } = await adminApi().get("/admin/drive/status");
      setD(data);
    } catch (_e) { /* silent */ }
  };
  useEffect(() => {
    fetchStatus();
    const u = new URL(window.location.href);
    if (u.searchParams.get("drive") === "connected") {
      toast.success("Google Drive connected. Uploads will now land there.");
      u.searchParams.delete("drive");
      window.history.replaceState({}, "", u.toString());
    } else if (u.searchParams.get("drive") === "error") {
      const msg = decodeURIComponent(u.searchParams.get("msg") || "unknown");
      toast.error("Drive connection failed: " + msg, { duration: 30_000 });
      u.searchParams.delete("drive");
      u.searchParams.delete("msg");
      window.history.replaceState({}, "", u.toString());
    }
    const id = setInterval(fetchStatus, 60_000);
    return () => clearInterval(id);
  }, []);

  // ----- OAuth credential state -------------------------------------------
  const [saOpen, setSaOpen] = useState(false);
  const [oauthClientId, setOauthClientId] = useState("");
  const [oauthClientSecret, setOauthClientSecret] = useState("");
  const [credSaved, setCredSaved] = useState(false);
  const [credLoading, setCredLoading] = useState(false);

  const openModal = async () => {
    setSaOpen(true);
    // Pre-fill saved Client ID (never expose secret)
    try {
      const { data } = await adminApi().get("/admin/drive/oauth-credentials");
      if (data.client_id) setOauthClientId(data.client_id);
      if (data.configured) setCredSaved(true);
    } catch (_e) {}
  };

  const saveCredentials = async () => {
    if (!oauthClientId.trim() || !oauthClientSecret.trim()) {
      return toast.error("Both Client ID and Client Secret are required");
    }
    setCredLoading(true);
    try {
      await adminApi().post("/admin/drive/oauth-credentials", {
        client_id: oauthClientId.trim(),
        client_secret: oauthClientSecret.trim(),
      });
      setCredSaved(true);
      toast.success("Credentials saved. You can now click Login with Google.");
    } catch (e) {
      toast.error("Failed to save credentials: " + (e?.response?.data?.detail || e.message));
    } finally {
      setCredLoading(false);
    }
  };

  const connect = async () => {
    setLoading(true);
    try {
      const { data } = await adminApi().get("/admin/drive/connect");
      if (data.redirect_uri) {
        const proceed = window.confirm(
          "About to redirect you to Google sign-in.\n\n" +
          "The redirect URI we are sending to Google is:\n\n" +
          data.redirect_uri + "\n\n" +
          "This EXACT string must be in your Google Cloud Console → Credentials → " +
          "OAuth 2.0 Client → Authorized redirect URIs.\n\nClick OK to continue."
        );
        if (!proceed) { setLoading(false); return; }
      }
      window.location.href = data.authorization_url;
    } catch (e) {
      toast.error("Could not start Drive OAuth: " + (e?.response?.data?.detail || e.message));
      setLoading(false);
    }
  };

  const disconnect = async () => {
    if (!window.confirm("Disconnect Google Drive? New uploads will go back to Emergent storage / local disk.")) return;
    try {
      await adminApi().post("/admin/drive/disconnect");
      toast.success("Google Drive disconnected.");
      fetchStatus();
    } catch (_e) {
      toast.error("Disconnect failed");
    }
  };

  // ----- Service Account upload -------------------------------------------
  const [saFile, setSaFile] = useState(null);
  const [saFolderId, setSaFolderId] = useState("");
  const [saLoading, setSaLoading] = useState(false);
  const submitServiceAccount = async () => {
    if (!saFile) return toast.error("Please select the service account JSON file");
    if (!saFolderId.trim()) return toast.error("Please paste the Drive folder ID");
    setSaLoading(true);
    try {
      const fd = new FormData();
      fd.append("key_file", saFile);
      const { data } = await adminApi().post(
        `/admin/drive/service-account?folder_id=${encodeURIComponent(saFolderId.trim())}`,
        fd,
        { headers: { "Content-Type": "multipart/form-data" } },
      );
      toast.success(`Connected as ${data.email}. Folder: ${data.folder_id}`);
      setSaOpen(false);
      setSaFile(null);
      setSaFolderId("");
      fetchStatus();
    } catch (e) {
      toast.error("Service account connection failed: " + (e?.response?.data?.detail || e.message), { duration: 15_000 });
    } finally {
      setSaLoading(false);
    }
  };

  if (!d) return null;
  if (!d.connected) {
    return (
      <>
        <button
          onClick={openModal}
          data-testid="connect-drive-btn"
          className="flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px] font-mono border bg-blue-50 border-blue-300 text-blue-800 hover:bg-blue-100"
          title="Connect Google Drive as storage backend for exam recordings."
        >
          <HardDrive size={12} />
          <span className="uppercase tracking-wider">Connect Drive</span>
        </button>

        {saOpen && (
          <div
            className="fixed inset-0 z-50 bg-black/40 backdrop-blur-sm flex items-center justify-center p-4"
            onClick={(e) => { if (e.target === e.currentTarget) setSaOpen(false); }}
            data-testid="sa-dialog"
          >
            <div className="bg-white rounded-sm max-w-xl w-full p-6 shadow-2xl max-h-[90vh] overflow-y-auto">
              <h3 className="font-display font-black text-xl text-[#0A2540] mb-1">Connect Google Drive</h3>
              <div className="text-xs font-mono text-slate-500 mb-4">Store exam recordings in your personal Google Drive.</div>

              {/* Option 1: OAuth */}
              <div className="mb-5 border border-slate-200 rounded-sm p-4">
                <div className="font-bold text-[#0A2540] text-sm mb-1">Login with Google (OAuth)</div>
                <div className="text-[12px] text-slate-600 mb-3">
                  Works on any Google account including personal Gmail.
                  Enter your Google Cloud OAuth credentials below once, then click Login.
                </div>

                <div className="space-y-3 mb-3">
                  <div>
                    <label className="text-xs font-mono uppercase tracking-wider text-slate-500 block mb-1">
                      Client ID
                    </label>
                    <input
                      type="text"
                      value={oauthClientId}
                      onChange={(e) => { setOauthClientId(e.target.value); setCredSaved(false); }}
                      placeholder="173629076213-xxxx.apps.googleusercontent.com"
                      className="w-full text-xs border border-slate-300 rounded-sm p-2 font-mono"
                      data-testid="oauth-client-id-input"
                    />
                  </div>
                  <div>
                    <label className="text-xs font-mono uppercase tracking-wider text-slate-500 block mb-1">
                      Client Secret
                    </label>
                    <input
                      type="password"
                      value={oauthClientSecret}
                      onChange={(e) => { setOauthClientSecret(e.target.value); setCredSaved(false); }}
                      placeholder="GOCSPX-…"
                      className="w-full text-xs border border-slate-300 rounded-sm p-2 font-mono"
                      data-testid="oauth-client-secret-input"
                    />
                  </div>
                  <Button
                    onClick={saveCredentials}
                    disabled={credLoading || (!oauthClientId.trim() || !oauthClientSecret.trim())}
                    variant="outline"
                    className="w-full rounded-sm text-xs"
                    data-testid="save-credentials-btn"
                  >
                    {credLoading ? "Saving…" : credSaved ? "✓ Credentials Saved" : "Save Credentials"}
                  </Button>
                </div>

                <Button
                  onClick={connect}
                  disabled={loading || !credSaved}
                  className="bg-[#2563EB] text-white rounded-sm w-full"
                  data-testid="oauth-connect-btn"
                >
                  {loading ? "Opening Google…" : "Login with Google →"}
                </Button>
                {!credSaved && (
                  <p className="text-[11px] text-amber-700 mt-1">Save credentials first to enable this button.</p>
                )}
              </div>

              <div className="text-xs text-slate-400 text-center mb-3 font-mono">— OR —</div>

              {/* Option 2: Service Account */}
              <div className="border border-slate-200 rounded-sm p-3">
                <div className="font-bold text-[#0A2540] text-sm mb-1">Service Account (Workspace with Shared Drives only)</div>
                <div className="text-[12px] text-slate-600 mb-3">
                  Upload a service-account JSON key + shared Drive folder ID.
                  <b> Does NOT work on personal Gmail.</b>
                </div>
                <div className="space-y-3 text-sm">
                  <div>
                    <label className="text-xs font-mono uppercase tracking-wider text-slate-500 block mb-1">JSON Key</label>
                    <input
                      type="file"
                      accept="application/json,.json"
                      onChange={(e) => setSaFile(e.target.files?.[0] || null)}
                      className="w-full text-sm border border-slate-300 rounded-sm p-2"
                      data-testid="sa-file-input"
                    />
                    {saFile && <div className="text-xs font-mono text-emerald-600 mt-1">✓ {saFile.name}</div>}
                  </div>
                  <div>
                    <label className="text-xs font-mono uppercase tracking-wider text-slate-500 block mb-1">Shared Drive Folder ID</label>
                    <input
                      type="text"
                      value={saFolderId}
                      onChange={(e) => setSaFolderId(e.target.value)}
                      placeholder="1A2B3CdEf_folder_id"
                      className="w-full text-sm border border-slate-300 rounded-sm p-2 font-mono"
                      data-testid="sa-folder-input"
                    />
                  </div>
                  <Button
                    onClick={submitServiceAccount}
                    disabled={saLoading}
                    variant="outline"
                    className="w-full rounded-sm"
                    data-testid="sa-submit-btn"
                  >
                    {saLoading ? "Verifying…" : "Connect via Service Account"}
                  </Button>
                </div>
              </div>

              <div className="flex justify-end mt-5">
                <Button variant="ghost" onClick={() => setSaOpen(false)} className="rounded-sm" data-testid="sa-cancel-btn">
                  Cancel
                </Button>
              </div>
            </div>
          </div>
        )}
      </>
    );
  }
  // Connected — show quota pill + test-upload button.
  const used = d.usage_bytes ? Math.round(d.usage_bytes / 1e9 * 10) / 10 : 0;
  const total = d.limit_bytes ? Math.round(d.limit_bytes / 1e9) : null;
  const testUpload = async () => {
    const id = toast.loading("Uploading test file to Drive…");
    try {
      const { data } = await adminApi().post("/admin/drive/test-upload");
      toast.success(
        `✅ Test upload OK (${data.size}B, id ${data.drive_file_id?.slice(-8)}). Check your HIMT Exam Recordings folder.`,
        { id, duration: 15_000 },
      );
    } catch (e) {
      toast.error(
        "❌ " + (e?.response?.data?.detail || e.message || "unknown error"),
        { id, duration: 20_000 },
      );
    }
  };
  return (
    <div className="flex items-center gap-1">
      <button
        onClick={testUpload}
        data-testid="drive-test-btn"
        title="Try a 1-line test upload — verifies the service account can actually write to your Drive folder."
        className="flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px] font-mono border bg-emerald-50 border-emerald-300 text-emerald-800 hover:bg-emerald-100"
      >
        <HardDrive size={12} />
        <span className="uppercase tracking-wider">
          Drive: {total ? `${used}/${total} GB` : "Connected"}
        </span>
      </button>
      <button
        onClick={disconnect}
        title={`Connected as ${d.email || "?"} (${d.mode || "oauth"}). Folder: ${d.root_folder_id || "(root)"}. Click × to disconnect.`}
        className="text-slate-400 hover:text-red-600 text-[11px] px-1"
        data-testid="drive-disconnect-btn"
      >
        ×
      </button>
    </div>
  );
}

export default function AdminDashboard() {
  const nav = useNavigate();
  const admin = JSON.parse(localStorage.getItem("himt_admin") || "{}");
  const [tests, setTests] = useState([]);
  const [activeTestId, setActiveTestId] = useState(null);
  const [questions, setQuestions] = useState([]);
  const [invites, setInvites] = useState([]);
  const [attempts, setAttempts] = useState([]);
  const [ranksheet, setRanksheet] = useState(null);
  const [banks, setBanks] = useState([]);
  const [tab, setTab] = useState("tests");
  // Loading flag — prevents the "No tests yet" empty state from flashing
  // during a slow initial /admin/tests fetch (reported in a real admin
  // screenshot where a transient network lag showed an all-zeros portal).
  const [testsLoading, setTestsLoading] = useState(true);

  const api = adminApi();

  const loadTests = async () => {
    try {
      setTestsLoading(true);
      const { data } = await api.get("/admin/tests");
      setTests(data);
      // Reconcile activeTestId against the server's current list. If the
      // selected test was deleted from another session (or never saved), the
      // stale id would 404 every PATCH/GET, producing the infamous "Test not
      // found" toast when the user simply tried to add a batch. Always fall
      // back to the first real test so the UI is never wedged.
      setActiveTestId((prev) => {
        if (prev && data.some((t) => t.id === prev)) return prev;
        return data.length > 0 ? data[0].id : null;
      });
    } catch (e) {
      toast.error("Failed to load tests");
    } finally {
      setTestsLoading(false);
    }
  };

  const loadBanks = async () => {
    try {
      const { data } = await adminApi().get("/admin/question-banks");
      setBanks(data);
    } catch (e) {}
  };

  useEffect(() => { loadTests(); loadBanks(); /* eslint-disable-next-line */ }, []);

  useEffect(() => {
    if (!activeTestId) return;
    (async () => {
      try {
        // Lazy per-tab fetching — only pull the data the current tab
        // actually needs. Prior behaviour fired /invites + /attempts +
        // /ranksheet in parallel on every test change, which made the
        // whole portal feel heavy on slow connections.
        if (activeTestId === "all") {
          if (tab === "attempts") {
            const att = await api.get("/admin/attempts");
            setAttempts(att.data);
          }
          setInvites([]); setRanksheet(null); setQuestions([]);
          return;
        }
        const t = tests.find((x) => x.id === activeTestId);
        setQuestions(new Array(t?.question_count_actual || 0));
        if (tab === "invites") {
          const inv = await api.get(`/admin/tests/${activeTestId}/invites`);
          setInvites(inv.data);
        } else if (tab === "attempts") {
          const att = await api.get(`/admin/attempts?test_id=${activeTestId}`);
          setAttempts(att.data);
        } else if (tab === "rank") {
          const rs = await api.get(`/admin/tests/${activeTestId}/ranksheet`);
          setRanksheet(rs.data);
        }
      } catch (e) {
        // If the selected test vanished (deleted elsewhere / stale id), drop
        // the selection silently and re-sync the list. Prevents a cascade of
        // red toasts on every tab switch.
        if (e?.response?.status === 404) {
          setActiveTestId(null);
          loadTests();
          return;
        }
        toast.error("Failed to refresh test data");
      }
    })();
    // eslint-disable-next-line
  }, [activeTestId, tab]);

  const logout = () => {
    localStorage.removeItem("himt_admin_token");
    localStorage.removeItem("himt_admin");
    nav("/admin/login");
  };

  const downloadInstructions = async () => {
    try {
      const res = await adminApi().get("/admin/docs/student-instructions", { responseType: "blob" });
      const url = URL.createObjectURL(res.data);
      const a = document.createElement("a");
      a.href = url;
      a.download = "HIMT-Student-Instructions.html";
      a.click();
      URL.revokeObjectURL(url);
      toast.success("Downloaded. Open in browser → Print → Save as PDF.");
    } catch (e) {
      toast.error("Download failed");
    }
  };

  const downloadAdminManual = async () => {
    try {
      const res = await adminApi().get("/admin/docs/admin-manual", { responseType: "blob" });
      const url = URL.createObjectURL(res.data);
      const a = document.createElement("a");
      a.href = url;
      a.download = "HIMT-Admin-Manual.html";
      a.click();
      URL.revokeObjectURL(url);
      toast.success("Admin manual downloaded. Open in browser → Print → Save as PDF.");
    } catch (e) {
      toast.error("Download failed");
    }
  };

  return (
    <div className="min-h-screen bg-[#F8FAFC]">
      {/* Top bar */}
      <header className="bg-white border-b border-slate-200 sticky top-0 z-30">
        <div className="max-w-[1600px] mx-auto px-6 lg:px-10 h-16 flex items-center justify-between">
          <div className="flex items-center gap-10">
            <Logo />
            <Overline>Evaluator Console</Overline>
          </div>
          <div className="flex items-center gap-4">
            <DrivePill />
            <StorageHealthPill />
            <div className="text-xs font-mono text-slate-600" data-testid="admin-email-display">{admin.email}</div>
            <Button
              variant="outline"
              size="sm"
              onClick={downloadInstructions}
              className="rounded-sm"
              data-testid="download-instructions-btn"
            >
              <Download size={14} className="mr-1" /> Student Guide
            </Button>
            <Button
              variant="outline"
              size="sm"
              onClick={downloadAdminManual}
              className="rounded-sm"
              data-testid="download-admin-manual-btn"
            >
              <Download size={14} className="mr-1" /> Admin Manual
            </Button>
            <Button variant="outline" size="sm" onClick={logout} className="rounded-sm" data-testid="admin-logout-btn">
              <LogOut size={14} className="mr-1" /> Logout
            </Button>
          </div>
        </div>
      </header>

      <main className="max-w-[1600px] mx-auto px-6 lg:px-10 py-8">
        <div className="flex flex-wrap items-end justify-between gap-4 mb-6">
          <div>
            <h1 className="font-display font-black tracking-tighter text-[#0A2540] text-4xl">Control Room</h1>
            <p className="text-slate-600 mt-1 text-sm">Manage tests, invites, attempts, and rank sheets.</p>
          </div>
          <div className="flex items-center gap-3">
            <Label className="text-xs tracking-[0.2em] uppercase font-bold text-slate-500">Active Test</Label>
            <Select value={activeTestId || ""} onValueChange={setActiveTestId}>
              <SelectTrigger className="w-[320px] rounded-sm" data-testid="active-test-select">
                <SelectValue placeholder="Select a test" />
              </SelectTrigger>
              <SelectContent>
                {/* "All tests" mode — shows every attempt across every test
                    so admins can triage old-test records without switching
                    the active test back and forth. Invites + Rank Sheet
                    stay per-test (they're inherently scoped to one). */}
                <SelectItem value="all" data-testid="active-test-option-all">
                  <span className="font-bold">All tests</span>
                  <span className="text-xs text-slate-500 font-mono ml-2">· aggregate view</span>
                </SelectItem>
                <div className="h-px bg-slate-200 my-1" />
                {tests.map((t) => (
                  <SelectItem key={t.id} value={t.id}>{t.title}</SelectItem>
                ))}
              </SelectContent>
            </Select>
            <TestDialog onSaved={loadTests} banks={banks} />
          </div>
        </div>

        {/* Stat cards */}
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-8">
          <StatCard label="Tests" value={tests.length} sub="Configured" />
          <StatCard label="Questions" value={banks.reduce((n, b) => n + (b.question_count || 0), 0)} sub={`across ${banks.length} bank${banks.length === 1 ? "" : "s"}`} accent="text-[#2563EB]" />
          <StatCard label="Invites" value={invites.length} sub={`${invites.filter((i) => i.is_used).length} used`} />
          <StatCard label="Attempts" value={attempts.length} sub={`${attempts.filter((a) => a.status === "graded").length} graded`} accent="text-[#10B981]" />
        </div>

        <Tabs value={tab} onValueChange={setTab} className="w-full">
          <TabsList className="bg-white border border-slate-200 rounded-sm p-1">
            <TabsTrigger value="tests" className="rounded-sm data-[state=active]:bg-[#0A2540] data-[state=active]:text-white" data-testid="tab-tests">
              <ClipboardList size={14} className="mr-1.5" /> Tests
            </TabsTrigger>
            <TabsTrigger value="banks" className="rounded-sm data-[state=active]:bg-[#0A2540] data-[state=active]:text-white" data-testid="tab-banks">
              <Library size={14} className="mr-1.5" /> Question Banks
            </TabsTrigger>
            <TabsTrigger value="invites" className="rounded-sm data-[state=active]:bg-[#0A2540] data-[state=active]:text-white" data-testid="tab-invites">
              <Mail size={14} className="mr-1.5" /> Invites
            </TabsTrigger>
            <TabsTrigger value="attempts" className="rounded-sm data-[state=active]:bg-[#0A2540] data-[state=active]:text-white" data-testid="tab-attempts">
              <UsersRound size={14} className="mr-1.5" /> Attempts
            </TabsTrigger>
            <TabsTrigger value="live" className="rounded-sm data-[state=active]:bg-[#0A2540] data-[state=active]:text-white" data-testid="tab-live">
              <Activity size={14} className="mr-1.5" /> Live Monitor
            </TabsTrigger>
            <TabsTrigger value="rank" className="rounded-sm data-[state=active]:bg-[#0A2540] data-[state=active]:text-white" data-testid="tab-rank">
              <Trophy size={14} className="mr-1.5" /> Rank Sheet
            </TabsTrigger>
          </TabsList>

          <TabsContent value="tests">
            <TestsTable tests={tests} loading={testsLoading} onChange={loadTests} activeId={activeTestId} onSelect={setActiveTestId} banks={banks} />
          </TabsContent>
          <TabsContent value="banks">
            <QuestionBanksPanel banks={banks} onChange={loadBanks} />
          </TabsContent>
          <TabsContent value="invites">
            {activeTestId === "all" ? (
              <EmptyState
                title="Invites are managed per test"
                desc="Pick a single test from the Active Test dropdown to create or manage its invites. Attempts from all tests are available in the Attempts tab."
              />
            ) : (
              <InvitesPanel
                testId={activeTestId}
                testTitle={(tests.find((t) => t.id === activeTestId) || {}).title || ""}
                invites={invites}
                onChange={async () => {
                  const { data } = await adminApi().get(`/admin/tests/${activeTestId}/invites`);
                  setInvites(data);
                }}
                onTestMissing={() => { setActiveTestId(null); loadTests(); }}
              />
            )}
          </TabsContent>
          <TabsContent value="attempts">
            <AttemptsPanel
              attempts={attempts}
              tests={tests}
              allMode={activeTestId === "all"}
              onOpen={(a) => nav(`/admin/attempts/${a.id}`)}
              onRefresh={async () => {
                if (!activeTestId) return;
                // Refresh BOTH attempts and ranksheet — deleting attempts must
                // immediately drop those candidates from the rank sheet too.
                if (activeTestId === "all") {
                  const att = await adminApi().get("/admin/attempts");
                  setAttempts(att.data);
                  return;
                }
                const [att, rs] = await Promise.all([
                  adminApi().get(`/admin/attempts?test_id=${activeTestId}`),
                  adminApi().get(`/admin/tests/${activeTestId}/ranksheet`),
                ]);
                setAttempts(att.data);
                setRanksheet(rs.data);
              }}
            />
          </TabsContent>
          <TabsContent value="live">
            {activeTestId === "all" ? (
              <EmptyState
                title="Live Monitor is per test"
                desc="Pick a single test from the Active Test dropdown to watch its live sessions."
              />
            ) : (
              <LiveMonitorPanel testId={activeTestId} />
            )}
          </TabsContent>
          <TabsContent value="rank">
            {activeTestId === "all" ? (
              <EmptyState
                title="Rank Sheet is per test"
                desc="Pick a single test from the Active Test dropdown to view its rank sheet + download Excel/PDF exports."
              />
            ) : (
              <RanksheetPanel
                testId={activeTestId}
                ranksheet={ranksheet}
                activeTest={tests.find((x) => x.id === activeTestId)}
                onReload={async () => {
                  if (!activeTestId) return;
                  const rs = await adminApi().get(`/admin/tests/${activeTestId}/ranksheet`);
                  setRanksheet(rs.data);
                }}
              />
            )}
          </TabsContent>
        </Tabs>
      </main>
    </div>
  );
}

function TestDialog({ test, onSaved, banks = [] }) {
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState(test || emptyTest);
  const isEdit = !!test;

  useEffect(() => {
    if (test) {
      setForm({
        ...emptyTest,
        ...test,
        scheduled_start: toDatetimeLocal(test.scheduled_start),
        scheduled_end: toDatetimeLocal(test.scheduled_end),
        proctoring_config: { ...emptyTest.proctoring_config, ...(test.proctoring_config || {}) },
      });
    } else {
      setForm(emptyTest);
    }
  }, [test]);

  const save = async () => {
    try {
      const api = adminApi();
      const payload = {
        ...form,
        scheduled_start: fromDatetimeLocal(form.scheduled_start),
        scheduled_end: fromDatetimeLocal(form.scheduled_end),
      };
      if (isEdit) await api.patch(`/admin/tests/${test.id}`, payload);
      else await api.post("/admin/tests", payload);
      toast.success(isEdit ? "Test updated" : "Test created");
      setOpen(false);
      onSaved && onSaved();
    } catch (e) {
      toast.error(e?.response?.data?.detail || "Failed");
    }
  };

  const togglePC = (k) => setForm({
    ...form,
    proctoring_config: { ...form.proctoring_config, [k]: !form.proctoring_config[k] },
  });

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button className="bg-[#2563EB] hover:bg-[#2563EB]/90 text-white rounded-sm" data-testid={isEdit ? "edit-test-btn" : "new-test-btn"}>
          {isEdit ? <Pencil size={14} className="mr-1" /> : <Plus size={14} className="mr-1" />} {isEdit ? "Edit" : "New Test"}
        </Button>
      </DialogTrigger>
      <DialogContent className="sm:max-w-2xl rounded-sm max-h-[90vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle className="font-display tracking-tight">{isEdit ? "Edit Test" : "New Test Configuration"}</DialogTitle>
        </DialogHeader>
        <div className="space-y-4">
          <div>
            <Label>Title</Label>
            <Input value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} className="rounded-sm" data-testid="test-title-input" />
          </div>
          <div>
            <Label>Description</Label>
            <Textarea value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} className="rounded-sm" />
          </div>
          <div>
            <Label>Assigned batches (comma-separated, leave empty for all)</Label>
            <Input
              value={Array.isArray(form.batches) ? form.batches.join(", ") : (form.batches || "")}
              onChange={(e) => setForm({ ...form, batches: e.target.value.split(",").map(s => s.trim()).filter(Boolean) })}
              className="rounded-sm font-mono"
              placeholder="DNS-2026-A, DNS-2026-B"
              data-testid="test-batches-input"
            />
            <p className="text-xs text-slate-500 mt-1">Only invites with these batches can use this test.</p>
          </div>

          {/* Schedule */}
          <div className="border border-slate-200 rounded-sm p-4 bg-slate-50">
            <Overline>Schedule Window</Overline>
            <div className="grid grid-cols-2 gap-3 mt-3">
              <div>
                <Label>Opens at (IST)</Label>
                <Input
                  type="datetime-local"
                  value={form.scheduled_start || ""}
                  onChange={(e) => setForm({ ...form, scheduled_start: e.target.value })}
                  className="rounded-sm font-mono"
                  data-testid="test-schedule-start-input"
                />
              </div>
              <div>
                <Label>Closes at (IST)</Label>
                <Input
                  type="datetime-local"
                  value={form.scheduled_end || ""}
                  onChange={(e) => setForm({ ...form, scheduled_end: e.target.value })}
                  className="rounded-sm font-mono"
                  data-testid="test-schedule-end-input"
                />
              </div>
            </div>
            <p className="text-xs text-slate-500 mt-2">All times in Indian Standard Time (IST, UTC+5:30). Leave empty for open-ended access.</p>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <Label>Questions to show</Label>
              <Input type="number" min={1} value={form.question_count} onChange={(e) => setForm({ ...form, question_count: Number(e.target.value) })} className="rounded-sm font-mono" data-testid="test-qcount-input" />
              <p className="text-[10px] text-slate-500 mt-1 font-mono">Auto-set from bank selections below.</p>
            </div>
            <div>
              <Label>TTR — seconds to start speaking</Label>
              <Input type="number" min={3} max={30} value={form.ttr_seconds} onChange={(e) => setForm({ ...form, ttr_seconds: Number(e.target.value) })} className="rounded-sm font-mono" data-testid="test-ttr-input" />
            </div>
            <div>
              <Label>Max answer duration (s)</Label>
              <Input type="number" min={10} value={form.answer_duration_seconds} onChange={(e) => setForm({ ...form, answer_duration_seconds: Number(e.target.value) })} className="rounded-sm font-mono" />
            </div>
            <div>
              <Label>Total duration (min)</Label>
              <Input type="number" min={1} value={form.total_duration_minutes} onChange={(e) => setForm({ ...form, total_duration_minutes: Number(e.target.value) })} className="rounded-sm font-mono" />
            </div>
          </div>

          {/* Question Bank Selection */}
          <BankSelectionEditor
            banks={banks}
            selections={form.question_selections || []}
            specificIds={form.specific_question_ids || []}
            onChange={(sels, specs) => {
              const total = sels.reduce((n, s) => n + (Number(s.count) || 0), 0) + (specs?.length || 0);
              setForm({
                ...form,
                question_selections: sels,
                specific_question_ids: specs,
                question_count: total || form.question_count,
              });
            }}
          />

          {/* Proctoring toggles */}
          <div className="border border-slate-200 rounded-sm p-4">
            <Overline>Proctoring Elements</Overline>
            <p className="text-xs text-slate-500 mt-1">Toggle which proctoring features to enable for this test.</p>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 mt-4">
              {Object.keys(PROCTORING_LABELS).map((k) => (
                <label key={k} className="flex items-center gap-2 cursor-pointer select-none p-2 rounded-sm hover:bg-slate-50">
                  <Checkbox
                    checked={!!form.proctoring_config?.[k]}
                    onCheckedChange={() => togglePC(k)}
                    data-testid={`proctoring-${k}-checkbox`}
                  />
                  <span className="text-sm">{PROCTORING_LABELS[k]}</span>
                </label>
              ))}
            </div>
          </div>
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={() => setOpen(false)} className="rounded-sm">Cancel</Button>
          <Button onClick={save} className="bg-[#0A2540] text-white rounded-sm" data-testid="test-save-btn">Save</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function TestsTable({ tests, loading = false, onChange, activeId, onSelect, banks = [] }) {
  const api = adminApi();
  const remove = async (id) => {
    if (!window.confirm("Delete this test and its questions?")) return;
    await api.delete(`/admin/tests/${id}`);
    toast.success("Deleted");
    onChange();
  };
  if (loading && !tests.length) {
    return (
      <div className="mt-6 bg-white border border-slate-200 rounded-sm p-10 text-center" data-testid="tests-loading">
        <div className="inline-block h-5 w-5 animate-spin rounded-full border-2 border-slate-200 border-t-[#0A2540]" />
        <div className="mt-3 text-xs font-mono text-slate-500 tracking-widest uppercase">Loading tests…</div>
      </div>
    );
  }
  if (!tests.length) return <EmptyState title="No tests yet" desc="Create your first test to get started." />;
  return (
    <div className="mt-6 bg-white border border-slate-200 rounded-sm overflow-hidden" data-testid="tests-table">
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>Title</TableHead>
            <TableHead className="font-mono">Q's</TableHead>
            <TableHead className="font-mono">TTR</TableHead>
            <TableHead className="font-mono">Duration</TableHead>
            <TableHead className="font-mono">Attempts</TableHead>
            <TableHead className="text-right">Actions</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {tests.map((t) => (
            <TableRow key={t.id} className={activeId === t.id ? "bg-slate-50" : ""}>
              <TableCell>
                <div className="font-bold text-[#0A2540]">{t.title}</div>
                <div className="text-xs text-slate-500">{t.description || "—"}</div>
                {t.batches?.length > 0 && (
                  <div className="mt-1.5 flex flex-wrap gap-1">
                    {t.batches.map((b) => (
                      <Badge key={b} variant="outline" className="rounded-sm font-mono text-[10px]">{b}</Badge>
                    ))}
                  </div>
                )}
                {(t.scheduled_start || t.scheduled_end) && (
                  <div className="text-[10px] tracking-wide font-mono text-slate-500 mt-1.5">
                    {t.scheduled_start ? fmtIST(t.scheduled_start) : "any time"}
                    <span className="mx-1">→</span>
                    {t.scheduled_end ? fmtIST(t.scheduled_end) : "open-ended"}
                  </div>
                )}
              </TableCell>
              <TableCell className="font-mono">{t.question_count_actual}/{t.question_count}</TableCell>
              <TableCell className="font-mono">{t.ttr_seconds}s</TableCell>
              <TableCell className="font-mono">{t.total_duration_minutes}m</TableCell>
              <TableCell className="font-mono">{t.attempts_count}</TableCell>
              <TableCell className="text-right">
                <div className="flex items-center gap-2 justify-end">
                  <Button size="sm" variant="outline" className="rounded-sm" onClick={() => onSelect(t.id)} data-testid={`select-test-${t.id}`}>Open</Button>
                  <TestDialog test={t} onSaved={onChange} banks={banks} />
                  <Button size="sm" variant="outline" className="rounded-sm text-red-600 border-red-200" onClick={() => remove(t.id)} data-testid={`delete-test-${t.id}`}>
                    <Trash2 size={14} />
                  </Button>
                </div>
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  );
}

function QuestionsPanel({ bankId, onChange }) {
  const [questions, setQuestions] = useState([]);
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState(emptyQuestion);
  const [editing, setEditing] = useState(null);

  const api = adminApi();
  const load = async () => {
    if (!bankId) return;
    const { data } = await api.get(`/admin/question-banks/${bankId}/questions`);
    setQuestions(data);
  };
  useEffect(() => { load(); /* eslint-disable-next-line */ }, [bankId]);

  const save = async () => {
    const payload = { ...form, key_concepts: typeof form.key_concepts === "string" ? form.key_concepts.split(",").map(s => s.trim()).filter(Boolean) : form.key_concepts };
    if (editing) await api.patch(`/admin/questions/${editing.id}`, payload);
    else await api.post(`/admin/question-banks/${bankId}/questions`, payload);
    toast.success("Saved");
    setOpen(false); setEditing(null); setForm(emptyQuestion);
    await load(); onChange && onChange();
  };
  const del = async (qid) => {
    if (!window.confirm("Delete question?")) return;
    await api.delete(`/admin/questions/${qid}`);
    toast.success("Deleted"); await load(); onChange && onChange();
  };

  const downloadSample = async () => {
    try {
      const res = await adminApi().get("/admin/questions/sample-csv", { responseType: "blob" });
      const url = URL.createObjectURL(res.data);
      const a = document.createElement("a"); a.href = url; a.download = "himt_questions_sample.csv"; a.click();
      URL.revokeObjectURL(url);
    } catch (e) { toast.error("Download failed"); }
  };

  const bulkUpload = async (file) => {
    const fd = new FormData(); fd.append("file", file);
    try {
      const { data } = await adminApi().post(`/admin/question-banks/${bankId}/questions/bulk`, fd);
      toast.success(`${data.created} questions imported${data.errors?.length ? `, ${data.errors.length} errors` : ""}.`);
      await load(); onChange && onChange();
    } catch (e) { toast.error(e?.response?.data?.detail || "Bulk upload failed"); }
  };

  return (
    <div className="mt-4 space-y-4" data-testid="bank-questions-panel">
      <div className="flex flex-wrap items-center justify-end gap-2">
        <Button variant="outline" onClick={downloadSample} className="rounded-sm" data-testid="download-question-sample-btn">
          <Download size={14} className="mr-1" /> Sample CSV
        </Button>
        <label className="cursor-pointer">
          <input
            type="file" accept=".csv" className="hidden"
            onChange={(e) => e.target.files[0] && bulkUpload(e.target.files[0])}
            data-testid="bulk-question-upload-input"
          />
          <span className="inline-flex items-center gap-1 px-3 py-2 bg-white border border-slate-300 rounded-sm text-sm font-medium hover:bg-slate-50">
            <Upload size={14} /> Bulk Import CSV
          </span>
        </label>
        <Dialog open={open} onOpenChange={(v) => { setOpen(v); if (!v) { setEditing(null); setForm(emptyQuestion); } }}>
          <DialogTrigger asChild>
            <Button className="bg-[#2563EB] text-white rounded-sm" data-testid="add-question-btn">
              <Plus size={14} className="mr-1" /> Add Question
            </Button>
          </DialogTrigger>
          <DialogContent className="sm:max-w-lg rounded-sm">
            <DialogHeader>
              <DialogTitle>{editing ? "Edit Question" : "New Question"}</DialogTitle>
            </DialogHeader>
            <div className="space-y-4">
              <div>
                <Label>Question</Label>
                <Textarea value={form.text} onChange={(e) => setForm({ ...form, text: e.target.value })} className="rounded-sm" rows={3} data-testid="question-text-input" />
              </div>
              <div>
                <Label>Key concepts (comma-separated)</Label>
                <Input
                  value={Array.isArray(form.key_concepts) ? form.key_concepts.join(", ") : form.key_concepts}
                  onChange={(e) => setForm({ ...form, key_concepts: e.target.value })}
                  className="rounded-sm font-mono"
                  data-testid="question-concepts-input"
                />
              </div>
              <div>
                <Label>Ideal answer</Label>
                <Textarea value={form.ideal_answer} onChange={(e) => setForm({ ...form, ideal_answer: e.target.value })} className="rounded-sm" rows={3} />
              </div>
              <div>
                <Label>Max score</Label>
                <Input type="number" min={1} value={form.max_score} onChange={(e) => setForm({ ...form, max_score: Number(e.target.value) })} className="rounded-sm font-mono w-32" />
              </div>
            </div>
            <DialogFooter>
              <Button variant="outline" onClick={() => setOpen(false)} className="rounded-sm">Cancel</Button>
              <Button onClick={save} className="bg-[#0A2540] text-white rounded-sm" data-testid="question-save-btn">Save</Button>
            </DialogFooter>
          </DialogContent>
        </Dialog>
      </div>

      {!questions.length ? (
        <div className="border border-dashed border-slate-300 rounded-sm p-10 text-center text-sm text-slate-500">No questions in this bank yet.</div>
      ) : (
        <div className="grid lg:grid-cols-2 gap-4">
          {questions.map((q, i) => (
            <div key={q.id} className="bg-white border border-slate-200 rounded-sm p-5" data-testid={`question-row-${q.id}`}>
              <div className="flex items-start justify-between gap-4">
                <div>
                  <Overline>Question {String(i + 1).padStart(2, "0")} · Max {q.max_score}</Overline>
                  <p className="font-display font-bold text-[#0A2540] mt-2 tracking-tight">{q.text}</p>
                </div>
                <div className="flex gap-1">
                  <Button size="sm" variant="outline" className="rounded-sm" onClick={() => { setEditing(q); setForm(q); setOpen(true); }} data-testid={`edit-question-${q.id}`}>
                    <Pencil size={14} />
                  </Button>
                  <Button size="sm" variant="outline" className="rounded-sm text-red-600" onClick={() => del(q.id)} data-testid={`delete-question-${q.id}`}>
                    <Trash2 size={14} />
                  </Button>
                </div>
              </div>
              {q.key_concepts?.length > 0 && (
                <div className="mt-3 flex flex-wrap gap-1">
                  {q.key_concepts.map((kc) => (
                    <Badge key={kc} variant="outline" className="rounded-sm font-mono text-[10px]">{kc}</Badge>
                  ))}
                </div>
              )}
              {q.ideal_answer && (
                <p className="text-xs text-slate-500 mt-3 italic leading-relaxed">Ideal: {q.ideal_answer}</p>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

function QuestionBanksPanel({ banks, onChange }) {
  const [open, setOpen] = useState(false);
  const [editing, setEditing] = useState(null);
  const [form, setForm] = useState({ name: "", description: "" });
  const [expanded, setExpanded] = useState(null);

  const api = adminApi();
  const save = async () => {
    try {
      if (!form.name.trim()) { toast.error("Name required"); return; }
      if (editing) await api.patch(`/admin/question-banks/${editing.id}`, form);
      else await api.post("/admin/question-banks", form);
      toast.success(editing ? "Bank updated" : "Bank created");
      setOpen(false); setEditing(null); setForm({ name: "", description: "" });
      onChange && onChange();
    } catch (e) { toast.error(e?.response?.data?.detail || "Save failed"); }
  };
  const remove = async (id) => {
    if (!window.confirm("Delete this bank and all its questions?")) return;
    try {
      await api.delete(`/admin/question-banks/${id}`);
      toast.success("Bank deleted");
      if (expanded === id) setExpanded(null);
      onChange && onChange();
    } catch (e) { toast.error(e?.response?.data?.detail || "Delete failed"); }
  };

  return (
    <div className="mt-6 space-y-5" data-testid="banks-panel">
      <div className="flex items-center justify-between">
        <div>
          <Overline>Question Banks</Overline>
          <div className="font-display font-black text-[#0A2540] text-2xl tracking-tight mt-1">
            {banks.length} Bank{banks.length === 1 ? "" : "s"} · {banks.reduce((n, b) => n + (b.question_count || 0), 0)} Questions
          </div>
          <p className="text-xs text-slate-500 mt-1">Create reusable pools. Tests sample N random questions per bank at attempt-time.</p>
        </div>
        <Dialog open={open} onOpenChange={(v) => { setOpen(v); if (!v) { setEditing(null); setForm({ name: "", description: "" }); } }}>
          <DialogTrigger asChild>
            <Button className="bg-[#2563EB] text-white rounded-sm" data-testid="new-bank-btn">
              <Plus size={14} className="mr-1" /> New Bank
            </Button>
          </DialogTrigger>
          <DialogContent className="sm:max-w-md rounded-sm">
            <DialogHeader>
              <DialogTitle>{editing ? "Edit Bank" : "New Question Bank"}</DialogTitle>
            </DialogHeader>
            <div className="space-y-3">
              <div>
                <Label>Name</Label>
                <Input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} placeholder="SOLAS Basics, Navigation, COLREGS…" className="rounded-sm" data-testid="bank-name-input" />
              </div>
              <div>
                <Label>Description</Label>
                <Textarea value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} rows={3} className="rounded-sm" />
              </div>
            </div>
            <DialogFooter>
              <Button variant="outline" onClick={() => setOpen(false)} className="rounded-sm">Cancel</Button>
              <Button onClick={save} className="bg-[#0A2540] text-white rounded-sm" data-testid="bank-save-btn">Save</Button>
            </DialogFooter>
          </DialogContent>
        </Dialog>
      </div>

      {!banks.length ? (
        <EmptyState title="No question banks yet" desc="Create your first bank — then reuse it across multiple tests." />
      ) : (
        <div className="space-y-3">
          {banks.map((b) => (
            <div key={b.id} className="bg-white border border-slate-200 rounded-sm" data-testid={`bank-row-${b.id}`}>
              <div className="flex items-center justify-between p-4">
                <button
                  className="text-left flex-1"
                  onClick={() => setExpanded(expanded === b.id ? null : b.id)}
                  data-testid={`bank-expand-${b.id}`}
                >
                  <div className="flex items-center gap-3">
                    <Library size={18} className="text-[#2563EB]" />
                    <div>
                      <div className="font-bold text-[#0A2540]">{b.name}</div>
                      <div className="text-xs text-slate-500">{b.description || "—"}</div>
                    </div>
                  </div>
                </button>
                <div className="flex items-center gap-3">
                  <Badge variant="outline" className="rounded-sm font-mono">{b.question_count} Q</Badge>
                  <Button size="sm" variant="outline" className="rounded-sm" onClick={() => { setEditing(b); setForm({ name: b.name, description: b.description || "" }); setOpen(true); }} data-testid={`edit-bank-${b.id}`}>
                    <Pencil size={14} />
                  </Button>
                  <Button size="sm" variant="outline" className="rounded-sm text-red-600 border-red-200" onClick={() => remove(b.id)} data-testid={`delete-bank-${b.id}`}>
                    <Trash2 size={14} />
                  </Button>
                </div>
              </div>
              {expanded === b.id && (
                <div className="border-t border-slate-200 p-4 bg-slate-50/50">
                  <QuestionsPanel bankId={b.id} onChange={onChange} />
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

function BankSelectionEditor({ banks, selections, specificIds, onChange }) {
  const add = () => {
    if (!banks.length) { toast.error("Create a Question Bank first (tab: Question Banks)"); return; }
    onChange([...selections, { bank_id: banks[0].id, count: 1 }], specificIds);
  };
  const update = (i, field, val) => {
    const next = selections.map((s, idx) => (idx === i ? { ...s, [field]: field === "count" ? Math.max(0, Number(val) || 0) : val } : s));
    onChange(next, specificIds);
  };
  const removeRow = (i) => onChange(selections.filter((_, idx) => idx !== i), specificIds);
  const total = selections.reduce((n, s) => n + (Number(s.count) || 0), 0) + (specificIds?.length || 0);

  return (
    <div className="border border-slate-200 rounded-sm p-4 bg-slate-50" data-testid="bank-selection-editor">
      <div className="flex items-center justify-between">
        <div>
          <Overline>Question Selection</Overline>
          <p className="text-xs text-slate-500 mt-1">Pick N random questions from one or more banks. Each student gets a different random sample at attempt-time.</p>
        </div>
        <Badge className="rounded-sm bg-[#0A2540] text-white font-mono" data-testid="selection-total-badge">
          {total} question{total === 1 ? "" : "s"} total
        </Badge>
      </div>

      <div className="mt-4 space-y-2">
        {selections.map((s, i) => {
          const bank = banks.find((b) => b.id === s.bank_id);
          const available = bank?.question_count || 0;
          const tooMany = s.count > available;
          return (
            <div key={i} className="flex items-center gap-2" data-testid={`selection-row-${i}`}>
              <Select value={s.bank_id} onValueChange={(v) => update(i, "bank_id", v)}>
                <SelectTrigger className="flex-1 rounded-sm" data-testid={`selection-bank-${i}`}>
                  <SelectValue placeholder="Choose a bank" />
                </SelectTrigger>
                <SelectContent>
                  {banks.map((b) => (
                    <SelectItem key={b.id} value={b.id}>{b.name} ({b.question_count})</SelectItem>
                  ))}
                </SelectContent>
              </Select>
              <Input
                type="number" min={1} max={available || 999}
                value={s.count}
                onChange={(e) => update(i, "count", e.target.value)}
                className={`w-28 rounded-sm font-mono ${tooMany ? "border-red-400 text-red-600" : ""}`}
                data-testid={`selection-count-${i}`}
              />
              <Button size="sm" variant="outline" className="rounded-sm text-red-600 border-red-200" onClick={() => removeRow(i)} data-testid={`selection-remove-${i}`}>
                <X size={14} />
              </Button>
            </div>
          );
        })}
        <Button
          type="button" variant="outline" className="rounded-sm w-full border-dashed"
          onClick={add}
          data-testid="add-selection-btn"
        >
          <Plus size={14} className="mr-1" /> Add bank selection
        </Button>
      </div>

      {!banks.length && (
        <p className="text-xs text-amber-700 mt-3 font-mono">No banks available — go to the Question Banks tab to create one first.</p>
      )}
    </div>
  );
}

function InvitesPanel({ testId, testTitle, invites, onChange, onTestMissing }) {
  const [email, setEmail] = useState("");
  const [name, setName] = useState("");
  const [batch, setBatch] = useState("");
  const [batchFilter, setBatchFilter] = useState("all");
  const [loading, setLoading] = useState(false);
  const [assignedBatches, setAssignedBatches] = useState([]);
  // Global batch registry so admins can reuse batches created on other
  // tests without retyping — reported by real admin (Apr 2026 screenshot).
  const [globalBatches, setGlobalBatches] = useState([]);
  const [selected, setSelected] = useState(new Set());
  const [showAddBatches, setShowAddBatches] = useState(false);
  const [newBatchesInput, setNewBatchesInput] = useState("");
  const [savingBatches, setSavingBatches] = useState(false);
  const [testMissing, setTestMissing] = useState(false);

  const reloadGlobalBatches = async () => {
    try {
      const { data } = await adminApi().get("/admin/batches");
      setGlobalBatches(data.batches || []);
    } catch (e) { /* non-fatal */ }
  };

  useEffect(() => { reloadGlobalBatches(); }, []);

  const reloadAssignedBatches = async () => {
    if (!testId) return;
    try {
      const { data } = await adminApi().get(`/admin/tests/${testId}`);
      setAssignedBatches(data.batches || []);
      setTestMissing(false);
    } catch (e) {
      if (e?.response?.status === 404) {
        // The test the dashboard selected doesn't exist on the server anymore
        // (deleted in another session, or the state was restored from a
        // stale render). Tell the parent to clear the selection so nothing
        // else breaks and inform the user without a scary red toast.
        setTestMissing(true);
        if (onTestMissing) onTestMissing();
      }
    }
  };

  useEffect(() => {
    if (!testId) return;
    reloadAssignedBatches();
    reloadGlobalBatches();
    setSelected(new Set());
  }, [testId]);

  /**
   * Inline batch creation — so admins don't have to navigate back to the
   * Tests tab + Edit + Save just to add a batch before issuing an invite.
   * Merges the new labels into the existing `batches` array on the test.
   */
  const saveBatches = async () => {
    const newLabels = newBatchesInput
      .split(/[,\n]/)
      .map((s) => s.trim())
      .filter(Boolean);
    if (newLabels.length === 0) {
      toast.error("Enter at least one batch name");
      return;
    }
    setSavingBatches(true);
    try {
      const merged = Array.from(new Set([...(assignedBatches || []), ...newLabels]));
      await adminApi().patch(`/admin/tests/${testId}`, { batches: merged });
      setAssignedBatches(merged);
      setNewBatchesInput("");
      setShowAddBatches(false);
      reloadGlobalBatches();
      toast.success(`Added ${newLabels.length} batch${newLabels.length === 1 ? "" : "es"} to this test`);
    } catch (e) {
      if (e?.response?.status === 404) {
        // Stale selection — recover gracefully instead of leaving the admin
        // staring at "Test not found" with no next action.
        setTestMissing(true);
        if (onTestMissing) onTestMissing();
        toast.error("The selected test was deleted. Refreshing…");
      } else {
        toast.error(e?.response?.data?.detail || "Failed to save batches");
      }
    } finally {
      setSavingBatches(false);
    }
  };

  /**
   * One-click attach: admin picks a batch that exists on another test but
   * isn't yet on THIS test. Now shows an EXPLICIT confirmation with the
   * test title so the admin can't accidentally attach a batch belonging
   * to another test and create invites under the wrong test (the bug
   * Garish reported on Apr 24 — "SampleIII" batch from Sample test got
   * silently attached to Engineering Test, and the invite went to the
   * wrong test).
   */
  const attachAndSelectBatch = async (label) => {
    if (!label) return;
    if ((assignedBatches || []).includes(label)) {
      setBatch(label);
      return;
    }
    const ok = window.confirm(
      `Batch "${label}" is not yet attached to this test.\n\n` +
      `Clicking OK will:\n` +
      `  • Attach "${label}" to "${testTitle || "this test"}"\n` +
      `  • Create the invite under "${testTitle || "this test"}" (NOT the test where "${label}" was originally used)\n\n` +
      `The student clicking this invite's link will see "${testTitle || "this test"}".\n\n` +
      `Continue?`
    );
    if (!ok) return;
    try {
      const merged = Array.from(new Set([...(assignedBatches || []), label]));
      await adminApi().patch(`/admin/tests/${testId}`, { batches: merged });
      setAssignedBatches(merged);
      setBatch(label);
      reloadGlobalBatches();
      toast.success(`Attached "${label}" to ${testTitle || "this test"}`);
    } catch (e) {
      toast.error(e?.response?.data?.detail || "Failed to attach batch");
    }
  };

  const create = async () => {
    if (!email || !name) return toast.error("Name and email required");
    setLoading(true);
    try {
      await adminApi().post(`/admin/tests/${testId}/invite`, { email, student_name: name, batch: batch || null });
      toast.success("Invite created");
      setEmail(""); setName("");
      onChange();
    } catch (e) {
      toast.error(e?.response?.data?.detail || "Failed");
    } finally { setLoading(false); }
  };

  const copy = (jwt) => {
    const url = `${window.location.origin}/exam/${jwt}`;
    navigator.clipboard.writeText(url);
    toast.success("Link copied");
  };

  const batches = Array.from(new Set(invites.map((i) => i.batch).filter(Boolean))).sort();
  const filtered = batchFilter === "all" ? invites : invites.filter((i) => (i.batch || "") === batchFilter);

  if (!testId) return <EmptyState title="Select a test" desc="Pick an active test above." />;

  const downloadSample = async () => {
    try {
      // Pass test_id so the sample rows use the current test's actual
      // configured batches instead of hardcoded `DNS-2026-A/B` strings.
      // Admins reported they had to rename every placeholder by hand.
      const url = testId
        ? `/admin/invites/sample-csv?test_id=${encodeURIComponent(testId)}`
        : "/admin/invites/sample-csv";
      const res = await adminApi().get(url, { responseType: "blob" });
      const blobUrl = URL.createObjectURL(res.data);
      const a = document.createElement("a"); a.href = blobUrl; a.download = "himt_students_sample.csv"; a.click();
      URL.revokeObjectURL(blobUrl);
    } catch (e) { toast.error("Download failed"); }
  };

  const exportInvites = async () => {
    try {
      const origin = window.location.origin;
      const res = await adminApi().get(
        `/admin/tests/${testId}/invites/export-csv?request_host=${encodeURIComponent(origin)}`,
        { responseType: "blob" }
      );
      const url = URL.createObjectURL(res.data);
      const a = document.createElement("a"); a.href = url; a.download = "himt_invites_export.csv"; a.click();
      URL.revokeObjectURL(url);
      toast.success("Invites CSV downloaded");
    } catch (e) { toast.error("Export failed"); }
  };

  const bulkUpload = async (file) => {
    const fd = new FormData(); fd.append("file", file);
    try {
      const { data } = await adminApi().post(`/admin/tests/${testId}/invites/bulk`, fd);
      toast.success(`${data.created} invites generated${data.errors?.length ? `, ${data.errors.length} errors` : ""}.`);
      onChange();
    } catch (e) { toast.error(e?.response?.data?.detail || "Bulk upload failed"); }
  };

  return (
    <div className="mt-6 grid lg:grid-cols-3 gap-6">
      {testMissing && (
        <div className="lg:col-span-3 p-4 border border-amber-300 bg-amber-50 rounded-sm text-sm text-amber-900" data-testid="test-missing-banner">
          <b>The selected test no longer exists.</b> It may have been deleted in another session. Please pick another test from the <i>Tests</i> tab.
        </div>
      )}
      <div className="lg:col-span-1 space-y-4">
        <div className="bg-white border border-slate-200 rounded-sm p-6 h-fit">
          <Overline>Create one-time link</Overline>
          {/* Prominent active-test banner. The admin MUST see which test they
              are creating invites for — the "wrong test in invite" bug
              (Apr 24) happened when this was implicit. */}
          <div
            className="mt-3 px-3 py-2 bg-[#0A2540] text-white rounded-sm flex items-center gap-2"
            data-testid="invite-test-banner"
          >
            <span className="text-[9px] font-mono tracking-widest uppercase opacity-70">For test</span>
            <span className="font-bold text-sm truncate flex-1">{testTitle || "—"}</span>
          </div>
          <div className="space-y-3 mt-4">
            <div>
              <Label>Student name</Label>
              <Input value={name} onChange={(e) => setName(e.target.value)} className="rounded-sm" data-testid="invite-name-input" />
            </div>
            <div>
              <Label>Email</Label>
              <Input type="email" value={email} onChange={(e) => setEmail(e.target.value)} className="rounded-sm" data-testid="invite-email-input" />
            </div>
            <div>
              <div className="flex items-center justify-between">
                <Label>Batch {assignedBatches.length > 0 ? "(required)" : "(optional)"}</Label>
                <button
                  type="button"
                  onClick={() => setShowAddBatches((v) => !v)}
                  className="text-[10px] font-mono tracking-widest uppercase text-[#2563EB] hover:underline"
                  data-testid="toggle-add-batches-btn"
                >
                  {showAddBatches ? "Cancel" : (assignedBatches.length === 0 ? "+ Add batches" : "+ Add more")}
                </button>
              </div>

              {(() => {
                const assignedSet = new Set(assignedBatches || []);
                const otherBatches = (globalBatches || []).filter((b) => !assignedSet.has(b));
                // Show the select whenever ANY batch exists anywhere (this
                // test OR other tests). Admin screenshot case: GME30 only
                // on current test + other batches created on other tests —
                // previously invisible here, now reachable via the
                // "Other batches" group.
                const hasAnyBatch = assignedBatches.length > 0 || otherBatches.length > 0;
                if (!hasAnyBatch) {
                  return (
                    <Input
                      value={batch}
                      onChange={(e) => setBatch(e.target.value)}
                      className="rounded-sm font-mono"
                      placeholder="DNS-2026-A"
                      data-testid="invite-batch-input"
                    />
                  );
                }
                return (
                  <Select
                    value={batch}
                    onValueChange={(val) => {
                      // If the picked batch isn't yet attached to this
                      // test, auto-attach it before selecting. One click.
                      if (assignedSet.has(val)) setBatch(val);
                      else attachAndSelectBatch(val);
                    }}
                  >
                    <SelectTrigger className="rounded-sm font-mono" data-testid="invite-batch-select">
                      <SelectValue placeholder="Pick a batch" />
                    </SelectTrigger>
                    <SelectContent>
                      {assignedBatches.length > 0 && (
                        <>
                          <div className="px-2 pt-1.5 pb-1 text-[9px] font-mono font-bold tracking-widest uppercase text-slate-500">
                            Assigned to this test
                          </div>
                          {assignedBatches.map((b) => (
                            <SelectItem key={`a-${b}`} value={b} data-testid={`batch-option-${b}`}>{b}</SelectItem>
                          ))}
                        </>
                      )}
                      {otherBatches.length > 0 && (
                        <>
                          <div className="px-2 pt-2 pb-1 text-[9px] font-mono font-bold tracking-widest uppercase text-slate-500 border-t border-slate-200 mt-1">
                            Other batches (auto-attach)
                          </div>
                          {otherBatches.map((b) => (
                            <SelectItem
                              key={`o-${b}`}
                              value={b}
                              data-testid={`batch-option-other-${b}`}
                            >
                              {b}
                            </SelectItem>
                          ))}
                        </>
                      )}
                    </SelectContent>
                  </Select>
                );
              })()}

              {assignedBatches.length > 0 ? (
                <p className="text-[10px] text-slate-500 mt-1.5 font-mono uppercase tracking-wider">
                  Assigned to this test · {assignedBatches.length} {assignedBatches.length === 1 ? "batch" : "batches"}
                </p>
              ) : (
                <p className="text-[10px] text-slate-500 mt-1.5 font-mono uppercase tracking-wider">
                  No batches assigned — any label accepted. Tap <b>+ Add batches</b> to restrict.
                </p>
              )}

              {showAddBatches && (
                <div className="mt-3 p-3 border border-slate-300 rounded-sm bg-slate-50" data-testid="add-batches-panel">
                  <Label className="text-[11px]">New batch name(s) — comma or newline separated</Label>
                  <Input
                    value={newBatchesInput}
                    onChange={(e) => setNewBatchesInput(e.target.value)}
                    placeholder="DNS-2026-A, DNS-2026-B"
                    className="rounded-sm font-mono mt-1"
                    data-testid="new-batches-input"
                    onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); saveBatches(); } }}
                  />
                  <div className="flex gap-2 mt-2">
                    <Button
                      type="button"
                      onClick={saveBatches}
                      disabled={savingBatches || !newBatchesInput.trim()}
                      className="bg-[#0A2540] text-white rounded-sm text-xs px-4 py-2 h-8 disabled:opacity-50"
                      data-testid="save-new-batches-btn"
                    >
                      {savingBatches ? "Saving…" : "Save to test"}
                    </Button>
                    <span className="text-[10px] text-slate-500 font-mono self-center">
                      Merges into the test's assigned batches.
                    </span>
                  </div>
                </div>
              )}
            </div>
            <Button onClick={create} disabled={loading} className="w-full bg-[#0A2540] text-white rounded-sm" data-testid="invite-create-btn">
              <LinkIcon size={14} className="mr-1" /> {loading ? "Generating..." : "Generate Link"}
            </Button>
          </div>
        </div>

        <div className="bg-slate-50 border border-slate-200 rounded-sm p-6">
          <Overline>Bulk import</Overline>
          <p className="text-xs text-slate-600 mt-2 leading-relaxed">
            Upload a CSV of students (student_name, email, batch). One-time test links will be generated for each.
          </p>
          <div className="flex flex-wrap gap-2 mt-4">
            <Button variant="outline" onClick={downloadSample} className="rounded-sm" data-testid="download-invite-sample-btn">
              <Download size={14} className="mr-1" /> Sample CSV
            </Button>
            <label className="cursor-pointer">
              <input
                type="file" accept=".csv" className="hidden"
                onChange={(e) => e.target.files[0] && bulkUpload(e.target.files[0])}
                data-testid="bulk-invite-upload-input"
              />
              <span className="inline-flex items-center gap-1 px-3 py-2 bg-[#2563EB] text-white rounded-sm text-sm font-bold">
                <Upload size={14} /> Upload CSV
              </span>
            </label>
          </div>
        </div>

        {invites.length > 0 && (
          <Button variant="outline" onClick={exportInvites} className="w-full rounded-sm" data-testid="export-invites-btn">
            <Download size={14} className="mr-1" /> Export Invites + Links
          </Button>
        )}
      </div>

      <div className="lg:col-span-2">
        {batches.length > 0 && (
          <div className="flex items-center gap-3 mb-3">
            <Label className="text-xs tracking-[0.2em] uppercase font-bold text-slate-500">Filter batch</Label>
            <Select value={batchFilter} onValueChange={setBatchFilter}>
              <SelectTrigger className="w-[220px] rounded-sm" data-testid="batch-filter-select">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all">All batches</SelectItem>
                {batches.map((b) => (
                  <SelectItem key={b} value={b}>{b}</SelectItem>
                ))}
              </SelectContent>
            </Select>
            <span className="text-xs text-slate-500 font-mono">{filtered.length} of {invites.length}</span>
          </div>
        )}
        {!filtered.length ? (
          <EmptyState title="No invites yet" desc="Generated invite links will appear here." />
        ) : (
          <div className="bg-white border border-slate-200 rounded-sm overflow-hidden">
            {selected.size > 0 && (
              <div className="flex items-center justify-between px-4 py-3 bg-[#0A2540] text-white">
                <div className="text-sm font-bold">{selected.size} selected</div>
                <div className="flex items-center gap-2">
                  <Button size="sm" variant="ghost" onClick={() => setSelected(new Set())} className="text-white hover:bg-white/10 rounded-sm" data-testid="clear-selection-btn">Clear</Button>
                  <Button
                    size="sm"
                    onClick={async () => {
                      if (!window.confirm(`Delete ${selected.size} invite(s)? This cannot be undone.`)) return;
                      try {
                        const { data } = await adminApi().post("/admin/invites/bulk-delete", { ids: Array.from(selected) });
                        toast.success(`${data.deleted} invite(s) deleted`);
                        setSelected(new Set());
                        onChange();
                      } catch (e) { toast.error("Delete failed"); }
                    }}
                    className="bg-red-600 text-white hover:bg-red-700 rounded-sm"
                    data-testid="bulk-delete-invites-btn"
                  >
                    <Trash2 size={14} className="mr-1" /> Delete selected
                  </Button>
                </div>
              </div>
            )}
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead className="w-10">
                    <Checkbox
                      checked={filtered.length > 0 && filtered.every((i) => selected.has(i.id))}
                      onCheckedChange={(v) => {
                        if (v) setSelected(new Set(filtered.map((i) => i.id)));
                        else setSelected(new Set());
                      }}
                      data-testid="select-all-invites-checkbox"
                    />
                  </TableHead>
                  <TableHead>Student</TableHead>
                  <TableHead>Email</TableHead>
                  <TableHead>Batch</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead>Action</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {filtered.map((inv) => (
                  <TableRow key={inv.id} className={selected.has(inv.id) ? "bg-slate-50" : ""}>
                    <TableCell>
                      <Checkbox
                        checked={selected.has(inv.id)}
                        onCheckedChange={(v) => {
                          const s = new Set(selected);
                          if (v) s.add(inv.id); else s.delete(inv.id);
                          setSelected(s);
                        }}
                        data-testid={`select-invite-${inv.id}`}
                      />
                    </TableCell>
                    <TableCell className="font-semibold text-[#0A2540]">{inv.student_name}</TableCell>
                    <TableCell className="font-mono text-xs">{inv.email}</TableCell>
                    <TableCell className="font-mono text-xs">{inv.batch || <span className="text-slate-400">—</span>}</TableCell>
                    <TableCell>
                      {inv.is_used
                        ? <Badge className="rounded-sm bg-slate-200 text-slate-700 hover:bg-slate-200">Used</Badge>
                        : <Badge className="rounded-sm bg-green-600 text-white">Active</Badge>}
                    </TableCell>
                    <TableCell>
                      <div className="flex items-center gap-1">
                        <Button size="sm" variant="outline" className="rounded-sm" onClick={() => copy(inv.jwt)} data-testid={`copy-invite-${inv.id}`}>
                          <Copy size={14} className="mr-1" /> Copy Link
                        </Button>
                        <Button
                          size="sm"
                          variant="outline"
                          className="rounded-sm text-red-600 border-red-200"
                          onClick={async () => {
                            if (!window.confirm(`Delete invite for ${inv.student_name}?`)) return;
                            try {
                              await adminApi().delete(`/admin/invites/${inv.id}`);
                              toast.success("Invite deleted");
                              onChange();
                            } catch (e) { toast.error("Delete failed"); }
                          }}
                          data-testid={`delete-invite-${inv.id}`}
                        >
                          <Trash2 size={14} />
                        </Button>
                      </div>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        )}
      </div>
    </div>
  );
}

function AttemptsPanel({ attempts, onOpen, onRefresh, tests = [], allMode = false }) {
  const [selected, setSelected] = useState(new Set());
  const [deleting, setDeleting] = useState(false);
  const [testFilter, setTestFilter] = useState("all");
  const [statusFilter, setStatusFilter] = useState("all");
  const [searchQ, setSearchQ] = useState("");

  // Reset selection whenever the attempts list itself changes identity.
  useEffect(() => { setSelected(new Set()); }, [attempts]);

  // test_id → title map so we can label each row in All-Tests mode.
  const testTitle = (id) => (tests.find((t) => t.id === id)?.title) || "—";

  const filtered = attempts.filter((a) => {
    if (testFilter !== "all" && a.test_id !== testFilter) return false;
    if (statusFilter !== "all" && a.status !== statusFilter) return false;
    if (searchQ) {
      const q = searchQ.toLowerCase();
      if (!(
        (a.student_name || "").toLowerCase().includes(q) ||
        (a.student_email || "").toLowerCase().includes(q) ||
        (a.batch || "").toLowerCase().includes(q)
      )) return false;
    }
    return true;
  });

  const toggle = (id) => {
    const n = new Set(selected);
    if (n.has(id)) n.delete(id); else n.add(id);
    setSelected(n);
  };
  const allSelected = filtered.length > 0 && filtered.every((a) => selected.has(a.id));
  const toggleAll = () => setSelected(allSelected ? new Set() : new Set(filtered.map((a) => a.id)));

  const bulkDelete = async () => {
    const ids = Array.from(selected);
    if (!ids.length) return;
    const ok = window.confirm(
      `Delete ${ids.length} attempt(s)? This also removes all answers, recordings, and 360° scan videos for these candidates. The associated invite links will be reset so the students can retake if re-invited. This cannot be undone.`,
    );
    if (!ok) return;
    setDeleting(true);
    try {
      const { data } = await adminApi().post("/admin/attempts/bulk-delete", { ids });
      toast.success(`Deleted ${data.deleted_attempts} attempt(s), ${data.deleted_answers} answer(s), ${data.reset_tokens} token(s) reset.`);
      setSelected(new Set());
      if (onRefresh) await onRefresh();
    } catch (e) {
      toast.error(e?.response?.data?.detail || "Bulk delete failed");
    } finally {
      setDeleting(false);
    }
  };

  return (
    <div className="mt-6">
      {/* Filter + search toolbar — works in both All-Tests and single-test
          modes. Test filter is only visible in All mode (single mode is
          already scoped). */}
      <div className="mb-4 bg-white border border-slate-200 rounded-sm p-3 flex flex-wrap items-center gap-3">
        <Input
          placeholder="Search name, email, batch…"
          value={searchQ}
          onChange={(e) => setSearchQ(e.target.value)}
          className="w-64 rounded-sm font-mono"
          data-testid="attempts-search-input"
        />
        {allMode && (
          <>
            <span className="text-[10px] font-mono font-bold tracking-widest uppercase text-slate-500">Test</span>
            <Select value={testFilter} onValueChange={setTestFilter}>
              <SelectTrigger className="w-64 rounded-sm font-mono" data-testid="attempts-test-filter">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all">All tests</SelectItem>
                {tests.map((t) => <SelectItem key={t.id} value={t.id}>{t.title}</SelectItem>)}
              </SelectContent>
            </Select>
          </>
        )}
        <span className="text-[10px] font-mono font-bold tracking-widest uppercase text-slate-500">Status</span>
        <Select value={statusFilter} onValueChange={setStatusFilter}>
          <SelectTrigger className="w-40 rounded-sm font-mono" data-testid="attempts-status-filter">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">All</SelectItem>
            <SelectItem value="in_progress">In progress</SelectItem>
            <SelectItem value="submitted">Submitted</SelectItem>
            <SelectItem value="grading">Grading</SelectItem>
            <SelectItem value="graded">Graded</SelectItem>
          </SelectContent>
        </Select>
        <div className="ml-auto text-xs font-mono text-slate-500">
          Showing <b className="text-[#0A2540]">{filtered.length}</b> of {attempts.length}
        </div>
      </div>

      {!attempts.length && (
        <EmptyState
          title="No attempts yet"
          desc={allMode
            ? "No candidate has taken any test yet. Create an invite to begin."
            : "Attempts from invited students will appear here."}
        />
      )}

      {attempts.length > 0 && (
      <>
      {selected.size > 0 && (
        <div className="mb-3 flex items-center justify-between bg-red-50 border border-red-200 rounded-sm px-4 py-2">
          <span className="text-sm text-red-800 font-mono" data-testid="bulk-selection-banner">
            {selected.size} selected
          </span>
          <div className="flex items-center gap-2">
            <Button variant="ghost" size="sm" onClick={() => setSelected(new Set())} className="rounded-sm text-slate-600" data-testid="bulk-clear-btn">
              Clear
            </Button>
            <Button
              size="sm"
              onClick={bulkDelete}
              disabled={deleting}
              className="bg-red-600 hover:bg-red-700 text-white rounded-sm"
              data-testid="bulk-delete-attempts-btn"
            >
              <Trash2 size={14} className="mr-1.5" />
              {deleting ? "Deleting..." : `Delete ${selected.size} attempt(s)`}
            </Button>
          </div>
        </div>
      )}
      <div className="bg-white border border-slate-200 rounded-sm overflow-hidden">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead className="w-10">
                <Checkbox
                  checked={allSelected}
                  onCheckedChange={toggleAll}
                  data-testid="select-all-attempts"
                  aria-label="Select all attempts"
                />
              </TableHead>
              <TableHead>Student</TableHead>
              {allMode && <TableHead>Test</TableHead>}
              <TableHead>Status</TableHead>
              <TableHead className="font-mono">AI</TableHead>
              <TableHead className="font-mono">Human</TableHead>
              <TableHead className="font-mono">Final</TableHead>
              <TableHead className="font-mono">Flags</TableHead>
              <TableHead>Submitted</TableHead>
              <TableHead></TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {filtered.map((a) => (
              <TableRow key={a.id} data-state={selected.has(a.id) ? "selected" : undefined}>
                <TableCell>
                  <Checkbox
                    checked={selected.has(a.id)}
                    onCheckedChange={() => toggle(a.id)}
                    data-testid={`select-attempt-${a.id}`}
                    aria-label={`Select attempt for ${a.student_name}`}
                  />
                </TableCell>
                <TableCell>
                  <div className="font-bold text-[#0A2540]">{a.student_name}</div>
                  <div className="text-xs text-slate-500 font-mono">{a.student_email}</div>
                </TableCell>
                {allMode && (
                  <TableCell>
                    <div className="text-xs font-mono text-slate-600 max-w-[180px] truncate" title={testTitle(a.test_id)}>
                      {testTitle(a.test_id)}
                    </div>
                    {a.batch && <div className="text-[10px] font-mono text-slate-400">{a.batch}</div>}
                  </TableCell>
                )}
                <TableCell>
                  <Badge className={`rounded-sm ${a.status === "graded" ? "bg-[#0A2540] text-white" : a.status === "submitted" ? "bg-[#2563EB] text-white" : "bg-slate-200 text-slate-700"}`}>
                    {a.status}
                  </Badge>
                </TableCell>
                <TableCell className="font-mono">{a.ai_total_score ?? "—"}</TableCell>
                <TableCell className="font-mono">{a.human_total_score ?? "—"}</TableCell>
                <TableCell className="font-mono font-bold">{a.final_score ?? "—"}</TableCell>
                <TableCell className="font-mono">
                  <span className={(a.proctoring_flags?.length || 0) > 3 ? "text-red-600 font-bold" : ""}>
                    {a.proctoring_flags?.length || 0}
                  </span>
                </TableCell>
                <TableCell className="text-xs text-slate-500">{a.submitted_at ? fmtIST(a.submitted_at) : "—"}</TableCell>
                <TableCell className="text-right">
                  <Button size="sm" className="bg-[#0A2540] text-white rounded-sm" onClick={() => onOpen(a)} data-testid={`grade-attempt-${a.id}`}>
                    <Bot size={14} className="mr-1" /> Grade
                  </Button>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
      </>
      )}
    </div>
  );
}

function RanksheetPanel({ testId, ranksheet: fallback, activeTest, onReload }) {
  const [batch, setBatch] = useState("all");
  const [data, setData] = useState(fallback || null);
  const [loading, setLoading] = useState(false);

  const batches = activeTest?.batches || [];

  // Initial data comes from parent; switching batch re-fetches scoped view.
  useEffect(() => { setData(fallback); }, [fallback]);

  const refetch = async (b = batch) => {
    if (!testId) return;
    setLoading(true);
    try {
      const url = b && b !== "all"
        ? `/admin/tests/${testId}/ranksheet?batch=${encodeURIComponent(b)}`
        : `/admin/tests/${testId}/ranksheet`;
      const rs = await adminApi().get(url);
      setData(rs.data);
    } catch (e) {
      toast.error("Failed to load rank sheet");
    } finally { setLoading(false); }
  };

  useEffect(() => {
    if (batch === "all") { setData(fallback); return; }
    refetch(batch);
    /* eslint-disable-next-line */
  }, [batch]);

  const downloadFile = async (format) => {
    if (!testId) return;
    const token = localStorage.getItem("himt_admin_token");
    const qs = new URLSearchParams();
    if (batch && batch !== "all") qs.set("batch", batch);
    const url = `${API}/admin/tests/${testId}/ranksheet/export.${format}?${qs.toString()}`;
    try {
      const res = await fetch(url, { headers: { Authorization: `Bearer ${token}` } });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const blob = await res.blob();
      const href = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = href;
      const suffix = batch && batch !== "all" ? `_${batch}` : "";
      a.download = `himt_ranksheet${suffix}.${format === "xlsx" ? "xlsx" : "html"}`;
      a.click();
      setTimeout(() => URL.revokeObjectURL(href), 2000);
      if (format === "pdf") {
        toast.success("Ranksheet downloaded. Open the file → your browser auto-prints → Save as PDF.");
      } else {
        toast.success("Excel ranksheet downloaded.");
      }
    } catch (e) {
      toast.error("Download failed");
    }
  };

  const disqualify = async (row) => {
    const reason = window.prompt(
      `Disqualify ${row.student_name}?\n\nEnter a reason (will appear on the ranksheet):`,
      ""
    );
    if (!reason || reason.trim().length < 3) return;
    try {
      await adminApi().post(`/admin/attempts/${row.attempt_id}/disqualify`, { reason: reason.trim() });
      toast.success(`${row.student_name} marked as disqualified.`);
      await refetch();
      if (onReload) onReload();
    } catch (e) {
      toast.error(e?.response?.data?.detail || "Disqualify failed");
    }
  };

  const reinstate = async (row) => {
    if (!window.confirm(`Reinstate ${row.student_name}? Their rank will be restored.`)) return;
    try {
      await adminApi().post(`/admin/attempts/${row.attempt_id}/reinstate`);
      toast.success(`${row.student_name} reinstated.`);
      await refetch();
      if (onReload) onReload();
    } catch (e) {
      toast.error(e?.response?.data?.detail || "Reinstate failed");
    }
  };

  if (!data || !data.rows?.length) {
    return (
      <div className="mt-6 space-y-4">
        <RankToolbar
          batch={batch} setBatch={setBatch} batches={batches}
          onExportXlsx={() => downloadFile("xlsx")}
          onExportPdf={() => downloadFile("pdf")}
          disabled
        />
        <EmptyState title="Rank sheet empty" desc="Grades will surface here after attempts are submitted & evaluated." />
      </div>
    );
  }

  return (
    <div className="mt-6 space-y-4">
      <RankToolbar
        batch={batch} setBatch={setBatch} batches={batches}
        onExportXlsx={() => downloadFile("xlsx")}
        onExportPdf={() => downloadFile("pdf")}
      />
      <div className="bg-white border border-slate-200 rounded-sm overflow-hidden" data-testid="ranksheet-table">
        <div className="flex items-center justify-between p-5 border-b border-slate-200">
          <div>
            <Overline>DNS Eligibility Rank Sheet {batch !== "all" && <span className="text-[#2563EB]">· {batch}</span>}</Overline>
            {data.has_human_scores ? (
              <>
                <div className="font-display font-black text-[#0A2540] text-2xl tracking-tight mt-1">
                  Formula: Final = AI × 0.4 + Human × 0.6
                </div>
                <div className="text-xs font-mono text-slate-500 mt-1">
                  Rank sorted by combined final score · Disqualified candidates forced to bottom.
                </div>
              </>
            ) : (
              <>
                <div className="font-display font-black text-[#0A2540] text-2xl tracking-tight mt-1">
                  Ranking by AI Score <span className="text-base font-mono text-amber-600">(Human grading pending)</span>
                </div>
                <div className="text-xs font-mono text-slate-500 mt-1">
                  Ranks will update to Final = AI × 0.4 + Human × 0.6 once human grading is complete.
                </div>
              </>
            )}
          </div>
          {loading && <span className="text-xs font-mono text-slate-400">Loading…</span>}
        </div>
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead className="w-16 font-mono">Rank</TableHead>
              <TableHead>Candidate</TableHead>
              <TableHead className="font-mono">AI</TableHead>
              <TableHead className="font-mono">Human</TableHead>
              <TableHead className="font-mono">
                {data.has_human_scores ? "Final" : "Score (AI)"}
              </TableHead>
              <TableHead className="font-mono">Max</TableHead>
              <TableHead>Status</TableHead>
              <TableHead className="text-right">Action</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {data.rows.map((r) => (
              <TableRow
                key={r.attempt_id}
                data-testid={`rank-row-${r.attempt_id}`}
                className={r.disqualified ? "bg-red-50 hover:bg-red-100" : ""}
              >
                <TableCell className="font-mono font-black">
                  {r.disqualified
                    ? <Badge className="rounded-sm bg-red-600 text-white" data-testid={`dq-badge-${r.attempt_id}`}>DQ</Badge>
                    : (r.rank ? <span className="text-[#0A2540]">#{r.rank}</span> : "—")}
                </TableCell>
                <TableCell>
                  <div className={`font-bold ${r.disqualified ? "text-red-900 line-through" : "text-[#0A2540]"}`}>
                    {r.student_name}
                  </div>
                  <div className="text-xs font-mono text-slate-500">{r.email}</div>
                  {r.disqualified && r.disqualified_reason && (
                    <div className="mt-1 text-xs font-mono text-red-700">
                      Reason: <i>{r.disqualified_reason}</i>
                    </div>
                  )}
                </TableCell>
                <TableCell className="font-mono">{r.ai_score ?? "—"}</TableCell>
                <TableCell className="font-mono">{r.human_score ?? "—"}</TableCell>
                <TableCell className={`font-mono font-black ${r.disqualified ? "text-red-700" : "text-[#2563EB]"}`}>
                  {r.disqualified ? "—" : (r.final_score ?? r.effective_score ?? "—")}
                </TableCell>
                <TableCell className="font-mono text-slate-500">{r.max_possible}</TableCell>
                <TableCell>
                  {r.disqualified
                    ? <Badge className="rounded-sm bg-red-600 text-white">DISQUALIFIED</Badge>
                    : <Badge className={`rounded-sm ${r.status === "graded" ? "bg-[#0A2540] text-white" : "bg-slate-200 text-slate-700"}`}>{r.status}</Badge>}
                </TableCell>
                <TableCell className="text-right">
                  {r.disqualified ? (
                    <Button
                      size="sm" variant="outline"
                      className="rounded-sm border-slate-300 text-xs"
                      onClick={() => reinstate(r)}
                      data-testid={`reinstate-btn-${r.attempt_id}`}
                    >
                      Reinstate
                    </Button>
                  ) : (
                    <Button
                      size="sm" variant="outline"
                      className="rounded-sm border-red-300 text-red-600 hover:bg-red-50 text-xs"
                      onClick={() => disqualify(r)}
                      data-testid={`disqualify-btn-${r.attempt_id}`}
                    >
                      <Ban size={12} className="mr-1" /> Disqualify
                    </Button>
                  )}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
    </div>
  );
}

function RankToolbar({ batch, setBatch, batches, onExportXlsx, onExportPdf, disabled }) {
  return (
    <div className="flex items-center justify-between bg-white border border-slate-200 rounded-sm p-3">
      <div className="flex items-center gap-3">
        <span className="text-xs tracking-[0.2em] uppercase font-bold text-slate-500 font-mono">Batch</span>
        <Select value={batch} onValueChange={setBatch}>
          <SelectTrigger className="w-56 rounded-sm font-mono" data-testid="ranksheet-batch-select">
            <SelectValue placeholder="All batches" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">All batches</SelectItem>
            {batches.map((b) => <SelectItem key={b} value={b}>{b}</SelectItem>)}
          </SelectContent>
        </Select>
      </div>
      <div className="flex items-center gap-2">
        <Button
          variant="outline" size="sm" className="rounded-sm"
          onClick={onExportXlsx}
          disabled={disabled}
          data-testid="ranksheet-export-xlsx"
        >
          <FileSpreadsheet size={14} className="mr-1.5" /> Excel
        </Button>
        <Button
          variant="outline" size="sm" className="rounded-sm"
          onClick={onExportPdf}
          disabled={disabled}
          data-testid="ranksheet-export-pdf"
        >
          <FileText size={14} className="mr-1.5" /> PDF
        </Button>
      </div>
    </div>
  );
}

function EmptyState({ title, desc }) {
  return (
    <div className="mt-6 border border-dashed border-slate-300 bg-white rounded-sm p-16 text-center">
      <div className="font-display font-bold text-[#0A2540] text-xl tracking-tight">{title}</div>
      <p className="text-slate-500 text-sm mt-2">{desc}</p>
    </div>
  );
}

function LiveMonitorPanel({ testId }) {
  const [data, setData] = useState(null);
  const [autoRefresh, setAutoRefresh] = useState(true);
  const [lastUpdate, setLastUpdate] = useState(null);
  const [transport, setTransport] = useState("connecting"); // 'websocket' | 'polling' | 'connecting'
  const wsRef = useRef(null);
  const pollIvRef = useRef(null);

  useEffect(() => {
    if (!testId) return;
    let alive = true;

    const startPolling = () => {
      if (pollIvRef.current) return;
      setTransport("polling");
      const fetchData = async () => {
        try {
          const { data } = await adminApi().get(`/admin/tests/${testId}/live-progress`);
          if (alive) { setData(data); setLastUpdate(new Date()); }
        } catch (e) {}
      };
      fetchData();
      pollIvRef.current = setInterval(fetchData, 4000);
    };

    const stopPolling = () => {
      if (pollIvRef.current) { clearInterval(pollIvRef.current); pollIvRef.current = null; }
    };

    if (!autoRefresh) {
      stopPolling();
      if (wsRef.current) { try { wsRef.current.close(); } catch (e) {} wsRef.current = null; }
      return () => { alive = false; };
    }

    // Try WebSocket first
    const token = localStorage.getItem("himt_admin_token");
    if (!token) {
      startPolling();
      return () => { alive = false; stopPolling(); };
    }

    try {
      const wsBase = API.replace(/^http/, "ws").replace(/\/api$/, "");
      const wsUrl = `${wsBase}/api/ws/admin/live-progress/${testId}?token=${encodeURIComponent(token)}`;
      const ws = new WebSocket(wsUrl);
      wsRef.current = ws;
      setTransport("connecting");

      const fallbackTimer = setTimeout(() => {
        if (ws.readyState !== WebSocket.OPEN) {
          try { ws.close(); } catch (e) {}
          if (alive) startPolling();
        }
      }, 4000);

      ws.onopen = () => { setTransport("websocket"); };
      ws.onmessage = (ev) => {
        try {
          const payload = JSON.parse(ev.data);
          if (alive) { setData(payload); setLastUpdate(new Date()); }
        } catch (e) {}
      };
      ws.onerror = () => {};
      ws.onclose = () => {
        clearTimeout(fallbackTimer);
        if (alive && autoRefresh) startPolling();
      };

      return () => {
        alive = false;
        clearTimeout(fallbackTimer);
        try { ws.close(); } catch (e) {}
        wsRef.current = null;
        stopPolling();
      };
    } catch (e) {
      startPolling();
      return () => { alive = false; stopPolling(); };
    }
  }, [testId, autoRefresh]);

  if (!testId) return <EmptyState title="Select a test" desc="Pick an active test above." />;
  if (!data) return <div className="p-10 text-slate-500">Loading live monitor…</div>;

  const rows = data.rows || [];
  const active = rows.filter((r) => r.status === "in_progress");
  const grading = rows.filter((r) => r.status === "grading");
  const submitted = rows.filter((r) => r.status === "submitted");

  return (
    <div className="mt-6 space-y-5" data-testid="live-monitor-panel">
      {/* Toolbar */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-3">
          <Badge className="rounded-sm bg-[#E11D48] text-white" data-testid="live-active-badge">
            <span className="h-2 w-2 rounded-full bg-white recording-pulse mr-1.5 inline-block" />
            {active.length} Live Now
          </Badge>
          <Badge className="rounded-sm bg-[#2563EB] text-white">{grading.length} Grading</Badge>
          <Badge className="rounded-sm bg-slate-200 text-slate-700 hover:bg-slate-200">{submitted.length} Submitted</Badge>
        </div>
        <div className="flex items-center gap-3 text-xs font-mono text-slate-500">
          {transport === "websocket" && (
            <span className="flex items-center gap-1 text-emerald-600" data-testid="live-transport-ws">
              <span className="h-1.5 w-1.5 rounded-full bg-emerald-500 recording-pulse inline-block" />
              WS · Real-time
            </span>
          )}
          {transport === "polling" && (
            <span className="text-amber-600" data-testid="live-transport-poll">Polling · 4s</span>
          )}
          {transport === "connecting" && (
            <span className="text-slate-400" data-testid="live-transport-connecting">Connecting…</span>
          )}
          {lastUpdate && <span>Updated {fmtISTTime(lastUpdate.toISOString())} IST</span>}
          <Button variant="outline" size="sm" onClick={() => setAutoRefresh(!autoRefresh)} className="rounded-sm" data-testid="toggle-autorefresh-btn">
            {autoRefresh ? "Pause" : "Resume"} Auto-refresh
          </Button>
        </div>
      </div>

      {/* Live active cards */}
      {active.length > 0 && (
        <div>
          <Overline>Currently Taking Test</Overline>
          <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-4 mt-3">
            {active.map((r) => (
              <LiveCard key={r.attempt_id} row={r} />
            ))}
          </div>
        </div>
      )}

      {/* Grading */}
      {grading.length > 0 && (
        <div>
          <Overline>Background Grading</Overline>
          <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-4 mt-3">
            {grading.map((r) => (
              <LiveCard key={r.attempt_id} row={r} />
            ))}
          </div>
        </div>
      )}

      {active.length === 0 && grading.length === 0 && (
        <EmptyState title="No live activity" desc="When students start taking the test, they will appear here in real-time." />
      )}

      {/* Recently submitted */}
      {submitted.length > 0 && (
        <div>
          <Overline>Recently Submitted</Overline>
          <div className="mt-3 bg-white border border-slate-200 rounded-sm overflow-hidden">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Student</TableHead>
                  <TableHead>Batch</TableHead>
                  <TableHead className="font-mono">Answered</TableHead>
                  <TableHead className="font-mono">Flags</TableHead>
                  <TableHead>Submitted</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {submitted.slice(0, 10).map((r) => (
                  <TableRow key={r.attempt_id}>
                    <TableCell className="font-semibold text-[#0A2540]">{r.student_name}</TableCell>
                    <TableCell className="font-mono text-xs">{r.batch || "—"}</TableCell>
                    <TableCell className="font-mono">{r.answered_count}/{r.total_questions}</TableCell>
                    <TableCell className="font-mono">{r.proctoring_flags_count}</TableCell>
                    <TableCell className="text-xs text-slate-500">
                      {r.last_activity_at ? fmtISTTime(r.last_activity_at) : "—"}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        </div>
      )}
    </div>
  );
}

function LiveCard({ row }) {
  const progress = row.total_questions
    ? Math.round(((row.answered_count || 0) / row.total_questions) * 100)
    : 0;
  const isStalled = row.seconds_since_activity > 30;
  const fmtTime = (s) => {
    const m = Math.floor(s / 60);
    const sec = s % 60;
    return `${String(m).padStart(2, "0")}:${String(sec).padStart(2, "0")}`;
  };
  const statusTone =
    row.status === "in_progress" ? "border-[#E11D48]" :
    row.status === "grading" ? "border-[#2563EB]" :
    "border-slate-200";
  return (
    <div className={`bg-white border-2 rounded-sm p-4 ${statusTone}`} data-testid={`live-card-${row.attempt_id}`}>
      <div className="flex items-start justify-between">
        <div>
          <div className="font-bold text-[#0A2540]">{row.student_name}</div>
          <div className="text-xs font-mono text-slate-500 mt-0.5">{row.email}</div>
          {row.batch && <Badge variant="outline" className="rounded-sm font-mono text-[10px] mt-1.5">{row.batch}</Badge>}
        </div>
        {row.status === "in_progress" && (
          <div className="flex items-center gap-1">
            <span className="h-2 w-2 rounded-full bg-red-500 recording-pulse" />
            <span className="text-[10px] tracking-[0.2em] font-bold text-red-600 font-mono">LIVE</span>
          </div>
        )}
        {row.status === "grading" && (
          <Badge className="rounded-sm bg-[#2563EB] text-white text-[10px]">GRADING</Badge>
        )}
      </div>

      <div className="mt-4 space-y-2">
        <div className="flex justify-between text-xs font-mono">
          <span className="text-slate-500">Progress</span>
          <span className="font-bold">{row.answered_count}/{row.total_questions}</span>
        </div>
        <Progress value={progress} className="h-1.5 rounded-sm" />
      </div>

      <div className="mt-4 grid grid-cols-3 gap-2 text-xs font-mono">
        <div>
          <div className="text-slate-500 text-[10px] tracking-wide uppercase">Elapsed</div>
          <div className="font-bold text-[#0A2540]">{fmtTime(row.elapsed_seconds)}</div>
        </div>
        <div>
          <div className="text-slate-500 text-[10px] tracking-wide uppercase">Idle</div>
          <div className={`font-bold ${isStalled ? "text-red-600" : "text-[#0A2540]"}`}>{fmtTime(row.seconds_since_activity)}</div>
        </div>
        <div>
          <div className="text-slate-500 text-[10px] tracking-wide uppercase">Flags</div>
          <div className={`font-bold ${row.proctoring_flags_count > 3 ? "text-red-600" : "text-[#0A2540]"}`}>{row.proctoring_flags_count}</div>
        </div>
      </div>

      <div className="mt-3 flex items-center gap-2 text-[10px] tracking-[0.2em] uppercase font-bold">
        {row.id_verified
          ? <span className="text-green-600"><CheckCircle2 size={10} className="inline" /> ID Verified</span>
          : <span className="text-amber-600">ID Pending</span>}
        {isStalled && <span className="text-red-600">· Stalled</span>}
        {row.network && <NetQualityDot net={row.network} />}
      </div>
    </div>
  );
}

function NetQualityDot({ net }) {
  const q = net?.quality || "good";
  const palette = {
    good: { bg: "bg-emerald-50", text: "text-emerald-700", border: "border-emerald-200", dot: "bg-emerald-500", label: "Net OK" },
    fair: { bg: "bg-amber-50", text: "text-amber-700", border: "border-amber-200", dot: "bg-amber-500", label: "Net Fair" },
    poor: { bg: "bg-red-50", text: "text-red-700", border: "border-red-200", dot: "bg-red-500", label: "Net Poor" },
  }[q] || null;
  if (!palette) return null;
  const Icon = q === "poor" ? WifiOff : Wifi;
  const tooltip = `${palette.label}${net?.ping_ms != null ? ` · ${net.ping_ms}ms` : ""}${net?.downlink_mbps != null ? ` · ${net.downlink_mbps}Mbps` : ""}${net?.effective_type ? ` · ${net.effective_type}` : ""}`;
  return (
    <span
      className={`inline-flex items-center gap-1 px-1.5 py-0.5 rounded-sm border ${palette.bg} ${palette.text} ${palette.border} tracking-normal normal-case text-[10px] font-mono font-bold`}
      title={tooltip}
      data-testid={`net-quality-${q}`}
    >
      <span className={`h-1.5 w-1.5 rounded-full ${palette.dot}`} />
      <Icon size={10} /> {palette.label}
    </span>
  );
}
