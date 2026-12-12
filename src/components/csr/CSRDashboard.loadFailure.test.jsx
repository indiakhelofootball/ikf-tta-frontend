// A failed grants load says so. It used to be caught to an empty list, so the
// dashboard read "No grants yet." with "—" figures, which is a false statement.
import React from 'react';
import { render, screen } from '@testing-library/react';
import '@testing-library/jest-dom';
import CSRDashboard from './CSRDashboard';

jest.mock('react-router-dom', () => ({
  __esModule: true,
  useNavigate: () => jest.fn(),
}), { virtual: true });

jest.mock('../../auth/useGrants', () => ({
  __esModule: true,
  default: () => ({ canView: () => true, canEdit: () => true }),
}));

jest.mock('../../services/api', () => ({
  csrAPI: {
    projects: { getAll: jest.fn() },
    deliverables: { getAll: jest.fn() },
    activities: { getAll: jest.fn() },
    reports: { getAll: jest.fn() },
    utilisationCertificate: jest.fn(),
  },
}));

const { csrAPI } = require('../../services/api');

beforeEach(() => {
  jest.clearAllMocks();
  csrAPI.utilisationCertificate.mockResolvedValue({ totalUtilised: '0', excludedItems: [] });
});

test('a failed grants load shows the error, not "No grants yet."', async () => {
  csrAPI.projects.getAll.mockRejectedValue(new Error('500'));
  render(<CSRDashboard />);
  expect(await screen.findByText('Could not load the CSR dashboard.')).toBeInTheDocument();
  expect(screen.queryByText('No grants yet.')).not.toBeInTheDocument();
  expect(screen.queryByText('Total Sanctioned')).not.toBeInTheDocument();
});

test('a successful load shows no error, and fetches only the grants', async () => {
  csrAPI.projects.getAll.mockResolvedValue([]);
  render(<CSRDashboard />);
  expect((await screen.findAllByText('No grants yet.')).length).toBeGreaterThan(0);
  expect(screen.queryByText('Could not load the CSR dashboard.')).not.toBeInTheDocument();
  expect(csrAPI.deliverables.getAll).not.toHaveBeenCalled();
  expect(csrAPI.activities.getAll).not.toHaveBeenCalled();
  expect(csrAPI.reports.getAll).not.toHaveBeenCalled();
});
