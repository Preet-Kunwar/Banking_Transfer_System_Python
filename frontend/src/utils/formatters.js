export const formatCurrency = (value) => {
  const num = Number(value ?? 0);
  return new Intl.NumberFormat('en-IN', {
    style: 'currency',
    currency: 'INR',
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(Number.isNaN(num) ? 0 : num);
};

export const formatDateTime = (isoString) => {
  if (!isoString) return '—';
  // Ensure naive timestamps from backend are interpreted as UTC before converting to local time
  const hasTz = /(?:Z|[+-]\d{2}:?\d{2})$/i.test(isoString);
  const normalized = hasTz ? isoString : `${isoString}Z`;
  const date = new Date(normalized);
  if (Number.isNaN(date.getTime())) return isoString;
  return new Intl.DateTimeFormat('en-IN', {
    dateStyle: 'medium',
    timeStyle: 'short',
  }).format(date);
};

export const shortenId = (id) => {
  if (!id) return '—';
  if (id.length <= 14) return id;
  return `${id.slice(0, 8)}...${id.slice(-4)}`;
};

export const getStatusLabel = (status) => {
  switch (status) {
    case 'COMPLETED':
      return 'SUCCESS';
    case 'PENDING_VERIFICATION':
      return 'ON HOLD (OTP)';
    case 'PROCESSING':
      return 'PROCESSING';
    case 'PENDING':
      return 'PENDING';
    case 'FLAGGED':
      return 'DECLINED / FLAGGED';
    case 'FAILED':
      return 'FAILED';
    default:
      return status || 'UNKNOWN';
  }
};
