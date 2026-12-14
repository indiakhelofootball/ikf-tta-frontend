// 16 Nov audit, items 1 and 4: a grant is edited from its own page, and its
// funder logins and portal branding are managed on a Funder tab of the grant.
// Tested as the real roles: admin staff, CSR-only staff and view-only staff.
import React from 'react';
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import CSRProjectDetailPage from './CSRProjectDetailPage';

const mockNavigate = jest.fn();
jest.mock('react-router-dom', () => ({
  __esModule: true,
  useParams: () => ({ id: '7' }),
  useNavigate: () => mockNavigate,
  useLocation: () => ({ pathname: '/csr/7', state: null }),
}), { virtual: true });

jest.mock('../../services/api', () => ({
  csrAPI: {
    workOrders: { getAll: () => Promise.resolve([]) },
    projects: { getById: jest.fn(), getAll: jest.fn() },
    activities: { getAll: jest.fn() },
    reports: { getAll: jest.fn() },
    contacts: { getAll: jest.fn() },
    activityTypes: { getAll: jest.fn() },
    expenseTags: { getAll: jest.fn() },
    athletes: { getAll: jest.fn() },
    utilisationCertificate: jest.fn(),
    clients: { list: jest.fn(), onboard: jest.fn(), setAccess: jest.fn(), resetPassword: jest.fn(), setYears: jest.fn() },
    branding: {
      getAll: jest.fn(), create: jest.fn(), update: jest.fn(), delete: jest.fn(), saveWithImages: jest.fn(),
    },
  },
  brandImageUrl: (slug, kind, v) => `/img/${slug}/${kind}?v=${v}`,
}));

let mockAuth;
jest.mock('../../auth/AuthContext', () => ({ useAuth: () => mockAuth }));

jest.mock('./CSRProjectDetailView', () => ({
  __esModule: true,
  default: () => null,
  ttaProjectIdentity: () => '',
}));
jest.mock('./CSRContractManagementPage', () => ({ __esModule: true, default: () => null }));
jest.mock('../../utils/certificatePdf', () => ({ downloadCertificatePdf: jest.fn() }));

const { csrAPI } = require('../../services/api');

const ADMIN = { user: { role: 'ADMIN' }, perms: null, permsLoading: false };
const CSR_STAFF = {
  user: { role: 'CSR_OPS' },
  perms: { isSuperAdmin: false, grants: { csr: { can_view: true, can_edit: true } } },
  permsLoading: false,
};
const VIEW_ONLY = {
  user: { role: 'CSR_OPS' },
  perms: { isSuperAdmin: false, grants: { csr: { can_view: true, can_edit: false } } },
  permsLoading: false,
};

const GRANTS = [
  { id: 7, name: 'Khelo Girls 2026', clientName: 'BDSA', financialYear: '2026-27' },
  { id: 5, name: 'Khelo Girls 2025', clientName: 'BDSA', financialYear: '2025-26' },
  { id: 9, name: 'Other Grant', clientName: 'Acme', financialYear: '2026-27' },
];
const OWN = {
  id: 1, email: 'own@bdsa.org', name: 'Own Login', projectId: 7, projectName: 'Khelo Girls 2026',
  isActive: true, createdAt: '2026-10-01', portalPath: '/client/bdsa/login', extraProjects: [],
};
const FROM_LAST_YEAR = {
  id: 2, email: 'old@bdsa.org', name: 'Last Year Login', projectId: 5, projectName: 'Khelo Girls 2025',
  isActive: true, createdAt: '2025-10-01', portalPath: '', extraProjects: [{ id: 7, name: 'Khelo Girls 2026', financialYear: '2026-27' }],
};
const UNRELATED = {
  id: 3, email: 'someone@acme.com', name: 'Acme Login', projectId: 9, projectName: 'Other Grant',
  isActive: true, createdAt: '2026-09-01', portalPath: '', extraProjects: [],
};
const BRAND_7 = {
  id: 40, projectId: 7, slug: 'bdsa', displayName: 'BDSA', logoUrl: '', loginImageUrl: '',
  primaryColor: '#2C6A4F', secondaryColor: '', isActive: true,
};
const BRAND_9 = { ...BRAND_7, id: 41, projectId: 9, slug: 'acme', displayName: 'Acme' };

beforeEach(() => {
  jest.clearAllMocks();
  mockAuth = ADMIN;
  csrAPI.projects.getById.mockResolvedValue({ id: 7, name: 'Khelo Girls 2026', clientName: 'BDSA' });
  csrAPI.projects.getAll.mockResolvedValue(GRANTS);
  csrAPI.activities.getAll.mockResolvedValue([]);
  csrAPI.reports.getAll.mockResolvedValue([]);
  csrAPI.contacts.getAll.mockResolvedValue([]);
  csrAPI.activityTypes.getAll.mockResolvedValue([]);
  csrAPI.expenseTags.getAll.mockResolvedValue([]);
  csrAPI.athletes.getAll.mockResolvedValue([]);
  csrAPI.utilisationCertificate.mockResolvedValue({});
  csrAPI.clients.list.mockResolvedValue([OWN, FROM_LAST_YEAR, UNRELATED]);
  csrAPI.branding.getAll.mockResolvedValue([BRAND_7, BRAND_9]);
});

const renderGrant = async () => {
  render(<CSRProjectDetailPage />);
  await screen.findByText('BDSA');
};

const openFunderTab = async () => {
  await renderGrant();
  await userEvent.click(screen.getByRole('tab', { name: 'Funder' }));
  await screen.findByText('own@bdsa.org');
};

describe('Edit grant on the grant page', () => {
  test('staff who can edit grants open the grant form and come back here', async () => {
    mockAuth = CSR_STAFF;
    await renderGrant();
    await userEvent.click(screen.getByRole('button', { name: 'Edit grant' }));
    expect(mockNavigate).toHaveBeenCalledWith('/csr/projects/7/edit', { state: { returnTo: '/csr/7' } });
  });

  test('an admin is offered it too', async () => {
    await renderGrant();
    expect(screen.getByRole('button', { name: 'Edit grant' })).toBeInTheDocument();
  });

  test('view-only staff are not offered it', async () => {
    mockAuth = VIEW_ONLY;
    await renderGrant();
    expect(screen.queryByRole('button', { name: 'Edit grant' })).not.toBeInTheDocument();
  });
});

describe('the Funder tab', () => {
  test('CSR-only staff and view-only staff do not get it, and nothing is fetched', async () => {
    for (const auth of [CSR_STAFF, VIEW_ONLY]) {
      mockAuth = auth;
      const { unmount } = render(<CSRProjectDetailPage />);
      // eslint-disable-next-line no-await-in-loop
      await screen.findByText('BDSA');
      expect(screen.queryByRole('tab', { name: 'Funder' })).not.toBeInTheDocument();
      unmount();
    }
    expect(csrAPI.clients.list).not.toHaveBeenCalled();
    expect(csrAPI.branding.getAll).not.toHaveBeenCalled();
  });

  test('loads only when opened', async () => {
    await renderGrant();
    expect(csrAPI.clients.list).not.toHaveBeenCalled();
    expect(csrAPI.branding.getAll).not.toHaveBeenCalled();
  });

  test("lists this grant's logins with their actions, and leaves other grants' logins out", async () => {
    await openFunderTab();
    expect(screen.getByRole('button', { name: 'Reset password' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Revoke' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Copy portal link for own@bdsa.org' })).toBeInTheDocument();
    expect(screen.queryByText('someone@acme.com')).not.toBeInTheDocument();
  });

  test('a login of another year that has this grant ticked is shown read-only', async () => {
    await openFunderTab();
    const section = screen.getByRole('region', { name: 'Logins of other grants that also open this one' });
    expect(within(section).getByText('old@bdsa.org')).toBeInTheDocument();
    expect(within(section).getByText('Signs in to Khelo Girls 2025')).toBeInTheDocument();
    expect(within(section).queryByRole('button')).not.toBeInTheDocument();
    expect(screen.getAllByRole('button', { name: 'Reset password' })).toHaveLength(1);
  });

  test('onboarding from the tab ties the login to this grant only', async () => {
    csrAPI.clients.onboard.mockResolvedValue({ success: true, clientUser: { ...OWN, id: 8 } });
    await openFunderTab();
    await userEvent.click(screen.getByRole('button', { name: /Onboard Funder/ }));
    const dialog = await screen.findByRole('dialog');
    await userEvent.click(within(dialog).getByLabelText('Project'));
    const options = screen.getAllByRole('option').map((o) => o.textContent);
    expect(options).toEqual(['BDSA — Khelo Girls 2026']);
    await userEvent.click(screen.getByRole('option', { name: 'BDSA — Khelo Girls 2026' }));
    fireEvent.change(within(dialog).getByLabelText('First Name'), { target: { value: 'Asha' } });
    fireEvent.change(within(dialog).getByLabelText('Email'), { target: { value: 'new@bdsa.org' } });
    fireEvent.change(within(dialog).getByLabelText('Initial Password'), { target: { value: 'Fresh-Temp-2026' } });
    await userEvent.click(within(dialog).getByRole('button', { name: 'Create Funder' }));
    await waitFor(() => expect(csrAPI.clients.onboard).toHaveBeenCalledWith(
      expect.objectContaining({ projectId: 7, email: 'new@bdsa.org' }),
    ));
  });

  test("shows this grant's branding only, says it is per grant, and has no way out to TTA Admin", async () => {
    await openFunderTab();
    expect(await screen.findByRole('button', { name: 'Edit branding BDSA' })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Edit branding Acme' })).not.toBeInTheDocument();
    expect(screen.getByText(/other grants of BDSA keep their own/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Admin Settings/ })).not.toBeInTheDocument();
    // One branding per grant: no second one is offered.
    expect(screen.queryByRole('button', { name: 'New' })).not.toBeInTheDocument();
  });

  test('a grant with no branding creates it for itself, and the logins reload to show the new link', async () => {
    csrAPI.branding.getAll.mockResolvedValue([BRAND_9]);
    csrAPI.branding.create.mockResolvedValue({ ...BRAND_7 });
    await openFunderTab();
    expect(await screen.findByText('No branding for this grant yet')).toBeInTheDocument();
    expect(csrAPI.clients.list).toHaveBeenCalledTimes(1);

    await userEvent.click(screen.getByRole('button', { name: 'New' }));
    const dialog = await screen.findByRole('dialog');
    expect(within(dialog).getByLabelText('Slug (URL key)')).toHaveValue('bdsa');
    await userEvent.click(within(dialog).getByRole('button', { name: 'Save' }));

    await waitFor(() => expect(csrAPI.branding.create).toHaveBeenCalledWith(
      expect.objectContaining({ projectId: 7, slug: 'bdsa' }),
    ));
    await waitFor(() => expect(csrAPI.clients.list).toHaveBeenCalledTimes(2));
  });
});
