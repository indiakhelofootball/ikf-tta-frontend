// src/components/csr/csrContractRules.js
//
// Pure logic for the CSR grant-contract screens. Kept out of the components so
// it can be unit-tested: anything that imports a CSR component transitively
// reaches react-router-dom v7, whose exports map CRA's Jest resolver cannot
// read. Same reason as src/components/bank/tdsDueDate.js.

// D-032: Not Delivered is chosen by staff for a closed grant's missed target.
export const DELIVERABLE_STATUSES = ['Pending', 'In Progress', 'Completed', 'Not Delivered'];

export const CONTRACT_PROGRESS_FILTERS = [
  'All',
  'No deliverables',
  'Pending',
  'In Progress',
  'Completed',
];

// One label for a contract's whole deliverable set. "Completed" only when every
// deliverable is done, so a contract can never read as finished while work is
// outstanding.
export const deliverableRollup = (deliverables = []) => {
  const list = Array.isArray(deliverables) ? deliverables : [];
  if (list.length === 0) return 'No deliverables';
  if (list.every((d) => d.status === 'Completed')) return 'Completed';
  if (list.every((d) => d.status === 'Pending')) return 'Pending';
  return 'In Progress';
};

export const deliverableProgress = (deliverables = []) => {
  const list = Array.isArray(deliverables) ? deliverables : [];
  const total = list.length;
  const completed = list.filter((d) => d.status === 'Completed').length;
  return {
    total,
    completed,
    percent: total === 0 ? 0 : Math.round((completed / total) * 100),
  };
};

// Promised work nobody has settled yet. Not Delivered is settled: staff said so.
export const pendingDeliverables = (contracts = []) => (Array.isArray(contracts) ? contracts : [])
  .flatMap((c) => c.deliverables || [])
  .filter((d) => d.status !== 'Completed' && d.status !== 'Not Delivered');

export const formatAmount = (value) =>
  value == null || value === '' || Number.isNaN(Number(value))
    ? '—'
    : `₹${Number(value).toLocaleString('en-IN')}`;

// How far the grant's contracts would run past its sanctioned amount, or null
// when they don't, or when either figure is missing. Owner, 15 Dec 2026: warn on
// the contract form, never refuse the save.
export const contractsOverSanctioned = ({ amount, otherContractsTotal = 0, sanctionedAmount }) => {
  if (amount === '' || amount == null || sanctionedAmount === '' || sanctionedAmount == null) return null;
  const sanctioned = Number(sanctionedAmount);
  const total = Number(otherContractsTotal || 0) + Number(amount);
  if (Number.isNaN(sanctioned) || Number.isNaN(total) || total <= sanctioned) return null;
  return { total, sanctioned };
};

export const contractLabel = (contract) =>
  contract?.reference || contract?.title || `Contract #${contract?.id ?? ''}`.trim();

export const filterContracts = (contracts = [], { search = '', progress = 'All' } = {}) => {
  const q = search.trim().toLowerCase();
  return (Array.isArray(contracts) ? contracts : []).filter((c) => {
    if (progress !== 'All' && deliverableRollup(c.deliverables) !== progress) return false;
    if (!q) return true;
    return [c.reference, c.title, c.projectName, c.notes]
      .filter(Boolean)
      .some((v) => String(v).toLowerCase().includes(q));
  });
};

// DRF answers a rejected contractDriveLink with 400 and { contractDriveLink:
// ["..."] }. api.js flattens the first entry into error.message and keeps the
// raw body on error.response.data, so the field can be marked on the form
// instead of the reason vanishing into a toast.
export const fieldErrorsFrom = (error, fields = []) => {
  const data = error?.response?.data;
  if (!data || typeof data !== 'object') return {};
  const out = {};
  fields.forEach((f) => {
    const raw = data[f];
    if (Array.isArray(raw) && raw.length) out[f] = String(raw[0]);
    else if (typeof raw === 'string') out[f] = raw;
  });
  return out;
};

export const formatFrozenAt = (value) => {
  if (!value) return '';
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return '';
  return d.toLocaleString('en-IN', {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
};

// A frozen certificate is a different document from a live one: its figures no
// longer move. The server serves the snapshot only while the grant is Closed, so
// a reopened grant still carrying its last frozen time is live again.
export const certificateFreezeState = (project) => {
  const frozenAt = project?.certificateFrozenAt || null;
  const version = Number(project?.certificateVersion) || 0;
  const closed = String(project?.status || '').toLowerCase() === 'closed';
  const frozen = closed && Boolean(frozenAt);
  const reopened = !closed && Boolean(frozenAt);
  const frozenAtLabel = formatFrozenAt(frozenAt);
  let description = 'Figures update as expenses are tagged and payments complete.';
  if (frozen) {
    description = `Figures were locked on ${frozenAtLabel} and no longer change.`;
  } else if (reopened) {
    description = `Reopened: figures are live again. Last frozen as v${version} on ${frozenAtLabel}; `
      + `closing again issues v${version + 1}.`;
  }
  return {
    frozen,
    reopened,
    version,
    frozenAt,
    frozenAtLabel,
    label: frozen ? `Frozen · v${version}` : 'Live',
    description,
  };
};
