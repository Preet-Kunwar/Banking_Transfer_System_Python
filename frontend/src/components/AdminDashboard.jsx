import React, { useEffect, useState } from 'react';
import { adminApi, extractErrorMessage } from '../api/client';
import { formatCurrency, formatDateTime, shortenId } from '../utils/formatters';
import Modal from './Modal';
import StatusBadge from './StatusBadge';

export default function AdminDashboard({ notify }) {
  const [accountStats, setAccountStats] = useState({});
  const [txStats, setTxStats] = useState({});

  const [users, setUsers] = useState([]);
  const [userSearch, setUserSearch] = useState('');
  const [userPage, setUserPage] = useState(0);
  const [userTotalPages, setUserTotalPages] = useState(0);

  const [transactions, setTransactions] = useState([]);
  const [txSearch, setTxSearch] = useState('');
  const [txStatus, setTxStatus] = useState('');
  const [txAccountFilter, setTxAccountFilter] = useState('');
  const [flaggedOnly, setFlaggedOnly] = useState(false);
  const [txPage, setTxPage] = useState(0);
  const [txTotalPages, setTxTotalPages] = useState(0);

  const [loading, setLoading] = useState(false);
  const [selectedTx, setSelectedTx] = useState(null);

  const loadStats = async () => {
    try {
      const [acctRes, txRes] = await Promise.all([
        adminApi.getAccountStats(),
        adminApi.getTransactionStats(),
      ]);
      setAccountStats(acctRes.data || {});
      setTxStats(txRes.data || {});
    } catch (err) {
      notify('error', extractErrorMessage(err, 'Failed to load admin statistics.'));
    }
  };

  const loadUsers = async (targetPage = userPage, searchTerm = userSearch) => {
    try {
      const { data } = await adminApi.getUsers(searchTerm, targetPage, 8);
      setUsers(data.content || []);
      setUserPage(data.number ?? targetPage);
      setUserTotalPages(data.totalPages || 0);
    } catch (err) {
      notify('error', extractErrorMessage(err, 'Failed to load users list.'));
    }
  };

  const loadTransactions = async (
    targetPage = txPage,
    {
      search = txSearch,
      status = txStatus,
      accountNumber = txAccountFilter,
      onlyFlagged = flaggedOnly,
    } = {}
  ) => {
    try {
      const { data } = onlyFlagged
        ? await adminApi.getFlaggedTransactions(targetPage, 10)
        : await adminApi.getTransactions({
            search,
            status,
            accountNumber,
            page: targetPage,
            size: 10,
          });
      setTransactions(data.content || []);
      setTxPage(data.number ?? targetPage);
      setTxTotalPages(data.totalPages || 0);
    } catch (err) {
      notify('error', extractErrorMessage(err, 'Failed to load transactions.'));
    }
  };

  const refreshAll = async () => {
    setLoading(true);
    await Promise.all([loadStats(), loadUsers(0, userSearch), loadTransactions(0)]);
    setLoading(false);
  };

  useEffect(() => {
    refreshAll();
  }, []);

  const handleToggleAccountStatus = async (accountNumber, currentStatus) => {
    try {
      if (currentStatus === 'ACTIVE') {
        await adminApi.blockAccount(accountNumber);
        notify('info', `Account ${accountNumber} blocked.`);
      } else {
        await adminApi.activateAccount(accountNumber);
        notify('success', `Account ${accountNumber} activated.`);
      }
      await Promise.all([loadStats(), loadUsers(userPage, userSearch)]);
    } catch (err) {
      notify('error', extractErrorMessage(err, 'Failed to update account status.'));
    }
  };

  const inspectUserTransactions = (accountNumber) => {
    setFlaggedOnly(false);
    setTxStatus('');
    setTxAccountFilter(accountNumber);
    loadTransactions(0, {
      search: txSearch,
      status: '',
      accountNumber,
      onlyFlagged: false,
    });
  };

  return (
    <div className="page-stack">
      <div className="page-header">
        <div>
          <h2>Admin Operations Dashboard</h2>
          <p className="muted-text">
            System-wide visibility into users, accounts, Kafka-driven transactions, and fraud holds.
          </p>
        </div>
        <button type="button" className="btn btn-secondary" onClick={refreshAll} disabled={loading}>
          {loading ? 'Refreshing...' : 'Refresh All'}
        </button>
      </div>

      {/* Statistics Cards */}
      <div className="stats-grid">
        <div className="card stat-card">
          <span className="kpi-label">Total Registered Users</span>
          <div className="stat-value">{accountStats.totalUsers ?? 0}</div>
        </div>
        <div className="card stat-card">
          <span className="kpi-label">Total Bank Accounts</span>
          <div className="stat-value">{accountStats.totalAccounts ?? 0}</div>
        </div>
        <div className="card stat-card">
          <span className="kpi-label">Total Transactions</span>
          <div className="stat-value">{txStats.totalTransactions ?? 0}</div>
        </div>
        <div className="card stat-card">
          <span className="kpi-label">Successful Transactions</span>
          <div className="stat-value text-success">{txStats.completedTransactions ?? 0}</div>
        </div>
        <div className="card stat-card">
          <span className="kpi-label">Failed / Flagged</span>
          <div className="stat-value text-danger">
            {(txStats.failedTransactions ?? 0) + (txStats.flaggedTransactions ?? 0)}
          </div>
        </div>
        <div className="card stat-card">
          <span className="kpi-label">Pending / On-Hold</span>
          <div className="stat-value text-warning">{txStats.pendingOrOnHoldTransactions ?? 0}</div>
        </div>
      </div>

      {/* Users Table */}
      <div className="card">
        <div className="card-header-row wrap">
          <h3>Registered Users &amp; Accounts</h3>
          <form
            className="filter-bar"
            onSubmit={(e) => {
              e.preventDefault();
              loadUsers(0, userSearch);
            }}
          >
            <input
              type="text"
              value={userSearch}
              onChange={(e) => setUserSearch(e.target.value)}
              placeholder="Search name, username, email, account..."
            />
            <button type="submit" className="btn btn-secondary">Search</button>
          </form>
        </div>

        {users.length === 0 ? (
          <div className="empty-state">No matching users found.</div>
        ) : (
          <>
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>User</th>
                    <th>Email</th>
                    <th>Account Number</th>
                    <th>Balance</th>
                    <th>Status</th>
                    <th>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {users.map((u) => (
                    <tr key={u.userId}>
                      <td>
                        <strong>{u.fullName}</strong>
                        <div className="muted-text small">
                          @{u.username} · {u.role}
                        </div>
                      </td>
                      <td>{u.email}</td>
                      <td className="mono">{u.accountNumber || '—'}</td>
                      <td>{u.balance != null ? formatCurrency(u.balance) : '—'}</td>
                      <td>
                        {u.accountStatus ? (
                          <StatusBadge status={u.accountStatus} label={u.accountStatus} />
                        ) : (
                          <StatusBadge status="ACTIVE" label="ADMIN" />
                        )}
                      </td>
                      <td>
                        {u.accountNumber ? (
                          <div className="row-actions">
                            <button
                              type="button"
                              className="btn btn-link"
                              onClick={() => inspectUserTransactions(u.accountNumber)}
                            >
                              View Txns
                            </button>
                            <button
                              type="button"
                              className="btn btn-link"
                              onClick={() => handleToggleAccountStatus(u.accountNumber, u.accountStatus)}
                            >
                              {u.accountStatus === 'ACTIVE' ? 'Block' : 'Activate'}
                            </button>
                          </div>
                        ) : (
                          <span className="muted-text">—</span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {userTotalPages > 1 && (
              <div className="pagination">
                <button
                  type="button"
                  className="btn btn-secondary"
                  disabled={userPage === 0}
                  onClick={() => loadUsers(userPage - 1, userSearch)}
                >
                  Previous
                </button>
                <span className="muted-text">
                  Page {userPage + 1} of {userTotalPages}
                </span>
                <button
                  type="button"
                  className="btn btn-secondary"
                  disabled={userPage + 1 >= userTotalPages}
                  onClick={() => loadUsers(userPage + 1, userSearch)}
                >
                  Next
                </button>
              </div>
            )}
          </>
        )}
      </div>

      {/* Transactions Table */}
      <div className="card">
        <div className="card-header-row wrap">
          <div>
            <h3>System Transactions</h3>
            {txAccountFilter && (
              <span className="muted-text small">
                Filtered by account <strong className="mono">{txAccountFilter}</strong>{' '}
                <button
                  type="button"
                  className="btn btn-link"
                  onClick={() => {
                    setTxAccountFilter('');
                    loadTransactions(0, { accountNumber: '', onlyFlagged: flaggedOnly });
                  }}
                >
                  Clear
                </button>
              </span>
            )}
          </div>

          <form
            className="filter-bar"
            onSubmit={(e) => {
              e.preventDefault();
              setFlaggedOnly(false);
              loadTransactions(0, {
                search: txSearch,
                status: txStatus,
                accountNumber: txAccountFilter,
                onlyFlagged: false,
              });
            }}
          >
            <input
              type="text"
              value={txSearch}
              onChange={(e) => setTxSearch(e.target.value)}
              placeholder="Search ID, account, description..."
            />
            <select
              value={txStatus}
              onChange={(e) => {
                const nextStatus = e.target.value;
                setTxStatus(nextStatus);
                setFlaggedOnly(false);
                loadTransactions(0, {
                  search: txSearch,
                  status: nextStatus,
                  accountNumber: txAccountFilter,
                  onlyFlagged: false,
                });
              }}
            >
              <option value="">All Statuses</option>
              <option value="COMPLETED">SUCCESS</option>
              <option value="PENDING_VERIFICATION">ON HOLD (OTP)</option>
              <option value="FLAGGED">FLAGGED / DECLINED</option>
              <option value="FAILED">FAILED</option>
              <option value="PROCESSING">PROCESSING</option>
            </select>
            <button
              type="button"
              className={`btn ${flaggedOnly ? 'btn-primary' : 'btn-secondary'}`}
              onClick={() => {
                const next = !flaggedOnly;
                setFlaggedOnly(next);
                loadTransactions(0, {
                  search: txSearch,
                  status: txStatus,
                  accountNumber: txAccountFilter,
                  onlyFlagged: next,
                });
              }}
            >
              {flaggedOnly ? 'Showing Fraud/Held' : 'Fraud / On-Hold'}
            </button>
            <button type="submit" className="btn btn-secondary">Filter</button>
          </form>
        </div>

        {transactions.length === 0 ? (
          <div className="empty-state">No matching transactions found.</div>
        ) : (
          <>
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Transaction ID</th>
                    <th>Sender</th>
                    <th>Receiver</th>
                    <th>Amount</th>
                    <th>Status</th>
                    <th>Date</th>
                    <th>Details</th>
                  </tr>
                </thead>
                <tbody>
                  {transactions.map((tx) => (
                    <tr key={tx.id}>
                      <td className="mono" title={tx.id}>{shortenId(tx.id)}</td>
                      <td className="mono">{tx.senderAccountNumber}</td>
                      <td className="mono">{tx.receiverAccountNumber}</td>
                      <td className="fw-600">{formatCurrency(tx.amount)}</td>
                      <td><StatusBadge status={tx.status} /></td>
                      <td>{formatDateTime(tx.createdAt)}</td>
                      <td>
                        <button
                          type="button"
                          className="btn btn-link"
                          onClick={() => setSelectedTx(tx)}
                        >
                          Inspect
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {txTotalPages > 1 && (
              <div className="pagination">
                <button
                  type="button"
                  className="btn btn-secondary"
                  disabled={txPage === 0}
                  onClick={() => loadTransactions(txPage - 1)}
                >
                  Previous
                </button>
                <span className="muted-text">
                  Page {txPage + 1} of {txTotalPages}
                </span>
                <button
                  type="button"
                  className="btn btn-secondary"
                  disabled={txPage + 1 >= txTotalPages}
                  onClick={() => loadTransactions(txPage + 1)}
                >
                  Next
                </button>
              </div>
            )}
          </>
        )}
      </div>

      <Modal
        isOpen={Boolean(selectedTx)}
        title="Admin Transaction Inspection"
        onClose={() => setSelectedTx(null)}
        footer={
          <button type="button" className="btn btn-primary" onClick={() => setSelectedTx(null)}>
            Close
          </button>
        }
      >
        {selectedTx && (
          <div className="info-grid">
            <div style={{ gridColumn: '1 / -1' }}>
              <span className="label">Transaction ID</span>
              <strong className="mono">{selectedTx.id}</strong>
            </div>
            <div>
              <span className="label">Reference</span>
              <strong className="mono">{selectedTx.referenceNumber || '—'}</strong>
            </div>
            <div>
              <span className="label">Status</span>
              <div><StatusBadge status={selectedTx.status} /></div>
            </div>
            <div>
              <span className="label">Sender Account</span>
              <strong className="mono">{selectedTx.senderAccountNumber}</strong>
            </div>
            <div>
              <span className="label">Receiver Account</span>
              <strong className="mono">{selectedTx.receiverAccountNumber}</strong>
            </div>
            <div>
              <span className="label">Amount</span>
              <strong>{formatCurrency(selectedTx.amount)}</strong>
            </div>
            <div>
              <span className="label">Type</span>
              <strong>{selectedTx.type}</strong>
            </div>
            <div>
              <span className="label">Created At</span>
              <strong>{formatDateTime(selectedTx.createdAt)}</strong>
            </div>
            <div>
              <span className="label">Completed At</span>
              <strong>{formatDateTime(selectedTx.completedAt)}</strong>
            </div>
            <div style={{ gridColumn: '1 / -1' }}>
              <span className="label">Description</span>
              <strong>{selectedTx.description || '—'}</strong>
            </div>
            {selectedTx.failureReason && (
              <div style={{ gridColumn: '1 / -1' }}>
                <span className="label">Fraud / Compensation Note</span>
                <strong className="text-danger">{selectedTx.failureReason}</strong>
              </div>
            )}
          </div>
        )}
      </Modal>
    </div>
  );
}
