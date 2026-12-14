// The staff label on each activity row follows the same rule the server's
// funder filter does, including the grant's "show cancelled and overdue to
// funder" switch (showHeldBackToFunder).
import React from 'react';
import { render, screen } from '@testing-library/react';
import '@testing-library/jest-dom';
import CSRProjectDetailPage from './CSRProjectDetailPage';

jest.mock('react-router-dom', () => ({
  __esModule: true,
  useParams: () => ({ id: '42' }),
  useNavigate: () => jest.fn(),
  useLocation: () => ({ pathname: '/csr/42', state: { tab: 2 } }),
}), { virtual: true });

jest.mock('../../services/api', () => ({
  csrAPI: {
    workOrders: { getAll: () => Promise.resolve([]) },
    projects: { getById: jest.fn() },
    activities: { getAll: jest.fn() },
    reports: { getAll: jest.fn() },
    contacts: { getAll: jest.fn() },
    activityTypes: { getAll: jest.fn() },
    expenseTags: { getAll: jest.fn() },
    athletes: { getAll: jest.fn() },
    grantTrials: jest.fn(),
  },
}));

jest.mock('../../auth/useGrants', () => ({
  __esModule: true,
  default: () => ({
    isSuper: false, canView: (m) => m === 'csr', canEdit: () => false, permsLoading: false,
  }),
}));

jest.mock('../../utils/certificatePdf', () => ({ downloadCertificatePdf: jest.fn() }));

const { csrAPI } = require('../../services/api');

const ACTS = [
  { id: 1, title: 'Cancelled on', status: 'Cancelled', visibleToClient: true, needsUpdate: false },
  { id: 2, title: 'Cancelled off', status: 'Cancelled', visibleToClient: false, needsUpdate: false },
  { id: 3, title: 'Overdue on', status: 'Planned', visibleToClient: true, needsUpdate: true },
  { id: 4, title: 'Overdue off', status: 'Planned', visibleToClient: false, needsUpdate: true },
  { id: 5, title: 'Done on', status: 'Completed', visibleToClient: true, needsUpdate: false },
  { id: 6, title: 'Done off', status: 'Completed', visibleToClient: false, needsUpdate: false },
];

const setup = (showHeldBackToFunder) => {
  csrAPI.projects.getById.mockResolvedValue({
    id: 42, name: 'Test project', clientName: 'BDSA', status: 'Active', sanctionedAmount: '0',
    showHeldBackToFunder,
  });
  csrAPI.activities.getAll.mockResolvedValue(ACTS);
  csrAPI.reports.getAll.mockResolvedValue([]);
  csrAPI.contacts.getAll.mockResolvedValue([]);
  csrAPI.activityTypes.getAll.mockResolvedValue([]);
  csrAPI.expenseTags.getAll.mockResolvedValue([]);
  csrAPI.athletes.getAll.mockResolvedValue([]);
  csrAPI.grantTrials.mockResolvedValue([]);
};

const label = (title) => {
  const row = screen.getAllByRole('button', { name: `Show details for activity ${title}` })[0];
  return row.textContent.includes('Not visible to funder') ? 'Not visible to funder' : 'Visible to funder';
};

beforeEach(() => jest.clearAllMocks());

test('switch off: Cancelled and overdue Planned are hidden even when switched on', async () => {
  setup(false);
  render(<CSRProjectDetailPage />);
  await screen.findByText('Cancelled on');
  expect(label('Cancelled on')).toBe('Not visible to funder');
  expect(label('Cancelled off')).toBe('Not visible to funder');
  expect(label('Overdue on')).toBe('Not visible to funder');
  expect(label('Overdue off')).toBe('Not visible to funder');
  expect(label('Done on')).toBe('Visible to funder');
  expect(label('Done off')).toBe('Not visible to funder');
});

test('switch on: the activity\'s own switch alone decides', async () => {
  setup(true);
  render(<CSRProjectDetailPage />);
  await screen.findByText('Cancelled on');
  expect(label('Cancelled on')).toBe('Visible to funder');
  expect(label('Cancelled off')).toBe('Not visible to funder');
  expect(label('Overdue on')).toBe('Visible to funder');
  expect(label('Overdue off')).toBe('Not visible to funder');
  expect(label('Done on')).toBe('Visible to funder');
  expect(label('Done off')).toBe('Not visible to funder');
});
