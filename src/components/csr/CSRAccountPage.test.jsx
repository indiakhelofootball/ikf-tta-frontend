// D-048 (2): the account page shows the real last sign-in, not fixed text, and
// no longer lists the retired Utilisation certificate permission (D-045).
import React from 'react';
import { render, screen } from '@testing-library/react';
import '@testing-library/jest-dom';

import CSRAccountPage from './CSRAccountPage';

jest.mock('react-router-dom', () => ({
  __esModule: true,
  useNavigate: () => jest.fn(),
}), { virtual: true });

jest.mock('../../auth/AuthContext', () => ({
  useAuth: () => ({ user: { name: 'Nirja', email: 'n@example.com', role: 'CSR_OPS' }, logout: jest.fn() }),
}));
jest.mock('../../auth/useGrants', () => ({
  __esModule: true,
  default: () => ({ canView: (m) => m === 'csr', canEdit: (m) => m === 'csr' }),
}));
jest.mock('../../services/api', () => ({ __esModule: true, default: { getProfile: jest.fn() } }));

const apiService = require('../../services/api').default;
const { formatFrozenAt } = require('./csrContractRules');

const LAST_LOGIN = '2026-12-12T09:30:00Z';

beforeEach(() => jest.clearAllMocks());

test('shows the last sign-in date and time from the profile', async () => {
  apiService.getProfile.mockResolvedValue({ email: 'n@example.com', last_login: LAST_LOGIN });
  render(<CSRAccountPage />);
  expect(await screen.findByText(formatFrozenAt(LAST_LOGIN))).toBeInTheDocument();
  expect(screen.getByText('Last signed in')).toBeInTheDocument();
  expect(screen.queryByText('Signed in at')).toBeNull();
});

test('a profile with no last sign-in says so', async () => {
  apiService.getProfile.mockResolvedValue({ email: 'n@example.com', last_login: null });
  render(<CSRAccountPage />);
  expect(await screen.findByText('Not recorded')).toBeInTheDocument();
});

test('a failed profile read is not shown as never signed in', async () => {
  apiService.getProfile.mockRejectedValue(new Error('down'));
  render(<CSRAccountPage />);
  expect(await screen.findByText('Could not load')).toBeInTheDocument();
  expect(screen.queryByText('Not recorded')).toBeNull();
});

test('no Status row when the account carries no active flag', async () => {
  apiService.getProfile.mockResolvedValue({ last_login: LAST_LOGIN });
  render(<CSRAccountPage />);
  await screen.findByText(formatFrozenAt(LAST_LOGIN));
  expect(screen.queryByText('Status')).toBeNull();
  expect(screen.queryByText('Active')).toBeNull();
});

test('Status follows is_active when the account carries it', async () => {
  apiService.getProfile.mockResolvedValue({ last_login: LAST_LOGIN, is_active: false });
  render(<CSRAccountPage />);
  expect(await screen.findByText('Inactive')).toBeInTheDocument();
  expect(screen.getByText('Status')).toBeInTheDocument();
});

test('the retired Utilisation certificate permission is not listed', async () => {
  apiService.getProfile.mockResolvedValue({ last_login: LAST_LOGIN });
  render(<CSRAccountPage />);
  await screen.findByText(formatFrozenAt(LAST_LOGIN));
  expect(screen.queryByText('Utilisation certificate')).toBeNull();
  expect(screen.getByText('CSR')).toBeInTheDocument();
});
