import React from 'react';
import { formatCurrency, formatDateTime } from '../utils/formatters';
import StatusBadge from './StatusBadge';

export default function AccountDetailsView({ account, loading, onRefresh }) {
  return (
    <div className="page-stack">
      <div className="page-header">
        <div>
          <h2>My Account</h2>
          <p className="muted-text">Verified banking account details and daily limits.</p>
        </div>
        <button type="button" className="btn btn-secondary" onClick={onRefresh} disabled={loading}>
          {loading ? 'Refreshing...' : 'Refresh'}
        </button>
      </div>

      {!account ? (
        <div className="card empty-state">Account details are not available right now.</div>
      ) : (
        <div className="card">
          <div className="account-banner">
            <div>
              <span className="label">Current Account Balance</span>
              <div className="kpi-value">{formatCurrency(account.balance)}</div>
            </div>
            <StatusBadge status={account.status} label={account.status} />
          </div>

          <div className="detail-grid">
            <div className="detail-item">
              <span className="label">Account Holder Name</span>
              <strong>{account.accountHolderName}</strong>
            </div>
            <div className="detail-item">
              <span className="label">Account Number</span>
              <strong className="mono">{account.accountNumber}</strong>
            </div>
            <div className="detail-item">
              <span className="label">Email Address</span>
              <strong>{account.email}</strong>
            </div>
            <div className="detail-item">
              <span className="label">Account Type</span>
              <strong>{account.accountType}</strong>
            </div>
            <div className="detail-item">
              <span className="label">Account Status</span>
              <div><StatusBadge status={account.status} label={account.status} /></div>
            </div>
            <div className="detail-item">
              <span className="label">Daily Transaction Limit</span>
              <strong>{formatCurrency(account.dailyTransactionLimit)}</strong>
            </div>
            <div className="detail-item">
              <span className="label">Account Creation Date</span>
              <strong>{formatDateTime(account.createdAt)}</strong>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
