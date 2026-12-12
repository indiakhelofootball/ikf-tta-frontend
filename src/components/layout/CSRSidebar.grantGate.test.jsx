// Dashboard (/csr) and Work Utilisation (/csr/utilisation) are both routed
// behind GrantedRoute module="csr", so the rail shows them only with csr view.
import React from 'react';
import { render, screen } from '@testing-library/react';
import '@testing-library/jest-dom';

jest.mock(
  'react-router-dom',
  () => ({
    __esModule: true,
    useLocation: () => ({ pathname: '/csr/account' }),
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

const renderWith = (grants) => {
  mockGrants = grants;
  return render(<CSRSidebar collapsed={false} onToggle={() => {}} />);
};

test('a user with neither csr view nor edit gets neither Dashboard nor Work Utilisation', () => {
  renderWith({ payments: true });
  expect(screen.queryByRole('link', { name: /Dashboard/ })).not.toBeInTheDocument();
  expect(screen.queryByRole('link', { name: /Work Utilisation/ })).not.toBeInTheDocument();
});

test('a csr viewer gets Dashboard and Work Utilisation at their routes', () => {
  renderWith({ csr: true });
  expect(screen.getByRole('link', { name: /Dashboard/ })).toHaveAttribute('href', '/csr');
  expect(screen.getByRole('link', { name: /Work Utilisation/ })).toHaveAttribute('href', '/csr/utilisation');
});
