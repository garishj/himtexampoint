import React, { useState, useEffect } from 'react';
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import './App.css';
import { Toaster } from './components/ui/sonner';

// Auth
import Login from './pages/auth/Login';
import Register from './pages/auth/Register';

// Admin
import AdminDashboard from './pages/admin/Dashboard';
import QuestionBanks from './pages/admin/QuestionBanks';
import QuestionBankDetail from './pages/admin/QuestionBankDetail';
import CreateQuestion from './pages/admin/CreateQuestion';
import Tests from './pages/admin/Tests';
import CreateTest from './pages/admin/CreateTest';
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
  if (adminOnly && user.role !== 'admin') return <Navigate to="/dashboard" />;
  return children;
};

function App() {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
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
          <Route path="/register" element={user ? <Navigate to="/dashboard" /> : <Register setUser={setUser} />} />
          
          {/* Admin Routes */}
          <Route path="/admin" element={<ProtectedRoute adminOnly><AdminDashboard /></ProtectedRoute>} />
          <Route path="/admin/question-banks" element={<ProtectedRoute adminOnly><QuestionBanks /></ProtectedRoute>} />
          <Route path="/admin/question-banks/:bankId" element={<ProtectedRoute adminOnly><QuestionBankDetail /></ProtectedRoute>} />
          <Route path="/admin/questions/create" element={<ProtectedRoute adminOnly><CreateQuestion /></ProtectedRoute>} />
          <Route path="/admin/tests" element={<ProtectedRoute adminOnly><Tests /></ProtectedRoute>} />
          <Route path="/admin/tests/create" element={<ProtectedRoute adminOnly><CreateTest /></ProtectedRoute>} />
          <Route path="/admin/tests/:testId" element={<ProtectedRoute adminOnly><TestDetail /></ProtectedRoute>} />
          <Route path="/admin/users" element={<ProtectedRoute adminOnly><Users /></ProtectedRoute>} />
          <Route path="/admin/analytics" element={<ProtectedRoute adminOnly><Analytics /></ProtectedRoute>} />
          <Route path="/admin/audit-logs" element={<ProtectedRoute adminOnly><AuditLogs /></ProtectedRoute>} />
          
          {/* User Routes */}
          <Route path="/dashboard" element={
            <ProtectedRoute>
              {user?.role === 'admin' ? <Navigate to="/admin" /> : <UserDashboard />}
            </ProtectedRoute>
          } />
          <Route path="/test/:testId" element={<ProtectedRoute><TakeTest /></ProtectedRoute>} />
          <Route path="/results/:attemptId" element={<ProtectedRoute><TestResults /></ProtectedRoute>} />
          
          <Route path="/" element={<Navigate to="/dashboard" />} />
          <Route path="*" element={<NotFound />} />
        </Routes>
      </BrowserRouter>
      <Toaster position="top-right" />
    </>
  );
}

export default App;