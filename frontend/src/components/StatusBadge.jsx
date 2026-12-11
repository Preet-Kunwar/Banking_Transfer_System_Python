import React from 'react';
import { getStatusLabel } from '../utils/formatters';

export default function StatusBadge({ status, label }) {
  const normalized = (status || '').toUpperCase();
  let variant = 'neutral';

  if (normalized === 'COMPLETED' || normalized === 'ACTIVE' || normalized === 'SUCCESS') {
    variant = 'success';
  } else if (
    normalized === 'PENDING_VERIFICATION' ||
    normalized === 'SUSPENDED' ||
    normalized === 'PROCESSING' ||
    normalized === 'PENDING'
  ) {
    variant = 'warning';
  } else if (
    normalized === 'FLAGGED' ||
    normalized === 'FAILED' ||
    normalized === 'BLOCKED' ||
    normalized === 'CLOSED'
  ) {
    variant = 'danger';
  }

  return <span className={`badge badge-${variant}`}>{label || getStatusLabel(normalized)}</span>;
}
