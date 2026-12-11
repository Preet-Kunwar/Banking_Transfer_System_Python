import React, { useRef, useState } from 'react';
import { extractErrorMessage, transactionApi } from '../api/client';
import { formatCurrency } from '../utils/formatters';
import Modal from './Modal';
import StatusBadge from './StatusBadge';

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

export default function TransferMoneyView({ account, onTransferFinished, notify }) {
  const [receiverAccount, setReceiverAccount] = useState('');
  const [amount, setAmount] = useState('');
  const [description, setDescription] = useState('');
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [polling, setPolling] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');
  const [resultTx, setResultTx] = useState(null);

  // Fraud OTP modal state
  const [otpModalOpen, setOtpModalOpen] = useState(false);
  const [pendingTx, setPendingTx] = useState(null);
  const [otpCode, setOtpCode] = useState('');
  const [otpError, setOtpError] = useState('');
  const [verifyingOtp, setVerifyingOtp] = useState(false);

  const idempotencyKeyRef = useRef(null);

  const validateForm = () => {
    const cleanReceiver = receiverAccount.trim();
    if (!cleanReceiver) {
      return 'Receiver account number is required.';
    }
    if (account?.accountNumber && cleanReceiver === account.accountNumber) {
      return 'Cannot transfer money to your own account.';
    }
    const numericAmount = Number(amount);
    if (Number.isNaN(numericAmount) || numericAmount <= 0) {
      return 'Transfer amount must be greater than zero.';
    }
    if (account && numericAmount > Number(account.balance)) {
      return 'Insufficient account balance.';
    }
    return '';
  };

  const handleOpenConfirm = (e) => {
    e.preventDefault();
    setErrorMsg('');
    setResultTx(null);

    const validationError = validateForm();
    if (validationError) {
      setErrorMsg(validationError);
      return;
    }

    // Generate a fresh idempotency key per confirmed transfer attempt
    idempotencyKeyRef.current =
      typeof crypto !== 'undefined' && crypto.randomUUID
        ? crypto.randomUUID()
        : `tx-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;

    setConfirmOpen(true);
  };

  const pollFraudResult = async (transactionId) => {
    setPolling(true);
    try {
      for (let i = 0; i < 15; i += 1) {
        await sleep(400);
        const { data } = await transactionApi.getTransaction(transactionId);
        if (data.status !== 'PROCESSING' && data.status !== 'PENDING') {
          return data;
        }
      }
      const { data: latest } = await transactionApi.getTransaction(transactionId);
      return latest;
    } finally {
      setPolling(false);
    }
  };

  const handleConfirmTransfer = async () => {
    if (submitting) return;
    setConfirmOpen(false);
    setSubmitting(true);
    setErrorMsg('');

    try {
      const payload = {
        senderAccountNumber: account.accountNumber,
        receiverAccountNumber: receiverAccount.trim(),
        amount: Number(amount),
        description: description.trim() || 'Fund Transfer',
      };

      const { data: initiatedTx } = await transactionApi.transfer(
        payload,
        idempotencyKeyRef.current
      );

      let finalTx = initiatedTx;
      if (initiatedTx.status === 'PROCESSING' || initiatedTx.status === 'PENDING') {
        finalTx = await pollFraudResult(initiatedTx.id);
      }

      handleTransactionOutcome(finalTx);
    } catch (err) {
      const msg = extractErrorMessage(err, 'Transaction could not be completed.');
      setErrorMsg(msg);
      notify('error', msg);
    } finally {
      setSubmitting(false);
    }
  };

  const handleTransactionOutcome = (tx) => {
    if (!tx) return;

    if (tx.status === 'COMPLETED') {
      setResultTx(tx);
      setReceiverAccount('');
      setAmount('');
      setDescription('');
      notify('success', 'Money transferred successfully.');
      onTransferFinished();
    } else if (tx.status === 'PENDING_VERIFICATION') {
      setPendingTx(tx);
      setOtpCode('');
      setOtpError('');
      setOtpModalOpen(true);
      notify(
        'warning',
        'Transaction is currently under review. Please enter the verification OTP sent to your email.'
      );
      onTransferFinished();
    } else if (tx.status === 'PROCESSING' || tx.status === 'PENDING') {
      setResultTx(tx);
      notify('info', 'Transaction is currently under review. Check Transaction History for updates.');
      onTransferFinished();
    } else {
      setResultTx(tx);
      const reason = tx.failureReason || 'Transaction could not be completed.';
      setErrorMsg(reason);
      notify('error', reason);
      onTransferFinished();
    }
  };

  const handleVerifyTransactionOtp = async (e) => {
    e.preventDefault();
    if (!pendingTx || verifyingOtp) return;

    if (!/^\d{6}$/.test(otpCode.trim())) {
      setOtpError('Please enter a valid 6-digit OTP.');
      return;
    }

    setOtpError('');
    setVerifyingOtp(true);
    try {
      const { data } = await transactionApi.verifyOtp(pendingTx.id, otpCode.trim());
      setOtpModalOpen(false);
      setPendingTx(null);
      setResultTx(data);

      if (data.status === 'COMPLETED') {
        setReceiverAccount('');
        setAmount('');
        setDescription('');
        notify('success', 'Money transferred successfully.');
      } else {
        const msg = data.failureReason || 'Transaction declined.';
        setErrorMsg(msg);
        notify('error', msg);
      }
      onTransferFinished();
    } catch (err) {
      const msg = extractErrorMessage(err, 'OTP verification failed.');
      setOtpError(msg);
      notify('error', msg);
    } finally {
      setVerifyingOtp(false);
    }
  };

  return (
    <div className="page-stack">
      <div className="page-header">
        <div>
          <h2>Transfer Money</h2>
          <p className="muted-text">
            Send funds securely with real-time Kafka fraud detection and step-up OTP verification.
          </p>
        </div>
        <div className="balance-pill">
          Available: <strong>{formatCurrency(account?.balance)}</strong>
        </div>
      </div>

      {account && account.status !== 'ACTIVE' && (
        <div className="alert alert-error">
          Your account is currently <strong>{account.status}</strong> and cannot initiate new transfers.
        </div>
      )}

      {errorMsg && <div className="alert alert-error">{errorMsg}</div>}

      {resultTx && (
        <div className={`card result-banner result-${resultTx.status === 'COMPLETED' ? 'success' : 'warning'}`}>
          <div className="card-header-row">
            <div>
              <h4>
                {resultTx.status === 'COMPLETED'
                  ? 'Transfer Completed'
                  : resultTx.status === 'PROCESSING'
                  ? 'Transaction Processing'
                  : 'Transaction Update'}
              </h4>
              <p className="muted-text mono">Transaction ID: {resultTx.id}</p>
            </div>
            <StatusBadge status={resultTx.status} />
          </div>
          <div className="info-grid" style={{ marginTop: '0.75rem' }}>
            <div>
              <span className="label">Receiver</span>
              <strong className="mono">{resultTx.receiverAccountNumber}</strong>
            </div>
            <div>
              <span className="label">Amount</span>
              <strong>{formatCurrency(resultTx.amount)}</strong>
            </div>
            {resultTx.failureReason && (
              <div style={{ gridColumn: '1 / -1' }}>
                <span className="label">Details</span>
                <strong>{resultTx.failureReason}</strong>
              </div>
            )}
          </div>
        </div>
      )}

      <div className="card form-card">
        <form onSubmit={handleOpenConfirm} className="form-stack">
          <div className="form-group">
            <label>From Account</label>
            <input type="text" value={account?.accountNumber || ''} disabled className="mono" />
          </div>

          <div className="form-group">
            <label htmlFor="tx-receiver">Receiver Account Number *</label>
            <input
              id="tx-receiver"
              type="text"
              value={receiverAccount}
              onChange={(e) => setReceiverAccount(e.target.value)}
              placeholder="Enter 12-digit receiver account number"
              className="mono"
              disabled={submitting || polling}
            />
          </div>

          <div className="form-group">
            <label htmlFor="tx-amount">Transfer Amount (₹) *</label>
            <input
              id="tx-amount"
              type="number"
              step="0.01"
              min="0.01"
              value={amount}
              onChange={(e) => setAmount(e.target.value)}
              placeholder="0.00"
              disabled={submitting || polling}
            />
          </div>

          <div className="form-group">
            <label htmlFor="tx-desc">Description (Optional)</label>
            <input
              id="tx-desc"
              type="text"
              maxLength={150}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="e.g. Rent payment, Invoice #104"
              disabled={submitting || polling}
            />
          </div>

          <button
            type="submit"
            className="btn btn-primary"
            disabled={submitting || polling || !account || account.status !== 'ACTIVE'}
          >
            {polling
              ? 'Running Fraud & Security Checks...'
              : submitting
              ? 'Submitting Transfer...'
              : 'Submit Transfer'}
          </button>
        </form>
      </div>

      {/* Transfer Confirmation Dialog */}
      <Modal
        isOpen={confirmOpen}
        title="Confirm Money Transfer"
        onClose={() => setConfirmOpen(false)}
        footer={
          <>
            <button type="button" className="btn btn-secondary" onClick={() => setConfirmOpen(false)}>
              Cancel
            </button>
            <button type="button" className="btn btn-primary" onClick={handleConfirmTransfer}>
              Confirm &amp; Send
            </button>
          </>
        }
      >
        <p className="muted-text" style={{ marginBottom: '1rem' }}>
          Please review the transfer details carefully before confirming.
        </p>
        <div className="info-grid">
          <div>
            <span className="label">From Account</span>
            <strong className="mono">{account?.accountNumber}</strong>
          </div>
          <div>
            <span className="label">To Account</span>
            <strong className="mono">{receiverAccount.trim()}</strong>
          </div>
          <div>
            <span className="label">Amount</span>
            <strong>{formatCurrency(amount)}</strong>
          </div>
          <div>
            <span className="label">Description</span>
            <strong>{description.trim() || 'Fund Transfer'}</strong>
          </div>
        </div>
      </Modal>

      {/* Inline Fraud Step-Up OTP Verification Modal */}
      <Modal
        isOpen={otpModalOpen}
        title="Security Verification Required"
        onClose={() => {
          if (!verifyingOtp) setOtpModalOpen(false);
        }}
      >
        <div className="alert alert-warning">
          <strong>Fraud Detection Alert:</strong>{' '}
          {pendingTx?.failureReason || 'Unusual activity detected for this transfer.'}
        </div>
        <p className="muted-text" style={{ margin: '0.75rem 0' }}>
          This transaction of <strong>{formatCurrency(pendingTx?.amount)}</strong> is on hold.
          Enter the 6-digit transaction OTP sent to your registered email within 5 minutes to approve it.
          Entering an incorrect OTP will cancel the transfer, refund your balance, and block the account for protection.
        </p>

        {otpError && <div className="alert alert-error">{otpError}</div>}

        <form onSubmit={handleVerifyTransactionOtp} className="form-stack" style={{ marginTop: '1rem' }}>
          <div className="form-group">
            <label htmlFor="tx-otp-code">Transaction OTP</label>
            <input
              id="tx-otp-code"
              type="text"
              inputMode="numeric"
              maxLength={6}
              value={otpCode}
              onChange={(e) => setOtpCode(e.target.value.replace(/\D/g, ''))}
              placeholder="Enter 6-digit OTP"
              className="otp-input"
              autoFocus
              disabled={verifyingOtp}
            />
          </div>
          <button type="submit" className="btn btn-primary btn-block" disabled={verifyingOtp}>
            {verifyingOtp ? 'Verifying OTP...' : 'Verify & Complete Transfer'}
          </button>
        </form>
      </Modal>
    </div>
  );
}
