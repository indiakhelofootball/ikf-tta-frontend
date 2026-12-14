// D-022: removing a city or a project that CSR still uses is asked about, never
// refused. The server answers 409 csr_in_use with its own explanation; the
// screen shows it with "Cancel" and "Remove anyway", and only the second resends,
// with confirmCsr.
import React from 'react';
import { render, screen, fireEvent, waitFor, within } from '@testing-library/react';
import '@testing-library/jest-dom';
import ProjectDashboard from './ProjectDashboard';

const mockNavigate = jest.fn();
jest.mock('react-router-dom', () => ({
  __esModule: true,
  useParams: () => ({ id: '7' }),
  useNavigate: () => mockNavigate,
}), { virtual: true });

jest.mock('../../services/api', () => ({
  trialsAPI: { getById: jest.fn(), removeCity: jest.fn(), delete: jest.fn() },
}));

jest.mock('../../auth/useGrants', () => ({
  __esModule: true,
  default: () => ({ canEdit: () => true, canView: () => true, isSuper: true }),
}));

jest.mock('../../hooks/useRefetchOnFocus', () => ({ __esModule: true, default: () => {} }));

const { trialsAPI } = require('../../services/api');

// The first render of an MUI-heavy page is slow when the whole suite runs in parallel.
jest.setTimeout(30000);
const SLOW = { timeout: 15000 };

const KOTA = { code: 'IKF-RJ-KOT-001', cityName: 'Kota', state: 'Rajasthan', region: 'Kota', confirmed: false };
const TRIAL = {
  id: 7, trialName: 'Regular Season 6', trialCode: 'TRL-S6-REG-001', season: 'Season 6',
  trialType: 'Regular', tierType: 'Not Any', scheduleType: 'Tentative', status: 'Active',
  assignedCities: [KOTA],
};
const DETAIL = 'This city is used in CSR: 1 grant (Vardhman 2026), 0 activities, 2 athletes. '
  + 'Removing it takes it off those records.';

const csrInUse = () => {
  const err = new Error(DETAIL);
  err.response = {
    status: 409,
    data: { code: 'csr_in_use', detail: DETAIL, csrUse: { grants: [{ id: 3, name: 'Vardhman 2026' }], activities: 0, athletes: 2 } },
  };
  return err;
};

beforeEach(() => {
  jest.clearAllMocks();
  trialsAPI.getById.mockResolvedValue({ trial: TRIAL });
});

const askToRemoveKota = async () => {
  render(<ProjectDashboard />);
  fireEvent.click(await screen.findByRole('button', { name: 'Remove city' }, SLOW));
  const ask = await screen.findByRole('dialog');
  fireEvent.click(within(ask).getByRole('button', { name: 'Remove' }));
};

test('a city CSR uses shows the server\'s explanation instead of failing', async () => {
  trialsAPI.removeCity.mockRejectedValueOnce(csrInUse());
  await askToRemoveKota();

  const dialog = await screen.findByRole('dialog', { name: 'Used in CSR' });
  expect(within(dialog).getByText(DETAIL)).toBeInTheDocument();
  expect(within(dialog).getByRole('button', { name: 'Cancel' })).toBeInTheDocument();
  expect(within(dialog).getByRole('button', { name: 'Remove anyway' })).toBeInTheDocument();
  expect(trialsAPI.removeCity).toHaveBeenCalledTimes(1);
  expect(trialsAPI.removeCity).toHaveBeenCalledWith('7', 'IKF-RJ-KOT-001', { confirmCsr: false });
});

test('Cancel sends nothing more and closes the question', async () => {
  trialsAPI.removeCity.mockRejectedValueOnce(csrInUse());
  await askToRemoveKota();
  const dialog = await screen.findByRole('dialog', { name: 'Used in CSR' });

  fireEvent.click(within(dialog).getByRole('button', { name: 'Cancel' }));

  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
  expect(trialsAPI.removeCity).toHaveBeenCalledTimes(1);
});

test('Remove anyway resends the removal with confirmCsr', async () => {
  trialsAPI.removeCity
    .mockRejectedValueOnce(csrInUse())
    .mockResolvedValueOnce({ trial: { ...TRIAL, assignedCities: [] } });
  await askToRemoveKota();
  const dialog = await screen.findByRole('dialog', { name: 'Used in CSR' });

  fireEvent.click(within(dialog).getByRole('button', { name: 'Remove anyway' }));

  await waitFor(() => expect(trialsAPI.removeCity).toHaveBeenCalledTimes(2));
  expect(trialsAPI.removeCity).toHaveBeenLastCalledWith('7', 'IKF-RJ-KOT-001', { confirmCsr: true });
  expect(await screen.findByText('Region removed')).toBeInTheDocument();
  await waitFor(() => expect(screen.queryByRole('dialog', { name: 'Used in CSR' })).not.toBeInTheDocument());
});

test('any other failure is still reported, with no CSR question', async () => {
  const err = new Error('Cannot remove Kota — Kota United still assigned there.');
  err.response = { status: 409, data: { error: err.message } };
  trialsAPI.removeCity.mockRejectedValueOnce(err);
  await askToRemoveKota();

  expect(await screen.findByText(err.message)).toBeInTheDocument();
  expect(screen.queryByRole('dialog', { name: 'Used in CSR' })).not.toBeInTheDocument();
  expect(trialsAPI.removeCity).toHaveBeenCalledTimes(1);
});

const askToDeleteProject = async () => {
  render(<ProjectDashboard />);
  fireEvent.click(await screen.findByRole('button', { name: /delete/i }, SLOW));
  const ask = await screen.findByRole('dialog', { name: /Delete Trial\?/ });
  fireEvent.change(within(ask).getByPlaceholderText('DELETE'), { target: { value: 'DELETE' } });
  fireEvent.click(within(ask).getByRole('button', { name: 'Delete Trial' }));
  return ask;
};

test('a project delete that fails for another reason says why in the dialog, which stays usable', async () => {
  const err = new Error('This trial has payment requests against it.');
  err.response = { status: 400, data: { detail: err.message } };
  trialsAPI.delete.mockRejectedValueOnce(err).mockResolvedValueOnce({});
  const ask = await askToDeleteProject();

  expect(await within(ask).findByText(err.message)).toBeInTheDocument();
  expect(screen.getByRole('dialog', { name: /Delete Trial\?/ })).toBe(ask);
  expect(within(ask).getByRole('button', { name: 'Delete Trial' })).toBeEnabled();
  expect(within(ask).getByRole('button', { name: 'Cancel' })).toBeEnabled();
  expect(screen.queryByRole('dialog', { name: 'Used in CSR' })).not.toBeInTheDocument();
  expect(mockNavigate).not.toHaveBeenCalled();

  fireEvent.click(within(ask).getByRole('button', { name: 'Delete Trial' }));
  await waitFor(() => expect(mockNavigate).toHaveBeenCalledWith('/trials'));
  expect(trialsAPI.delete).toHaveBeenCalledTimes(2);
  expect(trialsAPI.delete).toHaveBeenLastCalledWith(7, { confirmCsr: false });
});

test('a failed project delete with no message from the server still says it failed', async () => {
  trialsAPI.delete.mockRejectedValueOnce(new Error(''));
  const ask = await askToDeleteProject();

  expect(await within(ask).findByText('Could not delete this trial. Try again.')).toBeInTheDocument();
  expect(within(ask).getByRole('button', { name: 'Delete Trial' })).toBeEnabled();
});

test('a project CSR uses closes the delete dialog for the CSR question, as before', async () => {
  trialsAPI.delete.mockRejectedValueOnce(csrInUse());
  await askToDeleteProject();

  const csr = await screen.findByRole('dialog', { name: 'Used in CSR' });
  expect(within(csr).getByText(DETAIL)).toBeInTheDocument();
  await waitFor(() => expect(screen.queryByRole('dialog', { name: /Delete Trial\?/ })).not.toBeInTheDocument());

  fireEvent.click(within(csr).getByRole('button', { name: 'Cancel' }));
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
  fireEvent.click(screen.getByRole('button', { name: /delete/i }));
  const again = await screen.findByRole('dialog', { name: /Delete Trial\?/ });
  expect(within(again).getByPlaceholderText('DELETE')).toHaveValue('');
  expect(within(again).getByRole('button', { name: 'Delete Trial' })).toBeDisabled();
  expect(trialsAPI.delete).toHaveBeenCalledTimes(1);
});

test('deleting the project asks the same way and resends with confirmCsr', async () => {
  trialsAPI.delete.mockRejectedValueOnce(csrInUse()).mockResolvedValueOnce({});
  render(<ProjectDashboard />);
  fireEvent.click(await screen.findByRole('button', { name: /delete/i }, SLOW));
  const ask = await screen.findByRole('dialog');
  fireEvent.change(within(ask).getByPlaceholderText('DELETE'), { target: { value: 'DELETE' } });
  fireEvent.click(within(ask).getByRole('button', { name: 'Delete Trial' }));

  const dialog = await screen.findByRole('dialog', { name: 'Used in CSR' });
  expect(trialsAPI.delete).toHaveBeenCalledWith(7, { confirmCsr: false });
  expect(mockNavigate).not.toHaveBeenCalled();

  fireEvent.click(within(dialog).getByRole('button', { name: 'Remove anyway' }));
  await waitFor(() => expect(mockNavigate).toHaveBeenCalledWith('/trials'));
  expect(trialsAPI.delete).toHaveBeenLastCalledWith(7, { confirmCsr: true });
});
