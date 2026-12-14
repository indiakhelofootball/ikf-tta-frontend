// One dropped /permissions/me/ request told staff "Access Denied" (W02-F2,
// 21 Sep 2026; reproduced 14 Dec). Not knowing is not a refusal: say so, retry.
import React from 'react';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import '@testing-library/jest-dom';

jest.mock('react-router-dom', () => ({
  __esModule: true,
  useNavigate: () => jest.fn(),
  Navigate: ({ to }) => <div>redirect:{to}</div>,
}), { virtual: true });
jest.mock('../services/api', () => ({
  __esModule: true, default: {}, configAPI: { getByCategory: jest.fn() }, permissionsAPI: { getMine: jest.fn() },
}));
jest.mock('../utils/adminStorage', () => ({
  __esModule: true, refreshAllFromAPI: () => Promise.resolve(), clearConfigCache: () => {},
}));

const { permissionsAPI } = require('../services/api');
const { AuthProvider } = require('./AuthContext');
const GrantedRoute = require('./GrantedRoute').default;
const AccessLoadFailed = require('./AccessLoadFailed').default;

const BANNER = /Your access could not be loaded/;
const csr = { isSuperAdmin: false, grants: { csr: { can_view: true, can_edit: true } } };

const open = (role) => {
  localStorage.setItem('tta_token', 'tok');
  localStorage.setItem('tta_login_time', Date.now().toString());
  localStorage.setItem('tta_user', JSON.stringify({ id: 1, email: 'u@x.com', name: 'U', role }));
  render(
    <AuthProvider>
      <AccessLoadFailed />
      <GrantedRoute module="csr"><div>the page</div></GrantedRoute>
    </AuthProvider>,
  );
};

beforeEach(() => { localStorage.clear(); jest.clearAllMocks(); });

test('a failed load is said so, never "Access Denied", and Retry opens the page', async () => {
  permissionsAPI.getMine.mockRejectedValueOnce(new Error('network')).mockResolvedValueOnce(csr);
  open('CSR_OPS');
  expect(await screen.findByText(BANNER)).toBeInTheDocument();
  expect(screen.getByText('This page opens once your access has loaded.')).toBeInTheDocument();
  expect(screen.queryByText(/redirect:/)).toBeNull();
  expect(screen.queryByText('the page')).toBeNull();
  await userEvent.click(screen.getByRole('button', { name: 'Retry' }));
  expect(await screen.findByText('the page')).toBeInTheDocument();
  expect(screen.queryByText(BANNER)).toBeNull();
});

test('someone who really has no access is still refused, with no banner', async () => {
  permissionsAPI.getMine.mockResolvedValue({ isSuperAdmin: false, grants: {} });
  open('REP');
  expect(await screen.findByText('redirect:/unauthorized')).toBeInTheDocument();
  expect(screen.queryByText(BANNER)).toBeNull();
});

test('an admin keeps the page when the load fails, as before, and is told', async () => {
  permissionsAPI.getMine.mockRejectedValue(new Error('network'));
  open('ADMIN');
  expect(await screen.findByText('the page')).toBeInTheDocument();
  expect(screen.getByText(BANNER)).toBeInTheDocument();
});

test('a funder on a staff page is refused at once, with no banner', async () => {
  open('CSR_CLIENT');
  expect(await screen.findByText('redirect:/unauthorized')).toBeInTheDocument();
  expect(permissionsAPI.getMine).not.toHaveBeenCalled();
  expect(screen.queryByText(BANNER)).toBeNull();
});
