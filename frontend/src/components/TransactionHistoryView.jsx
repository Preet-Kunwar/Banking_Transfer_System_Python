import React, { useEffect, useState } from 'react';
import { extractErrorMessage, transactionApi } from '../api/client';
import { formatCurrency, formatDateTime, shortenId } from '../utils/formatters';
import Modal from './Modal';
import StatusBadge from './StatusBadge';

export default function TransactionHistoryView({ account, notify }) {
  const [transactions, setTransactions] = useState([]);
  const [page, setPage] = useState(0);
  const [totalPages, setTotalPages] = useState(0);
  const [totalElements, setTotalElements] = useState(0);
  const [loading, setLoading] = useState(false);
  const [selectedTx, setSelectedTx] = useState(null);

  const loadHistory = async (targetPage = page) => {
    setLoading(true);
    try {
      const { data } = await transactionApi.getMyHistory(targetPage, 10);
      setTransactions(data.content || []);
      setTotalPages(data.totalPages || 0);
      setTotalElements(data.totalElements || 0);
      setPage(data.number ?? targetPage);
    } catch (err) {
      notify('error', extractErrorMessage(err, 'Failed to load transaction history.'));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadHistory(0);
  }, []);

  return (
    <div className="page-stack">
      <div className="page-header">
        <div>
          <h2>Transaction History</h2>
          <p className="muted-text">
            Complete ledger of incoming credits, opening deposits, and outgoing transfers ({totalElements} total).
          </p>
        </div>
        <button type="button" className="btn btn-secondary" onClick={() => loadHistory(page)} disabled={loading}>
          {loading ? 'Loading...' : 'Refresh'}
        </button>
      </div>

      <div className="card">
        {loading && transactions.length === 0 ? (
          <div className="empty-state">Loading transactions...</div>
        ) : transactions.length === 0 ? (
          <div className="empty-state">No transactions found for your account.</div>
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
                    <th>Date</th>
                    <th>Status</th>
                    <th>Description</th>
                    <th>Action</th>
                  </tr>
                </thead>
                <tbody>
                  {transactions.map((tx) => {
                    const isCredit = tx.receiverAccountNumber === account?.accountNumber;
                    return (
                      <tr key={tx.id}>
                        <td className="mono" title={tx.id}>{shortenId(tx.id)}</td>
                        <td className="mono">{tx.senderAccountNumber}</td>
                        <td className="mono">{tx.receiverAccountNumber}</td>
                        <td className={isCredit ? 'text-success fw-600' : 'text-danger fw-600'}>
                          {isCredit ? '+' : '-'} {formatCurrency(tx.amount)}
                        </td>
                        <td>{formatDateTime(tx.createdAt)}</td>
                        <td><StatusBadge status={tx.status} /></td>
                        <td>{tx.description || '—'}</td>
                        <td>
                          <button
                            type="button"
                            className="btn btn-link"
                            onClick={() => setSelectedTx(tx)}
                          >
                            Details
                          </button>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>

            {totalPages > 1 && (
              <div className="pagination">
                <button
                  type="button"
                  className="btn btn-secondary"
                  disabled={page === 0 || loading}
                  onClick={() => loadHistory(page - 1)}
                >
                  Previous
                </button>
                <span className="muted-text">
                  Page {page + 1} of {totalPages}
                </span>
                <button
                  type="button"
                  className="btn btn-secondary"
                  disabled={page + 1 >= totalPages || loading}
                  onClick={() => loadHistory(page + 1)}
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
        title="Transaction Details"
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
              <span className="label">Reference Number</span>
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
              <span className="label">Initiated At</span>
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
                <span className="label">Remarks / Failure Reason</span>
                <strong className="text-danger">{selectedTx.failureReason}</strong>
              </div>
            )}
          </div>
        )}
      </Modal>
    </div>
  );
}
