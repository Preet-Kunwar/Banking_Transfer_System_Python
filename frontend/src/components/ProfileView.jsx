import React from 'react';
import { formatDateTime } from '../utils/formatters';
import StatusBadge from './StatusBadge';

export default function ProfileView({ user, account, onLogout }) {
  return (
    <div className="page-stack">
      <div className="page-header">
        <div>
          <h2>Profile</h2>
          <p className="muted-text">Your authenticated identity and security settings.</p>
        </div>
        <button type="button" className="btn btn-danger" onClick={onLogout}>
          Logout
        </button>
      </div>

      <div className="card">
        <div className="detail-grid">
          <div className="detail-item">
            <span className="label">Full Name</span>
            <strong>{user?.fullName}</strong>
          </div>
          <div className="detail-item">
            <span className="label">Username</span>
            <strong>{user?.username}</strong>
          </div>
          <div className="detail-item">
            <span className="label">Email Address</span>
            <strong>{user?.email}</strong>
          </div>
          <div className="detail-item">
            <span className="label">Role</span>
            <div><StatusBadge status="ACTIVE" label={user?.role} /></div>
          </div>
          {account && (
            <>
              <div className="detail-item">
                <span className="label">Linked Bank Account</span>
                <strong className="mono">{account.accountNumber}</strong>
              </div>
              <div className="detail-item">
                <span className="label">Account Status</span>
                <div><StatusBadge status={account.status} label={account.status} /></div>
              </div>
            </>
          )}
          <div className="detail-item">
            <span className="label">Registered Since</span>
            <strong>{formatDateTime(user?.createdAt)}</strong>
          </div>
        </div>
      </div>
    </div>
  );
}
