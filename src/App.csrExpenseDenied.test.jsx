// D-045: tagging an expense is a CSR edit. csr_certificate no longer opens or
// closes the route, and a CSR viewer sees the page every CSR edit route shows.
import React from 'react';
import { render, screen } from '@testing-library/react';
import '@testing-library/jest-dom';

import App from './App';

const TARGET = '/csr/expenses/new';

// The router is flattened: only the target route's element renders, and a
// layout route renders its children, so GrantedRoute decides what is shown.
jest.mock('react-router-dom', () => ({
  __esModule: true,
  Routes: ({ children }) => <>{children}</>,
  Route: ({ path, element, children }) => {
    if (path === TARGET) return element;
    return children ? <>{children}</> : null;
  },
  Navigate: () => <p>redirected</p>,
  useNavigate: () => jest.fn(),
}), { virtual: true });

let mockAuth;
jest.mock('./auth/AuthContext', () => ({ useAuth: () => mockAuth }));

jest.mock('react-error-boundary', () => ({ ErrorBoundary: ({ children }) => <>{children}</> }));
jest.mock('./auth/Login', () => ({ __esModule: true, default: () => null }));
jest.mock('./auth/RequireAuth', () => ({ __esModule: true, default: () => null }));
jest.mock('./auth/RoleBasedRoute', () => ({ __esModule: true, default: () => null }));
jest.mock('./auth/FunderRoute', () => ({ __esModule: true, default: () => null }));
jest.mock('./components/Unauthorized', () => ({ __esModule: true, default: () => null }));
jest.mock('./components/layout/DashboardLayout', () => ({ __esModule: true, default: () => null }));
jest.mock('./components/layout/CSRSidebar', () => ({ __esModule: true, default: () => null }));
jest.mock('./components/csr/CSRThemeProvider', () => ({
  __esModule: true, default: ({ children }) => <>{children}</>,
}));
jest.mock('./components/dashboard/DashboardHome', () => ({ __esModule: true, default: () => null }));
jest.mock('./components/rep/REPManagementPage', () => ({ __esModule: true, default: () => null }));
jest.mock('./components/trials', () => new Proxy({}, { get: (t, k) => (k === '__esModule' ? true : () => null) }));
jest.mock('./components/vendors', () => new Proxy({}, { get: (t, k) => (k === '__esModule' ? true : () => null) }));
jest.mock('./components/payments', () => new Proxy({}, { get: (t, k) => (k === '__esModule' ? true : () => null) }));
jest.mock('./components/workorders', () => new Proxy({}, { get: (t, k) => (k === '__esModule' ? true : () => null) }));
jest.mock('./components/bank', () => new Proxy({}, { get: (t, k) => (k === '__esModule' ? true : () => null) }));
jest.mock('./components/profile', () => new Proxy({}, { get: (t, k) => (k === '__esModule' ? true : () => null) }));
jest.mock('./components/admin/AdminPage', () => ({ __esModule: true, default: () => null }));
jest.mock('./components/reports/SocialMediaReport', () => ({ __esModule: true, default: () => null }));
jest.mock('./components/reports/ReportsHub', () => ({ __esModule: true, default: () => null }));
jest.mock('./components/reports/PaymentAuditReport', () => ({ __esModule: true, default: () => null }));
jest.mock('./components/reports/VendorAuditReport', () => ({ __esModule: true, default: () => null }));
jest.mock('./components/reports/TrialSpendReport', () => ({ __esModule: true, default: () => null }));
jest.mock('./components/reports/TrialsReport', () => ({ __esModule: true, default: () => null }));
jest.mock('./components/courier/CourierManagementPage', () => ({ __esModule: true, default: () => null }));
jest.mock('./components/csr', () => ({
  CSRExpenseTagFormPage: () => <p>expense form</p>,
  CSRNoEditAccess: jest.requireActual('./components/csr/CSRNoEditAccess').default,
}));
jest.mock('./components/client/ClientPortalPage', () => ({ __esModule: true, default: () => null }));
jest.mock('./components/client/FunderPreviewPage', () => ({ __esModule: true, default: () => null }));
jest.mock('./components/csr/CSRLogin', () => ({ __esModule: true, default: () => null }));
jest.mock('./components/client/ClientLogin', () => ({ __esModule: true, default: () => null }));
jest.mock('./components/permissions/PermissionsManagementPage', () => ({ __esModule: true, default: () => null }));
jest.mock('./components/permissions/RequestAccessPage', () => ({ __esModule: true, default: () => null }));
jest.mock('./components/error/ErrorFallback', () => ({ __esModule: true, default: () => null }));
jest.mock('./utils/errorLogger', () => ({ logError: jest.fn() }));

const signIn = (grants) => {
  mockAuth = {
    loading: false,
    isAuthenticated: true,
    user: { role: 'CSR_OPS' },
    perms: { isSuperAdmin: false, grants },
    permsLoading: false,
  };
};

test('a CSR editor gets the form without csr_certificate', async () => {
  signIn({ csr: { can_view: true, can_edit: true } });
  render(<App />);
  expect(await screen.findByText('expense form')).toBeInTheDocument();
  expect(screen.queryByRole('alert')).toBeNull();
});

test('a CSR viewer holding csr_certificate edit sees the usual view-only page', () => {
  signIn({ csr: { can_view: true, can_edit: false }, csr_certificate: { can_view: true, can_edit: true } });
  render(<App />);
  expect(screen.getByText('You can view CSR, but not change it')).toBeInTheDocument();
  expect(screen.getByText('Ask an admin for edit access to make this change.')).toBeInTheDocument();
  expect(screen.queryByText('expense form')).toBeNull();
});

test('csr_certificate alone does not open the route', () => {
  signIn({ csr_certificate: { can_view: true, can_edit: true } });
  render(<App />);
  expect(screen.getByText('redirected')).toBeInTheDocument();
  expect(screen.queryByText('expense form')).toBeNull();
});
