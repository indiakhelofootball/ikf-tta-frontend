// D-041: a partner representative on the grant's Contacts tab shows its
// partner's type, which is the partner's TTA vendor service types
// (partnerServiceType); never the old CSR Partner Types.
import React from 'react';
import { render, screen } from '@testing-library/react';
import '@testing-library/jest-dom';
import CSRProjectDetailPage from './CSRProjectDetailPage';

jest.mock('react-router-dom', () => ({
  __esModule: true,
  useParams: () => ({ id: '7' }),
  useNavigate: () => jest.fn(),
  useLocation: () => ({ pathname: '/csr/7', state: { tab: 1 } }),
}), { virtual: true });

jest.mock('../../services/api', () => ({
  csrAPI: {
    workOrders: { getAll: () => Promise.resolve([]) },
    projects: { getById: jest.fn() },
    activities: { getAll: jest.fn() },
    reports: { getAll: jest.fn(), delete: jest.fn() },
    contacts: { getAll: jest.fn() },
    activityTypes: { getAll: jest.fn() },
    expenseTags: { getAll: jest.fn() },
    athletes: { getAll: jest.fn().mockResolvedValue([]) },
  },
}));

jest.mock('../../auth/AuthContext', () => ({
  useAuth: () => ({ user: { role: 'SUPER_ADMIN' }, perms: null, permsLoading: false }),
}));

jest.mock('./CSRProjectDetailView', () => ({
  __esModule: true,
  default: () => null,
  ttaProjectIdentity: () => '',
}));
jest.mock('./CSRContractManagementPage', () => ({ __esModule: true, default: () => null }));
jest.mock('../../utils/certificatePdf', () => ({ downloadCertificatePdf: jest.fn() }));

const { csrAPI } = require('../../services/api');

beforeEach(() => {
  csrAPI.projects.getById.mockResolvedValue({ id: 7, name: 'Khelo Girls', clientName: 'BDSA' });
  csrAPI.activities.getAll.mockResolvedValue([]);
  csrAPI.reports.getAll.mockResolvedValue([]);
  csrAPI.activityTypes.getAll.mockResolvedValue([]);
  csrAPI.expenseTags.getAll.mockResolvedValue([]);
});

test("a partner representative shows its partner's vendor service types", async () => {
  csrAPI.contacts.getAll.mockResolvedValue([{
    id: 1, name: 'Sameer Joshi', projectId: 7, contactType: 'Vendor', partnerId: 31, partnerName: 'A1 Classes',
    partnerServiceType: 'Coach, Ground',
    partnerCategoryName: 'Life Skills', partnerCategoryNames: ['Life Skills', 'Education'],
  }]);
  render(<CSRProjectDetailPage />);
  expect(await screen.findByText('Partner · A1 Classes · Coach, Ground')).toBeInTheDocument();
  expect(screen.queryByText(/Life Skills/)).not.toBeInTheDocument();
});

test('a partner whose vendor is not linked in TTA says so, never its old partner type', async () => {
  csrAPI.contacts.getAll.mockResolvedValue([{
    id: 1, name: 'Sameer Joshi', projectId: 7, contactType: 'Vendor', partnerId: 32, partnerName: 'Kick Academy',
    partnerServiceType: '', partnerCategoryName: 'Life Skills', partnerCategoryNames: ['Life Skills'],
  }]);
  render(<CSRProjectDetailPage />);
  expect(await screen.findByText('Partner · Kick Academy · Not set up in TTA')).toBeInTheDocument();
  expect(screen.queryByText(/Life Skills/)).not.toBeInTheDocument();
});

test('a partner representative with no partner organisation shows no kind', async () => {
  csrAPI.contacts.getAll.mockResolvedValue([{
    id: 1, name: 'Sameer Joshi', projectId: 7, contactType: 'Vendor', partnerId: null, partnerName: '',
    partnerServiceType: '',
  }]);
  render(<CSRProjectDetailPage />);
  expect(await screen.findByText('Partner')).toBeInTheDocument();
});
