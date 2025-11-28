import React, { useState, useEffect } from 'react';
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import './App.css';
import { Toaster } from './components/ui/sonner';

// Auth
import Login from './pages/auth/Login';

// Admin
import AdminDashboard from './pages/admin/Dashboard';
import QuestionBanks from './pages/admin/QuestionBanks';
import QuestionBankDetail from './pages/admin/QuestionBankDetail';
import CreateQuestion from './pages/admin/CreateQuestion';
import GenerateAIQuestions from './pages/admin/GenerateAIQuestions';
import Tests from './pages/admin/Tests';
import CreateTest from './pages/admin/CreateTest';
import CreateUser from './pages/admin/CreateUser';
import TestDetail from './pages/admin/TestDetail';
import Users from './pages/admin/Users';
import Analytics from './pages/admin/Analytics';
import AuditLogs from './pages/admin/AuditLogs';

// User
import UserDashboard from './pages/user/Dashboard';
import TakeTest from './pages/user/TakeTest';
import TestResults from './pages/user/TestResults';

// Other
import NotFound from './pages/NotFound';

// Protected Route Component
const ProtectedRoute = ({ children, adminOnly = false, user, loading }) => {
  if (loading) return <div className="min-h-screen flex items-center justify-center">Loading...</div>;
  if (!user) return <Navigate to="/login" />;
  if (adminOnly && user.role !== 'admin' && user.role !== 'super_admin') return <Navigate to="/dashboard" />;
  return children;
};

function App() {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    // Load initial user from localStorage on mount
    const token = localStorage.getItem('token');
    const userData = localStorage.getItem('user');
    const initialUser = token && userData ? JSON.parse(userData) : null;
    setUser(initialUser);
    setLoading(false);
  }, []);

  if (loading) {
    return <div className="min-h-screen flex items-center justify-center">Loading...</div>;
  }

  return (
    <>
      <BrowserRouter>
        <Routes>
          <Route path="/login" element={user ? <Navigate to="/dashboard" /> : <Login setUser={setUser} />} />
          
          {/* Admin Routes */}
          <Route path="/admin" element={<ProtectedRoute adminOnly user={user} loading={loading}><AdminDashboard /></ProtectedRoute>} />
          <Route path="/admin/question-banks" element={<ProtectedRoute adminOnly user={user} loading={loading}><QuestionBanks /></ProtectedRoute>} />
          <Route path="/admin/question-banks/:bankId" element={<ProtectedRoute adminOnly user={user} loading={loading}><QuestionBankDetail /></ProtectedRoute>} />
          <Route path="/admin/questions/create" element={<ProtectedRoute adminOnly user={user} loading={loading}><CreateQuestion /></ProtectedRoute>} />
          <Route path="/admin/questions/generate-ai" element={<ProtectedRoute adminOnly user={user} loading={loading}><GenerateAIQuestions /></ProtectedRoute>} />
          <Route path="/admin/tests" element={<ProtectedRoute adminOnly user={user} loading={loading}><Tests /></ProtectedRoute>} />
          <Route path="/admin/tests/create" element={<ProtectedRoute adminOnly user={user} loading={loading}><CreateTest /></ProtectedRoute>} />
          <Route path="/admin/tests/:testId" element={<ProtectedRoute adminOnly user={user} loading={loading}><TestDetail /></ProtectedRoute>} />
          <Route path="/admin/users" element={<ProtectedRoute adminOnly user={user} loading={loading}><Users /></ProtectedRoute>} />
          <Route path="/admin/users/create" element={<ProtectedRoute adminOnly user={user} loading={loading}><CreateUser /></ProtectedRoute>} />
          <Route path="/admin/analytics" element={<ProtectedRoute adminOnly user={user} loading={loading}><Analytics /></ProtectedRoute>} />
          <Route path="/admin/audit-logs" element={<ProtectedRoute adminOnly user={user} loading={loading}><AuditLogs /></ProtectedRoute>} />
          
          {/* User Routes */}
          <Route path="/dashboard" element={
            <ProtectedRoute user={user} loading={loading}>
              {(user?.role === 'admin' || user?.role === 'super_admin') ? <Navigate to="/admin" /> : <UserDashboard />}
            </ProtectedRoute>
          } />
          <Route path="/test/:testId" element={<ProtectedRoute user={user} loading={loading}><TakeTest /></ProtectedRoute>} />
          <Route path="/results/:attemptId" element={<ProtectedRoute user={user} loading={loading}><TestResults /></ProtectedRoute>} />
          
          <Route path="/" element={<Navigate to="/dashboard" />} />
          <Route path="*" element={<NotFound />} />
        </Routes>
      </BrowserRouter>
      <Toaster position="top-right" />
    </>
  );
}

export default App;