// D-044: Contacts sits in the CSR rail beside Partners, for anyone who can
// view CSR.
import React from 'react';
import { render, screen } from '@testing-library/react';
import '@testing-library/jest-dom';

jest.mock(
  'react-router-dom',
  () => ({
    __esModule: true,
    useLocation: () => ({ pathname: '/csr/contacts' }),
    useNavigate: () => jest.fn(),
    matchRoutes: () => null,
    NavLink: ({ to, children, className }) => (
      <a href={to} className={typeof className === 'function' ? className({ isActive: false }) : className}>{children}</a>
    ),
  }),
  { virtual: true },
);

let mockGrants = {};
jest.mock('../../auth/AuthContext', () => ({
  useAuth: () => ({ user: { name: 'Nirja', role: 'CSR_OPS', email: 'n@example.com' }, logout: jest.fn() }),
}));
jest.mock('../../auth/useGrants', () => ({
  __esModule: true,
  default: () => ({
    isSuper: false,
    canView: (m) => !!mockGrants[m],
    canEdit: () => false,
    permsLoading: false,
  }),
}));

const CSRSidebar = require('./CSRSidebar').default;

test('a CSR viewer gets Contacts right after Partners, pointing at /csr/contacts', () => {
  mockGrants = { csr: true };
  render(<CSRSidebar collapsed={false} onToggle={() => {}} />);
  const link = screen.getByRole('link', { name: /Contacts/ });
  expect(link).toHaveAttribute('href', '/csr/contacts');
  const labels = screen.getAllByRole('link').map((a) => a.textContent.trim());
  expect(labels.indexOf('Contacts')).toBe(labels.indexOf('Partners') + 1);
});

test('without the csr grant there is no Contacts item', () => {
  mockGrants = {};
  render(<CSRSidebar collapsed={false} onToggle={() => {}} />);
  expect(screen.queryByRole('link', { name: /Contacts/ })).not.toBeInTheDocument();
});
