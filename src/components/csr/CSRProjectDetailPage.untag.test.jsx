// D-045: a CSR editor tags and untags on the grant's Utilisation tab; the
// csr_certificate grant opens nothing. Untag still asks before it removes.
import React from 'react';
import { render, screen, fireEvent, waitFor, within } from '@testing-library/react';
import '@testing-library/jest-dom';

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

let mockGrants = {};
jest.mock('../../auth/useGrants', () => ({
  __esModule: true,
  default: () => ({
    canView: (m) => Boolean(mockGrants[m]?.view),
    canEdit: (m) => Boolean(mockGrants[m]?.edit),
    isSuper: false,
    isAdminRole: false,
  }),
}));

jest.mock('./CSRContractManagementPage', () => ({ __esModule: true, default: () => null }));
jest.mock('../../utils/certificatePdf', () => ({ downloadCertificatePdf: jest.fn() }));

const { csrAPI } = require('../../services/api');

const GRANT = {
  id: 11, name: 'Grassroots Football', clientName: 'Acme Foundation',
  sanctionedAmount: '500000.00', status: 'Active', utilisationType: '',
};

beforeEach(() => {
  jest.clearAllMocks();
  csrAPI.projects.getById.mockResolvedValue(GRANT);
  csrAPI.activities.getAll.mockResolvedValue([]);
  csrAPI.reports.getAll.mockResolvedValue([]);
  csrAPI.contacts.getAll.mockResolvedValue([]);
  csrAPI.activityTypes.getAll.mockResolvedValue([]);
  csrAPI.athletes.getAll.mockResolvedValue([]);
  csrAPI.expenseTags.getAll.mockResolvedValue([
    {
      id: 5, projectId: 11, amount: '500.00', note: 'Kits', paymentLabel: 'PR-9',
      countsTowardCertificate: true, withinCertificatePeriod: true,
    },
  ]);
  csrAPI.expenseTags.delete.mockResolvedValue(null);
});

const openUtilisation = async () => {
  render(<CSRProjectDetailPage />);
  await screen.findByText('Kits');
};

test('a CSR editor who is not a super admin can tag and untag', async () => {
  mockGrants = { csr: { view: true, edit: true } };
  await openUtilisation();
  expect(screen.getByRole('button', { name: 'Tag Expense' })).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Remove tag PR-9' })).toBeInTheDocument();
});

test('a CSR editor gets no tag or untag on a Closed grant', async () => {
  mockGrants = { csr: { view: true, edit: true } };
  csrAPI.projects.getById.mockResolvedValue({ ...GRANT, status: 'Closed' });
  await openUtilisation();
  expect(screen.queryByRole('button', { name: 'Tag Expense' })).toBeNull();
  expect(screen.queryByRole('button', { name: /Remove tag/ })).toBeNull();
});

test('untag asks first and removes only on confirm', async () => {
  mockGrants = { csr: { view: true, edit: true } };
  await openUtilisation();
  fireEvent.click(screen.getByRole('button', { name: 'Remove tag PR-9' }));
  const dialog = await screen.findByRole('dialog');
  expect(within(dialog).getByText('Remove this expense tag?')).toBeInTheDocument();
  expect(csrAPI.expenseTags.delete).not.toHaveBeenCalled();
  fireEvent.click(within(dialog).getByRole('button', { name: 'Remove' }));
  await waitFor(() => expect(csrAPI.expenseTags.delete).toHaveBeenCalledWith(5));
});

test('a CSR viewer holding csr_certificate edit can neither tag nor untag', async () => {
  mockGrants = { csr: { view: true, edit: false }, csr_certificate: { view: true, edit: true } };
  await openUtilisation();
  expect(screen.queryByRole('button', { name: 'Tag Expense' })).toBeNull();
  expect(screen.queryByRole('button', { name: /Remove tag/ })).toBeNull();
});

test('csr_certificate alone does not show the Utilisation tab', async () => {
  mockGrants = { csr_certificate: { view: true, edit: true } };
  render(<CSRProjectDetailPage />);
  await screen.findAllByText('Acme Foundation');
  expect(screen.queryByRole('tab', { name: 'Utilisation' })).toBeNull();
  expect(csrAPI.expenseTags.getAll).not.toHaveBeenCalled();
});
