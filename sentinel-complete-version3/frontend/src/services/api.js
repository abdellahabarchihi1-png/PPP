import axios from 'axios';

const API_BASE = process.env.REACT_APP_API_URL || 'http://localhost:8001';
const WS_BASE  = process.env.REACT_APP_WS_URL  || 'ws://localhost/ws';

// -- Axios instance ----------------------------------------------------------------
const api = axios.create({ baseURL: API_BASE });

api.interceptors.request.use(cfg => {
  const token = localStorage.getItem('sentinel_token');
  if (token) cfg.headers.Authorization = `Bearer ${token}`;
  return cfg;
});

api.interceptors.response.use(
  r => r,
  err => {
    if (err.response?.status === 401) {
      localStorage.removeItem('sentinel_token');
      localStorage.removeItem('sentinel_user');
      window.location.href = '/login';
    }
    return Promise.reject(err);
  }
);

// -- Auth --------------------------------------------------------------------------
export const authAPI = {
  login: (username, password) => {
    const fd = new FormData();
    fd.append('username', username);
    fd.append('password', password);
    return api.post('/auth/login', fd);
  },
  me: () => api.get('/auth/me'),
  register: (data) => api.post('/auth/register', data),
};

// -- Transactions ------------------------------------------------------------------
export const transactionAPI = {
  list: (params) => api.get('/transactions/', { params }),
  get:  (id)     => api.get(`/transactions/${id}`),
  stats:()       => api.get('/transactions/stats/summary'),
  updateStatus: (id, status) =>
    api.patch(`/transactions/${id}/status`, { status }),
};
  
// -- ML / Predict ------------------------------------------------------------------
export const mlAPI = {
  modelInfo: () => api.get('/ml/model/info'),
  train:     ()  => api.post('/ml/train', {}),
};

// -- Graph -------------------------------------------------------------------------
export const graphAPI = {
  accountGraph: (id, depth = 2) => api.get(`/graph/${id}`, { params: { depth } }),
  fraudRings:   (min_risk = 0.7) => api.get('/graph/fraud-rings', { params: { min_risk } }),
};

// -- KYC ---------------------------------------------------------------------------
export const kycAPI = {
  upload: (file, documentType) => {
    const fd = new FormData();
    fd.append('file', file);
    fd.append('document_type', documentType);
    return api.post('/kyc/upload', fd);
  },
  status: (userId) => api.get(`/kyc/status/${userId}`),
};

// -- Alerts ------------------------------------------------------------------------
export const alertAPI = {
  config:    ()             => api.get('/alerts/config'),
  testAlert: (risk, score)  => api.post('/alerts/test', null, { params: { risk_level: risk, score } }),
};

// -- Biometric session score -------------------------------------------------------
export const biometricAPI = {
  score: (sessionId) => api.get(`/biometric/score/${sessionId}`),
};

// -- WebSocket helpers -------------------------------------------------------------
export const createTransactionWS = (onMessage) => {
  const ws = new WebSocket(`/transactions/ws`);
  ws.onmessage = e => { try { onMessage(JSON.parse(e.data)); } catch {} };
  ws.onerror   = () => {};
  return ws;
};

export const createBiometricWS = (sessionId) => {
  return new WebSocket(`/biometric/ws/${sessionId}`);
};

export default api;
