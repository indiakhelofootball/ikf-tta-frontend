// A Closed grant's certificate is frozen and the server refuses every change to
// its expenses; a reopened grant is live again even though it keeps its last
// frozen time.
import React from 'react';
import { render, screen } from '@testing-library/react';

import CSRProjectDetailPage from './CSRProjectDetailPage';

jest.mock('react-router-dom', () => ({
  __esModule: true,
  useNavigate: () => jest.fn(),
  useParams: () => ({ id: '11' }),
  useLocation: () => ({ pathname: '/csr/11', state: { tab: 6 } }),
}), { virtual: true });

jest.mock('../../services/api', () => ({
  csrAPI: {
    workOrders: { getAll: () => Promise.resolve([]) },
    projects: { getById: jest.fn(), patch: jest.fn() },
    activities: { getAll: jest.fn() },
    reports: { getAll: jest.fn() },
    contacts: { getAll: jest.fn() },
    activityTypes: { getAll: jest.fn() },
    expenseTags: { getAll: jest.fn(), delete: jest.fn() },
    athletes: { getAll: jest.fn() },
    utilisationCertificate: jest.fn(),
  },
}));

jest.mock('../../auth/useGrants', () => ({
  __esModule: true,
  default: () => ({
    canEdit: () => true,
    canView: () => true,
    isSuper: true,
  }),
}));

jest.mock('./CSRContractManagementPage', () => ({ __esModule: true, default: () => null }));
jest.mock('../../utils/certificatePdf', () => ({ downloadCertificatePdf: jest.fn() }));

const { csrAPI } = require('../../services/api');

const CLOSED_LINE = 'This grant is Closed. Reopen it to change its expenses.';
const DRIFT_LINE = /Since this certificate was frozen, the grant.s expenses have changed/;

const FROZEN = {
  id: 11, name: 'Grassroots Football', clientName: 'Acme Foundation',
  sanctionedAmount: '500000.00', status: 'Closed', utilisationType: '',
  certificateVersion: 1, certificateFrozenAt: '2026-10-01T10:00:00Z',
  certificateDrift: false,
};

beforeEach(() => {
  jest.clearAllMocks();
  csrAPI.activities.getAll.mockResolvedValue([]);
  csrAPI.reports.getAll.mockResolvedValue([]);
  csrAPI.contacts.getAll.mockResolvedValue([]);
  csrAPI.activityTypes.getAll.mockResolvedValue([]);
  csrAPI.athletes.getAll.mockResolvedValue([]);
  csrAPI.expenseTags.getAll.mockResolvedValue([
    {
      id: 1, projectId: 11, manualAmount: '500.00', amount: '500.00', note: 'Kits',
      countsTowardCertificate: true, withinCertificatePeriod: true,
    },
  ]);
});

const openGrant = async (project) => {
  csrAPI.projects.getById.mockResolvedValue(project);
  render(<CSRProjectDetailPage />);
  await screen.findByText('Kits');
};

test('a Closed grant reads as frozen and offers no expense changes', async () => {
  await openGrant(FROZEN);
  expect(screen.getByText('Frozen · v1')).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Download Frozen Certificate' })).toBeInTheDocument();
  expect(screen.getByText(CLOSED_LINE)).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Tag Expense' })).toBeNull();
  expect(screen.queryByRole('button', { name: /Remove tag/ })).toBeNull();
});

test('a reopened grant reads as live and its expenses can change again', async () => {
  await openGrant({ ...FROZEN, status: 'Active' });
  expect(screen.getByText('Live')).toBeInTheDocument();
  expect(screen.queryByText(/Frozen · v/)).toBeNull();
  expect(screen.queryByRole('button', { name: /Frozen/ })).toBeNull();
  expect(screen.getByRole('button', { name: 'Generate Certificate' })).toBeInTheDocument();
  expect(screen.getByText(/Reopened: figures are live again\. Last frozen as v1 on .+; closing again issues v2\./))
    .toBeInTheDocument();
  expect(screen.queryByText(CLOSED_LINE)).toBeNull();
  expect(screen.getByRole('button', { name: 'Tag Expense' })).toBeInTheDocument();
  expect(screen.getByRole('button', { name: /Remove tag/ })).toBeInTheDocument();
});

test('a frozen certificate whose expenses moved since says so', async () => {
  await openGrant({ ...FROZEN, certificateDrift: true });
  expect(screen.getByText(DRIFT_LINE)).toBeInTheDocument();
});

test('no drift line while the frozen certificate still matches', async () => {
  await openGrant(FROZEN);
  expect(screen.queryByText(DRIFT_LINE)).toBeNull();
});

test('a Closed grant with no expense tags can still download its frozen certificate', async () => {
  csrAPI.expenseTags.getAll.mockResolvedValue([]);
  csrAPI.projects.getById.mockResolvedValue(FROZEN);
  render(<CSRProjectDetailPage />);
  await screen.findByText('No expenses tagged yet');
  expect(screen.getByRole('button', { name: 'Download Frozen Certificate' })).toBeEnabled();
});

test('unchanged: a live grant with no expense tags cannot generate a certificate', async () => {
  csrAPI.expenseTags.getAll.mockResolvedValue([]);
  csrAPI.projects.getById.mockResolvedValue({ ...FROZEN, status: 'Active', certificateFrozenAt: null });
  render(<CSRProjectDetailPage />);
  await screen.findByText('No expenses tagged yet');
  expect(screen.getByRole('button', { name: 'Generate Certificate' })).toBeDisabled();
});
