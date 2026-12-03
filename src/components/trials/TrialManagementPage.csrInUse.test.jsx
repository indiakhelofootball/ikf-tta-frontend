// D-022: deleting a project from the list, when CSR uses one of its cities, is
// asked about with the server's explanation, never refused.
import React from 'react';
import { render, screen, fireEvent, waitFor, within } from '@testing-library/react';
import '@testing-library/jest-dom';
import TrialManagementPage from './TrialManagementPage';

jest.mock('../../services/api', () => ({
  trialsAPI: { getAll: jest.fn(), delete: jest.fn() },
}));

jest.mock('../../hooks/useRefetchOnFocus', () => ({ __esModule: true, default: () => {} }));

jest.mock('./TrialCard', () => ({
  __esModule: true,
  default: ({ trial, onDelete }) => (
    <button type="button" onClick={() => onDelete(trial)}>{`Delete ${trial.trialName}`}</button>
  ),
}));

jest.mock('./TrialEditModal', () => ({ __esModule: true, default: () => null }));

const { trialsAPI } = require('../../services/api');

// The first render of an MUI-heavy page is slow when the whole suite runs in parallel.
jest.setTimeout(30000);
const SLOW = { timeout: 15000 };

const TRIAL = {
  id: 7, trialName: 'Regular Season 6', trialCode: 'TRL-S6-REG-001', season: 'Season 6',
  trialType: 'Regular', status: 'Active', assignedCities: [],
};
const DETAIL = 'This city is used in CSR: 1 grant(s) (Vardhman 2026), 0 activity(ies), 0 athlete(s). '
  + 'Removing it takes it off those records.';

const csrInUse = () => {
  const err = new Error(DETAIL);
  err.response = { status: 409, data: { code: 'csr_in_use', detail: DETAIL } };
  return err;
};

beforeEach(() => {
  jest.clearAllMocks();
  trialsAPI.getAll.mockResolvedValue({ trials: [TRIAL], total: 1 });
});

const deleteFromList = async () => {
  render(<TrialManagementPage />);
  fireEvent.click(await screen.findByRole('button', { name: 'Delete Regular Season 6' }, SLOW));
  const ask = await screen.findByRole('dialog');
  fireEvent.change(within(ask).getByPlaceholderText('DELETE'), { target: { value: 'DELETE' } });
  fireEvent.click(within(ask).getByRole('button', { name: 'Delete Trial' }));
  return screen.findByRole('dialog', { name: 'Used in CSR' });
};

test('Cancel sends nothing more', async () => {
  trialsAPI.delete.mockRejectedValueOnce(csrInUse());
  const dialog = await deleteFromList();
  expect(within(dialog).getByText(DETAIL)).toBeInTheDocument();
  expect(trialsAPI.delete).toHaveBeenCalledWith(7, { confirmCsr: false });

  fireEvent.click(within(dialog).getByRole('button', { name: 'Cancel' }));

  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
  expect(trialsAPI.delete).toHaveBeenCalledTimes(1);
});

test('Remove anyway resends the delete with confirmCsr', async () => {
  trialsAPI.delete.mockRejectedValueOnce(csrInUse()).mockResolvedValueOnce({});
  const dialog = await deleteFromList();

  fireEvent.click(within(dialog).getByRole('button', { name: 'Remove anyway' }));

  await waitFor(() => expect(trialsAPI.delete).toHaveBeenCalledTimes(2));
  expect(trialsAPI.delete).toHaveBeenLastCalledWith(7, { confirmCsr: true });
  expect(await screen.findByText('Project deleted')).toBeInTheDocument();
});
