// D-039: a partner representative on the grant's Contacts tab shows every type
// its partner holds, joined, not only the first.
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

test('a partner representative shows all of its partner types, joined', async () => {
  csrAPI.contacts.getAll.mockResolvedValue([{
    id: 1, name: 'Sameer Joshi', projectId: 7, contactType: 'Vendor', partnerName: 'A1 Classes',
    partnerCategoryName: 'Life Skills', partnerCategoryNames: ['Life Skills', 'Education'],
  }]);
  render(<CSRProjectDetailPage />);
  expect(await screen.findByText('Partner · A1 Classes · Life Skills, Education')).toBeInTheDocument();
});

test('a contact read before the list existed still shows its single type', async () => {
  csrAPI.contacts.getAll.mockResolvedValue([{
    id: 1, name: 'Sameer Joshi', projectId: 7, contactType: 'Vendor', partnerName: 'A1 Classes',
    partnerCategoryName: 'Life Skills',
  }]);
  render(<CSRProjectDetailPage />);
  expect(await screen.findByText('Partner · A1 Classes · Life Skills')).toBeInTheDocument();
});
