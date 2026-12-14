import React from 'react';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import '@testing-library/jest-dom';
import { csrAPI } from '../../services/api';
import CSRClientsPage from './CSRClientsPage';

jest.mock('../../services/api', () => ({
  csrAPI: {
    clients: { list: jest.fn(), onboard: jest.fn(), setAccess: jest.fn(), resetPassword: jest.fn(), setYears: jest.fn() },
    projects: { getAll: jest.fn() },
  },
}));

const FUNDER = {
  id: 7, userId: 41, email: 'funder@acme.com', name: 'Acme Funder',
  projectId: 1, projectName: 'Grassroots', isActive: true, createdAt: '2026-10-01',
};

beforeEach(() => {
  jest.clearAllMocks();
  csrAPI.clients.list.mockResolvedValue([FUNDER]);
  csrAPI.projects.getAll.mockResolvedValue([]);
});

const openReset = async () => {
  render(<CSRClientsPage />);
  fireEvent.click(await screen.findByRole('button', { name: 'Reset password' }));
  return screen.getByLabelText('New Password');
};

test('an admin resets a funder password and is told it worked', async () => {
  csrAPI.clients.resetPassword.mockResolvedValue({ success: true, clientUser: FUNDER });
  const input = await openReset();
  fireEvent.change(input, { target: { value: 'Fresh-Temp-2026' } });
  fireEvent.click(screen.getByRole('button', { name: 'Reset Password' }));

  await waitFor(() => expect(csrAPI.clients.resetPassword).toHaveBeenCalledWith(7, 'Fresh-Temp-2026'));
  expect(await screen.findByText('Password reset for funder@acme.com.')).toBeInTheDocument();
  expect(csrAPI.clients.setAccess).not.toHaveBeenCalled();
});

test('a password under 8 characters is stopped before it is sent', async () => {
  const input = await openReset();
  fireEvent.change(input, { target: { value: 'short' } });
  fireEvent.click(screen.getByRole('button', { name: 'Reset Password' }));

  expect(screen.getByText('At least 8 characters')).toBeInTheDocument();
  expect(csrAPI.clients.resetPassword).not.toHaveBeenCalled();
});

test('the server reason is shown when it refuses the password', async () => {
  const err = new Error('Bad request');
  err.response = { status: 400, data: { errors: { password: ['This password is too common.'] } } };
  csrAPI.clients.resetPassword.mockRejectedValue(err);
  const input = await openReset();
  fireEvent.change(input, { target: { value: 'password123' } });
  fireEvent.click(screen.getByRole('button', { name: 'Reset Password' }));

  expect(await screen.findByText('This password is too common.')).toBeInTheDocument();
  expect(screen.getByLabelText('New Password')).toBeInTheDocument();
});

test('each funder row shows its full portal link with a Copy button', async () => {
  csrAPI.clients.list.mockResolvedValue([{ ...FUNDER, portalPath: '/client/dlf/login' }]);
  const writeText = jest.fn().mockResolvedValue();
  Object.assign(navigator, { clipboard: { writeText } });
  render(<CSRClientsPage />);
  expect(await screen.findByText('/client/dlf/login')).toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: 'Copy portal link for funder@acme.com' }));
  await waitFor(() => expect(writeText).toHaveBeenCalledWith(`${window.location.origin}/client/dlf/login`));
  expect(await screen.findByText('Link copied.')).toBeInTheDocument();
});

test('after onboarding, the link, email and password are shown together to send', async () => {
  csrAPI.projects.getAll.mockResolvedValue([{ id: 1, name: 'Football for All', clientName: 'Vardhman Steel' }]);
  csrAPI.clients.onboard.mockResolvedValue({ success: true, clientUser: { ...FUNDER, portalPath: '/client/vardhman-steel/login' } });
  const writeText = jest.fn().mockResolvedValue();
  Object.assign(navigator, { clipboard: { writeText } });
  render(<CSRClientsPage />);
  fireEvent.click(await screen.findByRole('button', { name: /Onboard Funder/ }));
  fireEvent.mouseDown(screen.getByLabelText('Project'));
  fireEvent.click(await screen.findByRole('option', { name: /Vardhman Steel/ }));
  fireEvent.change(screen.getByLabelText('First Name'), { target: { value: 'Asha' } });
  fireEvent.change(screen.getByLabelText('Email'), { target: { value: 'sanskriti@vs.com' } });
  fireEvent.change(screen.getByLabelText('Initial Password'), { target: { value: 'Start-Pass-2026' } });
  fireEvent.click(screen.getByRole('button', { name: 'Create Funder' }));

  expect(await screen.findByText('Send these to the funder')).toBeInTheDocument();
  expect(screen.getByLabelText('Portal link')).toHaveValue(`${window.location.origin}/client/vardhman-steel/login`);
  expect(screen.getByLabelText('Password')).toHaveValue('Start-Pass-2026');
  fireEvent.click(screen.getByRole('button', { name: 'Copy all' }));
  await waitFor(() => expect(writeText).toHaveBeenCalledWith(expect.stringContaining('Password: Start-Pass-2026')));
});

test('a funder login is not created without a name', async () => {
  csrAPI.projects.getAll.mockResolvedValue([{ id: 1, name: 'Football for All', clientName: 'Vardhman Steel' }]);
  render(<CSRClientsPage />);
  fireEvent.click(await screen.findByRole('button', { name: /Onboard Funder/ }));
  fireEvent.mouseDown(screen.getByLabelText('Project'));
  fireEvent.click(await screen.findByRole('option', { name: /Vardhman Steel/ }));
  fireEvent.change(screen.getByLabelText('Email'), { target: { value: 'sanskriti@vs.com' } });
  fireEvent.change(screen.getByLabelText('Initial Password'), { target: { value: 'Start-Pass-2026' } });
  fireEvent.change(screen.getByLabelText('First Name'), { target: { value: '   ' } });
  fireEvent.click(screen.getByRole('button', { name: 'Create Funder' }));
  expect(await screen.findByText('Required')).toBeInTheDocument();
  expect(csrAPI.clients.onboard).not.toHaveBeenCalled();
});

test('a funder whose grant has no portal link is told where to set one up', async () => {
  csrAPI.clients.list.mockResolvedValue([{ ...FUNDER, portalPath: '' }]);
  render(<CSRClientsPage />);
  expect(await screen.findByText('No portal link. Set it up on the Branding page.')).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: /Copy portal link/ })).not.toBeInTheDocument();
});

const GRANTS = [
  { id: 1, name: 'Grassroots', funderId: 11, clientName: 'Acme Foundation', financialYear: '2026-27' },
  { id: 2, name: 'Pilot', funderId: 11, clientName: 'Acme Foundation', financialYear: '2025-26' },
  { id: 3, name: 'Other Corp Grant', funderId: 12, clientName: 'Other Corp', financialYear: '2025-26' },
  { id: 4, name: 'Migrated Grant', funderId: null, clientName: '', financialYear: '2024-25' },
];

test('an admin ticks another year for a funder and the row then names it', async () => {
  csrAPI.projects.getAll.mockResolvedValue(GRANTS);
  csrAPI.clients.setYears.mockResolvedValue({ success: true });
  render(<CSRClientsPage />);
  fireEvent.click(await screen.findByRole('button', { name: 'Other years' }));

  expect(screen.queryByLabelText(/Grassroots/)).not.toBeInTheDocument();
  fireEvent.click(screen.getByLabelText(/Acme Foundation — Pilot · FY 2025-26/));
  csrAPI.clients.list.mockResolvedValue([{ ...FUNDER, extraProjects: [{ id: 2, name: 'Pilot', financialYear: '2025-26' }] }]);
  fireEvent.click(screen.getByRole('button', { name: 'Save' }));

  await waitFor(() => expect(csrAPI.clients.setYears).toHaveBeenCalledWith(7, [2]));
  expect(await screen.findByText('Years updated for funder@acme.com.')).toBeInTheDocument();
  expect(await screen.findByText('Also sees: Pilot (FY 2025-26)')).toBeInTheDocument();
});

test('only grants of the login\'s own funder are offered', async () => {
  csrAPI.projects.getAll.mockResolvedValue(GRANTS);
  render(<CSRClientsPage />);
  fireEvent.click(await screen.findByRole('button', { name: 'Other years' }));
  expect(screen.getByLabelText(/Acme Foundation — Pilot/)).toBeInTheDocument();
  expect(screen.queryByLabelText(/Other Corp Grant/)).not.toBeInTheDocument();
  expect(screen.queryByLabelText(/Migrated Grant/)).not.toBeInTheDocument();
  expect(screen.getAllByRole('checkbox')).toHaveLength(1);
  expect(screen.queryByText(/another funder/)).not.toBeInTheDocument();
});

test('a login whose grant has no funder set is offered no other grant', async () => {
  csrAPI.projects.getAll.mockResolvedValue(GRANTS);
  csrAPI.clients.list.mockResolvedValue([{ ...FUNDER, projectId: 4, projectName: 'Migrated Grant' }]);
  render(<CSRClientsPage />);
  fireEvent.click(await screen.findByRole('button', { name: 'Other years' }));
  expect(screen.getByText('There are no other grants of this funder.')).toBeInTheDocument();
  expect(screen.queryByRole('checkbox')).not.toBeInTheDocument();
});

test('another funder\'s grant already linked stays listed, labelled, and can be unticked', async () => {
  csrAPI.projects.getAll.mockResolvedValue(GRANTS);
  csrAPI.clients.list.mockResolvedValue([{
    ...FUNDER, extraProjects: [{ id: 3, name: 'Other Corp Grant', financialYear: '2025-26' }],
  }]);
  csrAPI.clients.setYears.mockResolvedValue({ success: true });
  render(<CSRClientsPage />);
  fireEvent.click(await screen.findByRole('button', { name: 'Other years' }));

  const foreign = screen.getByLabelText(/Other Corp — Other Corp Grant · FY 2025-26 \(another funder\)/);
  expect(foreign).toBeChecked();
  expect(screen.getAllByText(/another funder/)).toHaveLength(1);
  expect(screen.queryByLabelText(/Migrated Grant/)).not.toBeInTheDocument();
  fireEvent.click(foreign);
  fireEvent.click(screen.getByRole('button', { name: 'Save' }));
  await waitFor(() => expect(csrAPI.clients.setYears).toHaveBeenCalledWith(7, []));
});

test('the server\'s reason is shown when it refuses a grant', async () => {
  const reason = 'Not the same funder: Other Corp Grant is funded by Other Corp (this login is for Acme Foundation).';
  const err = new Error('Bad request');
  err.response = { status: 400, data: { success: false, errors: { extraProjectIds: reason } } };
  csrAPI.clients.setYears.mockRejectedValue(err);
  csrAPI.projects.getAll.mockResolvedValue(GRANTS);
  render(<CSRClientsPage />);
  fireEvent.click(await screen.findByRole('button', { name: 'Other years' }));
  fireEvent.click(screen.getByLabelText(/Acme Foundation — Pilot/));
  fireEvent.click(screen.getByRole('button', { name: 'Save' }));

  expect(await screen.findByText(reason)).toBeInTheDocument();
  expect(screen.getByRole('dialog', { name: 'Other years' })).toBeInTheDocument();
});

test('unticking a year sends the smaller list', async () => {
  csrAPI.projects.getAll.mockResolvedValue(GRANTS);
  csrAPI.clients.list.mockResolvedValue([{ ...FUNDER, extraProjects: [{ id: 2, name: 'Pilot', financialYear: '2025-26' }] }]);
  csrAPI.clients.setYears.mockResolvedValue({ success: true });
  render(<CSRClientsPage />);
  fireEvent.click(await screen.findByRole('button', { name: 'Other years' }));
  const pilot = screen.getByLabelText(/Acme Foundation — Pilot/);
  expect(pilot).toBeChecked();
  fireEvent.click(pilot);
  fireEvent.click(screen.getByRole('button', { name: 'Save' }));
  await waitFor(() => expect(csrAPI.clients.setYears).toHaveBeenCalledWith(7, []));
});

test('D-048: the reset dialog does not claim open sessions end', async () => {
  await openReset();
  expect(screen.getByText('Sets a new password for funder@acme.com. They sign in with this one from now on.'))
    .toBeInTheDocument();
  expect(screen.queryByText(/signed out/)).toBeNull();
});
