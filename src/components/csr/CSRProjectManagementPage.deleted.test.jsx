// The Deleted filter asks the server for deleted grants (?deleted=true) and
// offers a super admin Restore on each row. Nobody else sees the filter.
import React from 'react';
import { render, screen, fireEvent, waitFor, act } from '@testing-library/react';
import '@testing-library/jest-dom';
import CSRProjectManagementPage from './CSRProjectManagementPage';

jest.mock('react-router-dom', () => ({
  __esModule: true,
  useNavigate: () => jest.fn(),
  useLocation: () => ({ pathname: '/csr/projects', state: null }),
}), { virtual: true });

jest.mock('../../services/api', () => ({
  csrAPI: {
    projects: { getAll: jest.fn(), restore: jest.fn() },
    workOrders: { getAll: jest.fn() },
  },
}));

let mockRole = 'SUPER_ADMIN';
jest.mock('../../auth/AuthContext', () => ({
  useAuth: () => ({ user: { role: mockRole }, perms: null, permsLoading: false }),
}));

const { csrAPI } = require('../../services/api');

const LIVE = [{ id: 1, name: 'Live grant', clientName: 'Acme', status: 'Active' }];
const DELETED = [{ id: 2, name: 'Test grant', clientName: 'Test Funder', status: 'Active', isDeleted: true }];

beforeEach(() => {
  mockRole = 'SUPER_ADMIN';
  csrAPI.projects.getAll.mockReset();
  csrAPI.projects.getAll.mockImplementation((params = {}) =>
    Promise.resolve(params.deleted ? DELETED : LIVE));
  csrAPI.projects.restore.mockReset();
  csrAPI.workOrders.getAll.mockResolvedValue([]);
});

test('Deleted lists the deleted grants and restores one', async () => {
  csrAPI.projects.restore.mockResolvedValue({ ...DELETED[0], isDeleted: false });
  render(<CSRProjectManagementPage />);
  await screen.findByRole('button', { name: /Show Acme/ });
  expect(screen.queryByRole('button', { name: /Restore/ })).not.toBeInTheDocument();

  fireEvent.click(screen.getByRole('tab', { name: 'Deleted' }));

  await waitFor(() => expect(csrAPI.projects.getAll).toHaveBeenCalledWith({ deleted: true, limit: 1000, page: 1 }));
  fireEvent.click(await screen.findByRole('button', { name: 'Restore Test Funder' }));
  await waitFor(() => expect(csrAPI.projects.restore).toHaveBeenCalledWith(2));
  expect(await screen.findByText('Test Funder restored.')).toBeInTheDocument();
});

test('the live list asks for live grants only', async () => {
  render(<CSRProjectManagementPage />);
  await screen.findByRole('button', { name: /Show Acme/ });
  expect(csrAPI.projects.getAll).toHaveBeenCalledWith({ limit: 1000, page: 1 });
  expect(screen.queryByRole('button', { name: /Show Test Funder/ })).not.toBeInTheDocument();
});

test('a live reply that lands after Deleted was chosen does not replace the Deleted list', async () => {
  let releaseLive;
  csrAPI.projects.getAll.mockImplementation((params = {}) => (params.deleted
    ? Promise.resolve([])
    : new Promise((resolve) => { releaseLive = () => resolve(LIVE); })));
  render(<CSRProjectManagementPage />);

  fireEvent.click(screen.getByRole('tab', { name: 'Deleted' }));
  expect(await screen.findByText('No deleted grants')).toBeInTheDocument();

  await act(async () => {
    releaseLive();
    await new Promise((r) => { setTimeout(r, 0); });
  });
  expect(screen.getByText('No deleted grants')).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: /Restore/ })).not.toBeInTheDocument();
  expect(screen.queryByRole('button', { name: /Show Acme/ })).not.toBeInTheDocument();
});

test('every page of grants is read, not only the first', async () => {
  csrAPI.projects.getAll.mockImplementation(({ page }) => Promise.resolve(page === 1
    ? { results: LIVE, next: '/csr/projects/?page=2' }
    : { results: [{ id: 3, name: 'Second page grant', clientName: 'Beta', status: 'Active' }], next: null }));
  render(<CSRProjectManagementPage />);
  expect(await screen.findByRole('button', { name: /Show Acme/ })).toBeInTheDocument();
  expect(screen.getByRole('button', { name: /Show Beta/ })).toBeInTheDocument();
  expect(csrAPI.projects.getAll).toHaveBeenCalledWith({ limit: 1000, page: 2 });
});

test('only a super admin sees the Deleted filter', async () => {
  mockRole = 'ADMIN';
  render(<CSRProjectManagementPage />);
  await screen.findByRole('button', { name: /Show Acme/ });
  expect(screen.queryByRole('tab', { name: 'Deleted' })).not.toBeInTheDocument();
});
