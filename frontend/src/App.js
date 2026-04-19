import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";
import "./App.css";
import { Toaster } from "sonner";

import LandingPage from "./pages/LandingPage";
import AdminLogin from "./pages/AdminLogin";
import AdminDashboard from "./pages/AdminDashboard";
import AdminAttemptGrade from "./pages/AdminAttemptGrade";
import StudentGate from "./pages/StudentGate";
import EnvironmentCheck from "./pages/EnvironmentCheck";
import LiveTest from "./pages/LiveTest";
import TestComplete from "./pages/TestComplete";
import MobileEnvScan from "./pages/MobileEnvScan";

const RequireAdmin = ({ children }) => {
  const t = localStorage.getItem("himt_admin_token");
  if (!t) return <Navigate to="/admin/login" replace />;
  return children;
};

function App() {
  return (
    <div className="App">
      <Toaster position="top-right" richColors />
      <BrowserRouter>
        <Routes>
          <Route path="/" element={<LandingPage />} />
          <Route path="/admin/login" element={<AdminLogin />} />
          <Route path="/admin" element={<RequireAdmin><AdminDashboard /></RequireAdmin>} />
          <Route path="/admin/attempts/:attemptId" element={<RequireAdmin><AdminAttemptGrade /></RequireAdmin>} />
          <Route path="/exam/:token" element={<StudentGate />} />
          <Route path="/exam/:token/env" element={<EnvironmentCheck />} />
          <Route path="/exam/:token/live" element={<LiveTest />} />
          <Route path="/exam/:token/complete" element={<TestComplete />} />
          <Route path="/env-scan/:handoffToken" element={<MobileEnvScan />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </BrowserRouter>
    </div>
  );
}

export default App;
