import React, { useState } from 'react';
import { authApi, extractErrorMessage } from '../api/client';
import { formatCurrency } from '../utils/formatters';

export default function RegisterView({ onSwitchToLogin, notify }) {
  const [form, setForm] = useState({
    fullName: '',
    username: '',
    email: '',
    phone: '',
    accountType: 'SAVINGS',
    password: '',
    confirmPassword: '',
    initialDeposit: '5000',
  });
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');
  const [createdInfo, setCreatedInfo] = useState(null);

  const handleChange = (field) => (e) => {
    setForm((prev) => ({ ...prev, [field]: e.target.value }));
  };

  const validate = () => {
    if (!form.fullName.trim() || form.fullName.trim().length < 2) {
      return 'Full name must be at least 2 characters.';
    }
    if (!/^[a-zA-Z0-9_.-]{3,50}$/.test(form.username.trim())) {
      return 'Username must be 3-50 characters (letters, numbers, dot, underscore, hyphen).';
    }
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(form.email.trim())) {
      return 'Please enter a valid email address.';
    }
    if (form.password.length < 8) {
      return 'Password must be at least 8 characters long.';
    }
    if (form.password !== form.confirmPassword) {
      return 'Password and confirm password do not match.';
    }
    const deposit = Number(form.initialDeposit);
    if (Number.isNaN(deposit) || deposit <= 0) {
      return 'Initial deposit must be greater than zero.';
    }
    return '';
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setErrorMsg('');

    const validationError = validate();
    if (validationError) {
      setErrorMsg(validationError);
      return;
    }

    setLoading(true);
    try {
      const { data } = await authApi.register({
        fullName: form.fullName.trim(),
        username: form.username.trim(),
        email: form.email.trim(),
        phone: form.phone.trim(),
        accountType: form.accountType,
        password: form.password,
        confirmPassword: form.confirmPassword,
        initialDeposit: Number(form.initialDeposit),
      });
      setCreatedInfo(data);
      notify(
        'success',
        data.message || 'Registration completed successfully. Your bank account has been created.'
      );
    } catch (err) {
      const msg = extractErrorMessage(err, 'Registration failed. Please check your inputs.');
      setErrorMsg(msg);
      notify('error', msg);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="auth-shell">
      <div className="auth-card auth-card-wide">
        <div className="auth-brand">
          <div className="brand-mark">NB</div>
          <div>
            <h1>NovaBank</h1>
            <p className="muted-text">Open Your Digital Bank Account</p>
          </div>
        </div>

        {createdInfo ? (
          <div className="registration-success">
            <div className="alert alert-success">
              {createdInfo.message}
            </div>
            <div className="info-grid">
              <div>
                <span className="label">Account Holder</span>
                <strong>{createdInfo.user?.fullName}</strong>
              </div>
              <div>
                <span className="label">Username</span>
                <strong>{createdInfo.user?.username}</strong>
              </div>
              <div>
                <span className="label">Account Number</span>
                <strong className="mono">{createdInfo.account?.accountNumber}</strong>
              </div>
              <div>
                <span className="label">Opening Balance</span>
                <strong>{formatCurrency(createdInfo.account?.balance)}</strong>
              </div>
            </div>
            <p className="muted-text" style={{ marginTop: '1rem' }}>
              An opening deposit ledger entry has been recorded. Sign in using your username, password, and email OTP.
            </p>
            <button type="button" className="btn btn-primary btn-block" onClick={onSwitchToLogin}>
              Proceed to Sign In
            </button>
          </div>
        ) : (
          <>
            <h2>Create an Account</h2>
            <p className="auth-subtitle">
              Complete your profile and opening deposit to generate your bank account.
            </p>

            {errorMsg && <div className="alert alert-error">{errorMsg}</div>}

            <form onSubmit={handleSubmit} className="form-grid">
              <div className="form-group">
                <label htmlFor="reg-fullname">Full Name *</label>
                <input
                  id="reg-fullname"
                  type="text"
                  value={form.fullName}
                  onChange={handleChange('fullName')}
                  placeholder="e.g. Aarav Sharma"
                  disabled={loading}
                />
              </div>

              <div className="form-group">
                <label htmlFor="reg-username">Username *</label>
                <input
                  id="reg-username"
                  type="text"
                  value={form.username}
                  onChange={handleChange('username')}
                  placeholder="e.g. aarav_s"
                  disabled={loading}
                />
              </div>

              <div className="form-group">
                <label htmlFor="reg-email">Email Address *</label>
                <input
                  id="reg-email"
                  type="email"
                  value={form.email}
                  onChange={handleChange('email')}
                  placeholder="you@example.com"
                  disabled={loading}
                />
              </div>

              <div className="form-group">
                <label htmlFor="reg-phone">Phone (Optional)</label>
                <input
                  id="reg-phone"
                  type="text"
                  value={form.phone}
                  onChange={handleChange('phone')}
                  placeholder="+91 98765 43210"
                  disabled={loading}
                />
              </div>

              <div className="form-group">
                <label htmlFor="reg-type">Account Type</label>
                <select
                  id="reg-type"
                  value={form.accountType}
                  onChange={handleChange('accountType')}
                  disabled={loading}
                >
                  <option value="SAVINGS">SAVINGS</option>
                  <option value="CURRENT">CURRENT</option>
                </select>
              </div>

              <div className="form-group">
                <label htmlFor="reg-deposit">Initial Deposit (₹) *</label>
                <input
                  id="reg-deposit"
                  type="number"
                  step="0.01"
                  min="1"
                  value={form.initialDeposit}
                  onChange={handleChange('initialDeposit')}
                  placeholder="5000.00"
                  disabled={loading}
                />
              </div>

              <div className="form-group">
                <label htmlFor="reg-password">Password * (min 8 chars)</label>
                <input
                  id="reg-password"
                  type="password"
                  value={form.password}
                  onChange={handleChange('password')}
                  placeholder="Create password"
                  disabled={loading}
                />
              </div>

              <div className="form-group">
                <label htmlFor="reg-confirm">Confirm Password *</label>
                <input
                  id="reg-confirm"
                  type="password"
                  value={form.confirmPassword}
                  onChange={handleChange('confirmPassword')}
                  placeholder="Re-enter password"
                  disabled={loading}
                />
              </div>

              <div className="form-full">
                <button type="submit" className="btn btn-primary btn-block" disabled={loading}>
                  {loading ? 'Creating Account...' : 'Create Bank Account'}
                </button>
              </div>
            </form>
          </>
        )}

        <div className="auth-footer">
          <span>Already have an account?</span>{' '}
          <button type="button" className="btn btn-link" onClick={onSwitchToLogin}>
            Sign In
          </button>
        </div>
      </div>
    </div>
  );
}
