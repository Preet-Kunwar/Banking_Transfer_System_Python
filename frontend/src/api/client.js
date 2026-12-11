import axios from 'axios';

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8080';

const api = axios.create({
  baseURL: API_BASE_URL,
  timeout: 15000,
  headers: {
    'Content-Type': 'application/json',
  },
});

let unauthorizedHandler = null;

export const setUnauthorizedHandler = (handler) => {
  unauthorizedHandler = handler;
};

api.interceptors.request.use((config) => {
  const token = localStorage.getItem('banking_token');
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

const PUBLIC_AUTH_PATHS = [
  '/api/v1/auth/login',
  '/api/v1/auth/verify-otp',
  '/api/v1/auth/resend-otp',
  '/api/v1/auth/register',
];

api.interceptors.response.use(
  (response) => response,
  (error) => {
    const status = error.response?.status;
    const url = error.config?.url || '';
    const isPublicAuth = PUBLIC_AUTH_PATHS.some((path) => url.includes(path));

    if (status === 401 && !isPublicAuth && unauthorizedHandler) {
      const msg =
        error.response?.data?.message ||
        'Your session has expired. Please log in again.';
      unauthorizedHandler(msg);
    }

    return Promise.reject(error);
  }
);

export const extractErrorMessage = (error, fallback = 'Something went wrong. Please try again.') => {
  if (!error.response) {
    if (error.code === 'ECONNABORTED') {
      return 'Request timed out. Please try again.';
    }
    return 'Unable to reach the banking server. Please check your connection.';
  }

  const { status, data } = error.response;
  if (data && typeof data.message === 'string' && data.message.trim()) {
    // Guard against accidentally leaking Java exception class names or traces
    if (!data.message.includes('Exception:') && !data.message.includes('\n\tat ')) {
      return data.message;
    }
  }

  if (status === 401) return 'Your session has expired. Please log in again.';
  if (status === 403) return 'You are not authorized to access this resource.';
  if (status === 404) return 'The requested resource was not found.';
  if (status === 429) return 'Too many requests. Please wait a moment and try again.';
  if (status >= 500) return 'A server error occurred. Please try again shortly.';

  return fallback;
};

export const authApi = {
  register: (payload) => api.post('/api/v1/auth/register', payload),
  login: (payload) => api.post('/api/v1/auth/login', payload),
  verifyOtp: (payload) => api.post('/api/v1/auth/verify-otp', payload),
  resendOtp: (payload) => api.post('/api/v1/auth/resend-otp', payload),
  logout: () => api.post('/api/v1/auth/logout'),
  me: () => api.get('/api/v1/auth/me'),
};

export const accountApi = {
  getMyAccount: () => api.get('/api/v1/accounts/me'),
  getAccount: (accountNumber) => api.get(`/api/v1/accounts/${accountNumber}`),
  getBalance: (accountNumber) => api.get(`/api/v1/accounts/${accountNumber}/balance`),
};

export const transactionApi = {
  transfer: (payload, idempotencyKey) =>
    api.post('/api/v1/transactions/transfer', payload, {
      headers: idempotencyKey ? { 'Idempotency-Key': idempotencyKey } : {},
    }),
  verifyOtp: (transactionId, otp) =>
    api.post(`/api/v1/transactions/${transactionId}/verify`, null, {
      params: { otp },
    }),
  getTransaction: (transactionId) => api.get(`/api/v1/transactions/${transactionId}`),
  getMyHistory: (page = 0, size = 10) =>
    api.get('/api/v1/transactions/my', { params: { page, size } }),
  getMySummary: () => api.get('/api/v1/transactions/my/summary'),
};

export const adminApi = {
  getAccountStats: () => api.get('/api/v1/admin/stats/accounts'),
  getTransactionStats: () => api.get('/api/v1/admin/stats/transactions'),
  getUsers: (search = '', page = 0, size = 8) =>
    api.get('/api/v1/admin/users', { params: { search, page, size } }),
  getTransactions: ({ search = '', status = '', accountNumber = '', page = 0, size = 10 } = {}) =>
    api.get('/api/v1/admin/transactions', {
      params: {
        search,
        ...(status ? { status } : {}),
        ...(accountNumber ? { accountNumber } : {}),
        page,
        size,
      },
    }),
  getFlaggedTransactions: (page = 0, size = 10) =>
    api.get('/api/v1/admin/transactions/flagged', { params: { page, size } }),
  blockAccount: (accountNumber) => api.put(`/api/v1/admin/accounts/${accountNumber}/block`),
  activateAccount: (accountNumber) => api.put(`/api/v1/admin/accounts/${accountNumber}/activate`),
};

export default api;
