import React from 'react';

import ConfirmDialog from '../common/ConfirmDialog';

// The server's explanation when a removal would take a city off CSR records
// (409 csr_in_use), or null for any other failure.
export function csrInUseDetail(err) {
  const res = err?.response;
  if (res?.status !== 409 || res.data?.code !== 'csr_in_use') return null;
  return res.data.detail || err.message || 'This city is used in CSR.';
}

// D-022: CSR never blocks TTA. The removal is only asked about; "Remove anyway"
// resends it with confirmCsr.
export default function CsrInUseDialog({ detail, busy = false, onCancel, onConfirm }) {
  return (
    <ConfirmDialog
      open={Boolean(detail)}
      title="Used in CSR"
      message={detail || ''}
      confirmLabel="Remove anyway"
      cancelLabel="Cancel"
      busy={busy}
      onConfirm={onConfirm}
      onClose={onCancel}
    />
  );
}
