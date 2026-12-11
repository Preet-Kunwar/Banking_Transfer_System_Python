import React, { useEffect, useState } from 'react';
import { authApi, extractErrorMessage } from '../api/client';

export default function LoginView({ onAuthSuccess, onSwitchToRegister, notify }) {
  const [step, setStep] = useState('credentials'); // 'credentials' | 'otp'
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [otp, setOtp] = useState('');
  const [maskedEmail, setMaskedEmail] = useState('');
  const [cooldown, setCooldown] = useState(0);
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');

  useEffect(() => {
    if (cooldown <= 0) return;
    const timer = setInterval(() => {
      setCooldown((prev) => (prev > 0 ? prev - 1 : 0));
    }, 1000);
    return () => clearInterval(timer);
  }, [cooldown]);

  const handleCredentialsSubmit = async (e) => {
    e.preventDefault();
    setErrorMsg('');

    if (!username.trim() || !password) {
      setErrorMsg('Please enter both username and password.');
      return;
    }

    setLoading(true);
    try {
      const { data } = await authApi.login({
        username: username.trim(),
        password,
      });
      setMaskedEmail(data.maskedEmail || 'your registered email');
      setCooldown(data.resendCooldownSeconds || 60);
      setOtp('');
      setStep('otp');
      notify('success', data.message || 'OTP sent successfully to your registered email.');
    } catch (err) {
      const msg = extractErrorMessage(err, 'Invalid username or password.');
      setErrorMsg(msg);
      notify('error', msg);
    } finally {
      setLoading(false);
    }
  };

  const handleOtpSubmit = async (e) => {
    e.preventDefault();
    setErrorMsg('');

    if (!/^\d{6}$/.test(otp.trim())) {
      setErrorMsg('Please enter a valid 6-digit OTP code.');
      return;
    }

    setLoading(true);
    try {
      const { data } = await authApi.verifyOtp({
        username: username.trim(),
        otp: otp.trim(),
      });
      notify('success', data.message || 'Login successful. Your account is now accessible.');
      onAuthSuccess(data);
    } catch (err) {
      const msg = extractErrorMessage(err, 'Incorrect OTP. Please try again.');
      setErrorMsg(msg);
      notify('error', msg);
    } finally {
      setLoading(false);
    }
  };

  const handleResendOtp = async () => {
    if (cooldown > 0 || loading) return;
    setErrorMsg('');
    setLoading(true);
    try {
      const { data } = await authApi.resendOtp({ username: username.trim() });
      setCooldown(data.resendCooldownSeconds || 60);
      setOtp('');
      notify('success', data.message || 'OTP sent successfully to your registered email.');
    } catch (err) {
      const msg = extractErrorMessage(err, 'Could not resend OTP right now.');
      setErrorMsg(msg);
      notify('error', msg);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="auth-shell">
      <div className="auth-card">
        <div className="auth-brand">
          <div className="brand-mark">NB</div>
          <div>
            <h1>NovaBank</h1>
            <p className="muted-text">Digital Microservices Banking</p>
          </div>
        </div>

        {step === 'credentials' ? (
          <>
            <h2>Sign in to your account</h2>
            <p className="auth-subtitle">
              Enter your credentials. A one-time verification code will be sent to your email.
            </p>

            {errorMsg && <div className="alert alert-error">{errorMsg}</div>}

            <form onSubmit={handleCredentialsSubmit} className="form-stack">
              <div className="form-group">
                <label htmlFor="login-username">Username</label>
                <input
                  id="login-username"
                  type="text"
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  placeholder="Enter your username"
                  autoComplete="username"
                  disabled={loading}
                />
              </div>

              <div className="form-group">
                <label htmlFor="login-password">Password</label>
                <input
                  id="login-password"
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Enter your password"
                  autoComplete="current-password"
                  disabled={loading}
                />
              </div>

              <button type="submit" className="btn btn-primary btn-block" disabled={loading}>
                {loading ? 'Verifying Credentials...' : 'Continue with Email OTP'}
              </button>
            </form>
          </>
        ) : (
          <>
            <h2>Two-Step Verification</h2>
            <p className="auth-subtitle">
              Enter the 6-digit OTP sent to <strong>{maskedEmail}</strong>. It expires in 5 minutes.
            </p>

            {errorMsg && <div className="alert alert-error">{errorMsg}</div>}

            <form onSubmit={handleOtpSubmit} className="form-stack">
              <div className="form-group">
                <label htmlFor="login-otp">Email OTP Code</label>
                <input
                  id="login-otp"
                  type="text"
                  inputMode="numeric"
                  maxLength={6}
                  value={otp}
                  onChange={(e) => setOtp(e.target.value.replace(/\D/g, ''))}
                  placeholder="6-digit code"
                  className="otp-input"
                  autoFocus
                  disabled={loading}
                />
              </div>

              <button type="submit" className="btn btn-primary btn-block" disabled={loading}>
                {loading ? 'Verifying OTP...' : 'Verify & Sign In'}
              </button>
            </form>

            <div className="auth-otp-actions">
              <button
                type="button"
                className="btn btn-link"
                onClick={handleResendOtp}
                disabled={cooldown > 0 || loading}
              >
                {cooldown > 0 ? `Resend OTP in ${cooldown}s` : 'Resend OTP'}
              </button>
              <button
                type="button"
                className="btn btn-link"
                onClick={() => {
                  setStep('credentials');
                  setErrorMsg('');
                  setOtp('');
                }}
                disabled={loading}
              >
                Use another account
              </button>
            </div>
          </>
        )}

        <div className="auth-footer">
          <span>New to NovaBank?</span>{' '}
          <button type="button" className="btn btn-link" onClick={onSwitchToRegister}>
            Open a Bank Account
          </button>
        </div>
      </div>
    </div>
  );
}
