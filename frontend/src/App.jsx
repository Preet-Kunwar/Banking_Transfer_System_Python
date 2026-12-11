import React, { useCallback, useEffect, useState } from 'react';
import {
  accountApi,
  authApi,
  extractErrorMessage,
  setUnauthorizedHandler,
  transactionApi,
} from './api/client';
import AccountDetailsView from './components/AccountDetailsView';
import AdminDashboard from './components/AdminDashboard';
import LoginView from './components/LoginView';
import ProfileView from './components/ProfileView';
import RegisterView from './components/RegisterView';
import ToastContainer from './components/ToastContainer';
import TransactionHistoryView from './components/TransactionHistoryView';
import TransferMoneyView from './components/TransferMoneyView';
import UserDashboard from './components/UserDashboard';

export default function App() {
  const [authScreen, setAuthScreen] = useState('login'); // 'login' | 'register'
  const [token, setToken] = useState(() => localStorage.getItem('banking_token'));
  const [user, setUser] = useState(() => {
    try {
      const saved = localStorage.getItem('banking_user');
      return saved ? JSON.parse(saved) : null;
    } catch {
      return null;
    }
  });

  const [activeView, setActiveView] = useState('dashboard');
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  const [account, setAccount] = useState(null);
  const [summary, setSummary] = useState(null);
  const [recentTransactions, setRecentTransactions] = useState([]);
  const [loadingUserData, setLoadingUserData] = useState(false);
  const [toasts, setToasts] = useState([]);

  const dismissToast = useCallback((id) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  const notify = useCallback(
    (type, message) => {
      const id = `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
      setToasts((prev) => [...prev, { id, type, message }]);
      setTimeout(() => dismissToast(id), 4500);
    },
    [dismissToast]
  );

  const clearSession = useCallback(() => {
    localStorage.removeItem('banking_token');
    localStorage.removeItem('banking_user');
    setToken(null);
    setUser(null);
    setAccount(null);
    setSummary(null);
    setRecentTransactions([]);
    setActiveView('dashboard');
  }, []);

  useEffect(() => {
    setUnauthorizedHandler((msg) => {
      clearSession();
      notify('error', msg || 'Your session has expired. Please log in again.');
    });
  }, [clearSession, notify]);

  const loadUserBankingData = useCallback(async () => {
    if (!token || !user || user.role === 'ADMIN') return;
    setLoadingUserData(true);
    try {
      const [acctRes, summaryRes, histRes] = await Promise.all([
        accountApi.getMyAccount(),
        transactionApi.getMySummary(),
        transactionApi.getMyHistory(0, 5),
      ]);
      setAccount(acctRes.data);
      setSummary(summaryRes.data);
      setRecentTransactions(histRes.data?.content || []);
    } catch (err) {
      if (err.response?.status !== 401) {
        notify('error', extractErrorMessage(err, 'Failed to load account details.'));
      }
    } finally {
      setLoadingUserData(false);
    }
  }, [token, user, notify]);

  // Verify stored token on initial mount
  useEffect(() => {
    if (!token) return;
    let cancelled = false;

    const verifySession = async () => {
      try {
        const { data } = await authApi.me();
        if (cancelled) return;
        setUser(data);
        localStorage.setItem('banking_user', JSON.stringify(data));
        setActiveView(data.role === 'ADMIN' ? 'admin' : 'dashboard');
      } catch {
        // 401 handled by interceptor
      }
    };

    verifySession();
    return () => {
      cancelled = true;
    };
  }, [token]);

  useEffect(() => {
    if (token && user && user.role !== 'ADMIN') {
      loadUserBankingData();
    }
  }, [token, user?.username, user?.role, loadUserBankingData]);

  const handleAuthSuccess = (authPayload) => {
    localStorage.setItem('banking_token', authPayload.accessToken);
    localStorage.setItem('banking_user', JSON.stringify(authPayload.user));
    setToken(authPayload.accessToken);
    setUser(authPayload.user);
    setActiveView(authPayload.user?.role === 'ADMIN' ? 'admin' : 'dashboard');
  };

  const handleLogout = async () => {
    try {
      await authApi.logout();
    } catch {
      // Clear local session regardless
    } finally {
      clearSession();
      notify('info', 'You have been logged out.');
    }
  };

  const navigate = (view) => {
    setActiveView(view);
    setMobileMenuOpen(false);
  };

  if (!token || !user) {
    return (
      <>
        <ToastContainer toasts={toasts} onDismiss={dismissToast} />
        {authScreen === 'login' ? (
          <LoginView
            onAuthSuccess={handleAuthSuccess}
            onSwitchToRegister={() => setAuthScreen('register')}
            notify={notify}
          />
        ) : (
          <RegisterView
            onSwitchToLogin={() => setAuthScreen('login')}
            notify={notify}
          />
        )}
      </>
    );
  }

  const isAdmin = user.role === 'ADMIN';
  const navItems = isAdmin
    ? [
        { id: 'admin', label: 'Admin Dashboard' },
        { id: 'profile', label: 'Profile' },
      ]
    : [
        { id: 'dashboard', label: 'Dashboard' },
        { id: 'account', label: 'My Account' },
        { id: 'transfer', label: 'Transfer Money' },
        { id: 'history', label: 'Transaction History' },
        { id: 'profile', label: 'Profile' },
      ];

  return (
    <div className="app-shell">
      <ToastContainer toasts={toasts} onDismiss={dismissToast} />

      <aside className={`sidebar ${mobileMenuOpen ? 'open' : ''}`}>
        <div className="sidebar-brand">
          <div className="brand-mark">NB</div>
          <div>
            <strong>NovaBank</strong>
            <div className="muted-text small">{isAdmin ? 'Admin Portal' : 'Digital Banking'}</div>
          </div>
        </div>

        <nav className="sidebar-nav">
          {navItems.map((item) => (
            <button
              key={item.id}
              type="button"
              className={`nav-item ${activeView === item.id ? 'active' : ''}`}
              onClick={() => navigate(item.id)}
            >
              {item.label}
            </button>
          ))}
        </nav>

        <div className="sidebar-footer">
          <div className="user-chip">
            <div className="avatar">{(user.fullName || user.username || 'U')[0].toUpperCase()}</div>
            <div className="user-chip-meta">
              <strong>{user.fullName}</strong>
              <span className="muted-text small">
                {user.role} {account?.accountNumber ? `· ${account.accountNumber}` : ''}
              </span>
            </div>
          </div>
          <button type="button" className="btn btn-secondary btn-block" onClick={handleLogout}>
            Logout
          </button>
        </div>
      </aside>

      <div className="main-area">
        <header className="mobile-topbar">
          <button
            type="button"
            className="btn btn-secondary"
            onClick={() => setMobileMenuOpen((prev) => !prev)}
          >
            Menu
          </button>
          <strong>NovaBank</strong>
          <button type="button" className="btn btn-link" onClick={handleLogout}>
            Logout
          </button>
        </header>

        <main className="content-container">
          {isAdmin ? (
            <>
              {activeView === 'profile' ? (
                <ProfileView user={user} account={null} onLogout={handleLogout} />
              ) : (
                <AdminDashboard notify={notify} />
              )}
            </>
          ) : (
            <>
              {activeView === 'dashboard' && (
                <UserDashboard
                  user={user}
                  account={account}
                  summary={summary}
                  recentTransactions={recentTransactions}
                  loading={loadingUserData}
                  onNavigate={navigate}
                  onRefresh={loadUserBankingData}
                  notify={notify}
                />
              )}
              {activeView === 'account' && (
                <AccountDetailsView
                  account={account}
                  loading={loadingUserData}
                  onRefresh={loadUserBankingData}
                />
              )}
              {activeView === 'transfer' && (
                <TransferMoneyView
                  account={account}
                  onTransferFinished={loadUserBankingData}
                  notify={notify}
                />
              )}
              {activeView === 'history' && (
                <TransactionHistoryView account={account} notify={notify} />
              )}
              {activeView === 'profile' && (
                <ProfileView user={user} account={account} onLogout={handleLogout} />
              )}
            </>
          )}
        </main>
      </div>
    </div>
  );
}
