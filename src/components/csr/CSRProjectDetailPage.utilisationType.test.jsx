// The certificate type on a grant's Utilisation tab: «type लिख दो इसके नीचे».
// Typed by staff since D-040, saved onto the grant when the box is left.
import React from 'react';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import CSRProjectDetailPage from './CSRProjectDetailPage';

const mockNavigate = jest.fn();

jest.mock('react-router-dom', () => ({
  __esModule: true,
  useNavigate: () => mockNavigate,
  useParams: () => ({ id: '11' }),
  // Land straight on the Utilisation tab, as a row opened from a log does.
  useLocation: () => ({ pathname: '/csr/11', state: { tab: 6 } }),
}), { virtual: true });

jest.mock('../../services/api', () => ({
  csrAPI: {
    workOrders: { getAll: () => Promise.resolve([]) },
    projects: { getById: jest.fn(), patch: jest.fn() },
    activities: { getAll: jest.fn() },
    reports: { getAll: jest.fn() },
    contacts: { getAll: jest.fn() },
    activityTypes: { getAll: jest.fn() },
    expenseTags: { getAll: jest.fn() },
    athletes: { getAll: jest.fn() },
    utilisationCertificate: jest.fn(),
  },
}));

let mockCanEditCsr = true;
jest.mock('../../auth/useGrants', () => ({
  __esModule: true,
  default: () => ({
    canEdit: (m) => (m === 'csr' ? mockCanEditCsr : false),
    canView: () => true,
    isSuper: false,
  }),
}));

jest.mock('./CSRContractManagementPage', () => ({ __esModule: true, default: () => null }));
jest.mock('../../utils/certificatePdf', () => ({ downloadCertificatePdf: jest.fn() }));

const { csrAPI } = require('../../services/api');

const PROJECT = {
  id: 11, name: 'Grassroots Football', clientName: 'Acme Foundation',
  sanctionedAmount: '500000.00', status: 'Active',
  utilisationType: '',
  certificateVersion: 0, certificateFrozenAt: null,
};

beforeEach(() => {
  jest.clearAllMocks();
  mockCanEditCsr = true;
  csrAPI.projects.getById.mockResolvedValue({ ...PROJECT });
  csrAPI.activities.getAll.mockResolvedValue([]);
  csrAPI.reports.getAll.mockResolvedValue([]);
  csrAPI.contacts.getAll.mockResolvedValue([]);
  csrAPI.activityTypes.getAll.mockResolvedValue([]);
  csrAPI.expenseTags.getAll.mockResolvedValue([]);
  csrAPI.athletes.getAll.mockResolvedValue([]);
});

const typeBox = () => {
  render(<CSRProjectDetailPage />);
  return screen.findByLabelText('Certificate type');
};

test('the type is a text box, not a list', async () => {
  const box = await typeBox();
  expect(box.tagName).toBe('INPUT');
  expect(box).toHaveAttribute('type', 'text');
});

test('a typed type is saved onto the grant by PATCH when the box is left', async () => {
  csrAPI.projects.patch.mockResolvedValue({ ...PROJECT, utilisationType: 'Final / Closure' });
  const box = await typeBox();
  await userEvent.type(box, '  Final / Closure ');
  expect(csrAPI.projects.patch).not.toHaveBeenCalled();
  await userEvent.tab();

  await waitFor(() => expect(csrAPI.projects.patch)
    .toHaveBeenCalledWith('11', { utilisationType: 'Final / Closure' }));
  await waitFor(() => expect(box).toHaveValue('Final / Closure'));
  expect(await screen.findByText('Certificate type saved.')).toBeInTheDocument();
});

test('Enter saves too', async () => {
  csrAPI.projects.patch.mockResolvedValue({ ...PROJECT, utilisationType: 'Periodic' });
  const box = await typeBox();
  await userEvent.type(box, 'Periodic{enter}');
  await waitFor(() => expect(csrAPI.projects.patch)
    .toHaveBeenCalledWith('11', { utilisationType: 'Periodic' }));
});

test('clearing it sends an empty type', async () => {
  csrAPI.projects.getById.mockResolvedValue({ ...PROJECT, utilisationType: 'Periodic' });
  csrAPI.projects.patch.mockResolvedValue({ ...PROJECT, utilisationType: '' });
  const box = await typeBox();
  expect(box).toHaveValue('Periodic');
  await userEvent.clear(box);
  await userEvent.tab();

  await waitFor(() => expect(csrAPI.projects.patch).toHaveBeenCalledWith('11', { utilisationType: '' }));
  expect(await screen.findByText('Certificate type cleared.')).toBeInTheDocument();
});

test('leaving the box unchanged saves nothing', async () => {
  csrAPI.projects.getById.mockResolvedValue({ ...PROJECT, utilisationType: 'Periodic' });
  const box = await typeBox();
  await userEvent.click(box);
  await userEvent.tab();
  expect(csrAPI.projects.patch).not.toHaveBeenCalled();
});

test('a refused save says so and keeps what was typed', async () => {
  csrAPI.projects.patch.mockRejectedValue(new Error('Could not reach the server.'));
  const box = await typeBox();
  await userEvent.type(box, 'Tranche');
  await userEvent.tab();

  expect(await screen.findByText('Could not reach the server.')).toBeInTheDocument();
  expect(box).toHaveValue('Tranche');
});

test('a frozen certificate labels the type for the next issue', async () => {
  csrAPI.projects.getById.mockResolvedValue({
    ...PROJECT, status: 'Closed', certificateVersion: 1, certificateFrozenAt: '2026-10-01T10:00:00Z',
  });
  render(<CSRProjectDetailPage />);
  expect(await screen.findByLabelText('Certificate type for the next issue')).toBeInTheDocument();
  expect(screen.getByText(
    'Changing this does not alter the issued version; it applies when the certificate is issued again.',
  )).toBeInTheDocument();
});

test('without the csr edit grant the type is read, not edited', async () => {
  mockCanEditCsr = false;
  csrAPI.projects.getById.mockResolvedValue({ ...PROJECT, utilisationType: 'Tranche / Interim' });
  render(<CSRProjectDetailPage />);
  expect(await screen.findByText('Tranche / Interim')).toBeInTheDocument();
  expect(screen.queryByRole('textbox', { name: 'Certificate type' })).toBeNull();
});

test('a save the server did not apply is not reported as saved', async () => {
  // An older server answers without the field.
  csrAPI.projects.patch.mockResolvedValue({ id: 11, name: 'Grassroots Football' });
  const box = await typeBox();
  await userEvent.type(box, 'Periodic');
  await userEvent.tab();

  expect(await screen.findByText(
    'The certificate type was not saved. Refresh the page and try again.',
  )).toBeInTheDocument();
  expect(screen.queryByText('Certificate type saved.')).toBeNull();
  expect(box).toHaveValue('Periodic');
});

test('Generate Certificate waits for a type still being saved', async () => {
  const { downloadCertificatePdf } = require('../../utils/certificatePdf');
  csrAPI.expenseTags.getAll.mockResolvedValue([
    { id: 1, projectId: 11, manualAmount: '500.00', note: 'Kits', amount: '500.00' },
  ]);
  let finishSave;
  csrAPI.projects.patch.mockReturnValue(new Promise((resolve) => { finishSave = resolve; }));
  csrAPI.utilisationCertificate.mockResolvedValue({ utilisationType: 'Final / Closure' });

  const box = await typeBox();
  await userEvent.type(box, 'Final / Closure');
  const generate = await screen.findByRole('button', { name: 'Generate Certificate' });
  await waitFor(() => expect(generate).toBeEnabled());
  await userEvent.click(generate);

  expect(csrAPI.projects.patch).toHaveBeenCalledTimes(1);
  expect(csrAPI.utilisationCertificate).not.toHaveBeenCalled();

  finishSave({ ...PROJECT, utilisationType: 'Final / Closure' });
  await waitFor(() => expect(csrAPI.utilisationCertificate).toHaveBeenCalledWith('11'));
  await waitFor(() => expect(downloadCertificatePdf).toHaveBeenCalled());
});
