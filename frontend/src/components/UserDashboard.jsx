import React from 'react';
import { formatCurrency, formatDateTime, shortenId } from '../utils/formatters';
import StatusBadge from './StatusBadge';

export default function UserDashboard({
  user,
  account,
  summary,
  recentTransactions,
  loading,
  onNavigate,
  onRefresh,
  notify,
}) {
  const copyAccountNumber = () => {
    if (!account?.accountNumber) return;
    navigator.clipboard?.writeText(account.accountNumber);
    notify('info', 'Account number copied to clipboard.');
  };

  return (
    <div className="page-stack">
      <div className="page-header">
        <div>
          <h2>Welcome back, {user?.fullName || user?.username}</h2>
          <p className="muted-text">
            Overview of your account activity and real-time balance.
          </p>
        </div>
        <button type="button" className="btn btn-secondary" onClick={onRefresh} disabled={loading}>
          {loading ? 'Refreshing...' : 'Refresh Data'}
        </button>
      </div>

      {account && account.status !== 'ACTIVE' && (
        <div className="alert alert-warning">
          Your account status is currently <strong>{account.status}</strong>. Outgoing transfers may be restricted until verified or reactivated.
        </div>
      )}

      <div className="kpi-grid">
        <div className="card kpi-card kpi-primary">
          <div className="kpi-top">
            <span className="kpi-label">Available Balance</span>
            <StatusBadge status={account?.status || 'ACTIVE'} label={account?.status || 'ACTIVE'} />
          </div>
          <div className="kpi-value">{formatCurrency(account?.balance)}</div>
          <div className="kpi-sub">
            <span>Account: </span>
            <strong className="mono">{account?.accountNumber || '—'}</strong>
            <button type="button" className="btn-inline-copy" onClick={copyAccountNumber}>
              Copy
            </button>
          </div>
        </div>

        <div className="card kpi-card">
          <span className="kpi-label">Total Money Credited</span>
          <div className="kpi-value text-success">{formatCurrency(summary?.totalCredited)}</div>
          <span className="kpi-sub">Includes opening deposit &amp; incoming transfers</span>
        </div>

        <div className="card kpi-card">
          <span className="kpi-label">Total Money Debited</span>
          <div className="kpi-value text-danger">{formatCurrency(summary?.totalDebited)}</div>
          <span className="kpi-sub">Completed outgoing transfers</span>
        </div>
      </div>

      <div className="card quick-actions-card">
        <h3>Quick Actions</h3>
        <div className="quick-actions">
          <button type="button" className="btn btn-primary" onClick={() => onNavigate('transfer')}>
            Transfer Money
          </button>
          <button type="button" className="btn btn-secondary" onClick={() => onNavigate('history')}>
            View Transactions
          </button>
          <button type="button" className="btn btn-secondary" onClick={() => onNavigate('account')}>
            Account Details
          </button>
        </div>
      </div>

      <div className="card">
        <div className="card-header-row">
          <h3>Recent Transactions</h3>
          <button type="button" className="btn btn-link" onClick={() => onNavigate('history')}>
            View All ({summary?.totalTransactions ?? recentTransactions.length})
          </button>
        </div>

        {recentTransactions.length === 0 ? (
          <div className="empty-state">
            No transactions yet. Initiate a transfer to see live activity here.
          </div>
        ) : (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Transaction ID</th>
                  <th>Counterparty</th>
                  <th>Type</th>
                  <th>Amount</th>
                  <th>Status</th>
                  <th>Date</th>
                </tr>
              </thead>
              <tbody>
                {recentTransactions.map((tx) => {
                  const isCredit = tx.receiverAccountNumber === account?.accountNumber;
                  return (
                    <tr key={tx.id}>
                      <td className="mono" title={tx.id}>{shortenId(tx.id)}</td>
                      <td className="mono">
                        {isCredit ? `From ${tx.senderAccountNumber}` : `To ${tx.receiverAccountNumber}`}
                      </td>
                      <td>{tx.type}</td>
                      <td className={isCredit ? 'text-success fw-600' : 'text-danger fw-600'}>
                        {isCredit ? '+' : '-'} {formatCurrency(tx.amount)}
                      </td>
                      <td><StatusBadge status={tx.status} /></td>
                      <td>{formatDateTime(tx.createdAt)}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
