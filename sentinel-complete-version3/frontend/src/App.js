import React from 'react';
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import { AuthProvider, useAuth } from './hooks/useAuth';
import { useBiometric } from './hooks/useBiometric';
import { useState, useCallback, useMemo } from 'react';
import Sidebar from './components/Sidebar';
import Login from './pages/Login';
import Overview from './pages/Overview';
import TxFeed from './pages/TxFeed';
import FraudGraph from './pages/FraudGraph';
import XAIPanel from './pages/XAIPanel';
import KYCPage from './pages/KYCPage';
import BiometricPage from './pages/BiometricPage';
import './index.css';

// Spinner CSS global
const spinKeyframes = `
  @keyframes spin { to { transform: rotate(360deg); } }
  @keyframes blink { 0%,100% { opacity:1; } 50% { opacity:0; } }
`;

function ProtectedLayout() {
  const { user } = useAuth();
  const [bioScore, setBioScore] = useState(null);

  const sessionId = useMemo(() => user ? `soc-${user.id?.slice(0, 8)}` : null, [user]);
  const onScore = useCallback((data) => setBioScore(data), []);
  useBiometric(sessionId, onScore);

  if (!user) return <Navigate to="/login" replace />;

  return (
    <div style={{ display: 'flex', minHeight: '100vh' }}>
      <Sidebar biometricScore={bioScore} />
      <main style={{ marginLeft: 200, flex: 1, minHeight: '100vh', background: 'var(--bg-void)' }}>
        <Routes>
          <Route path="/"          element={<Overview />} />
          <Route path="/feed"      element={<TxFeed />} />
          <Route path="/graph"     element={<FraudGraph />} />
          <Route path="/xai"       element={<XAIPanel />} />
          <Route path="/kyc"       element={<KYCPage />} />
          <Route path="/biometric" element={<BiometricPage />} />
          <Route path="*"          element={<Navigate to="/" replace />} />
        </Routes>
      </main>
    </div>
  );
}

export default function App() {
  return (
    <>
      <style>{spinKeyframes}</style>
      <AuthProvider>
        <BrowserRouter>
          <Routes>
            <Route path="/login" element={<LoginGuard />} />
            <Route path="/*"     element={<ProtectedLayout />} />
          </Routes>
        </BrowserRouter>
      </AuthProvider>
    </>
  );
}

function LoginGuard() {
  const { user } = useAuth();
  if (user) return <Navigate to="/" replace />;
  return <Login />;
}
