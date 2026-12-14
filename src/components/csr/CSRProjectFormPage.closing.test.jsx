// D-052 (owner, 14 Dec 2026): closing a grant names the promised work still open
// and lets staff go back or close anyway. It never blocks.
import React from 'react';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import CSRProjectFormPage from './CSRProjectFormPage';

const mockNavigate = jest.fn();
jest.mock('react-router-dom', () => ({
  __esModule: true,
  useNavigate: () => mockNavigate,
  useParams: () => ({ id: '11' }),
  useLocation: () => ({ state: null }),
}), { virtual: true });

jest.mock('../../services/api', () => ({
  csrAPI: {
    projects: { getById: jest.fn(), update: jest.fn() },
    workOrders: { getAll: jest.fn() },
    grantCityOptions: jest.fn(),
  },
  configAPI: { getByCategory: jest.fn() },
}));

const { csrAPI, configAPI } = require('../../services/api');

jest.setTimeout(30000);

const GRANT = {
  id: 11, name: 'Ludhiana 2026', funderId: 21, clientName: 'Vardhman', sanctionedAmount: '1000.00',
  startDate: '2026-04-05', endDate: '2027-04-05', status: 'Active', description: '', projectRefId: null, season: '',
};
const WORK = [{
  id: 1,
  deliverables: [
    { id: 1, title: '50 players trained', status: 'In Progress' },
    { id: 2, title: '4 workshops', status: 'Completed' },
    { id: 3, title: '2 camps', status: 'Not Delivered' },
    { id: 4, title: '1 report', status: 'Pending' },
  ],
}];

beforeEach(() => {
  jest.clearAllMocks();
  csrAPI.projects.getById.mockResolvedValue(GRANT);
  csrAPI.projects.update.mockResolvedValue({});
  csrAPI.grantCityOptions.mockResolvedValue([]);
  configAPI.getByCategory.mockImplementation((c) => Promise.resolve(c === 'csr_funder' ? [{ id: 21, value: 'Vardhman' }] : []));
});

const saveAs = async (status) => {
  render(<CSRProjectFormPage />);
  const save = await screen.findByRole('button', { name: /^save$/i });
  await waitFor(() => expect(save).toBeEnabled());
  if (status) await userEvent.selectOptions(screen.getByLabelText(/status/i), status);
  await userEvent.click(save);
};

test('closing names only the work still open, and saves nothing until told to', async () => {
  csrAPI.workOrders.getAll.mockResolvedValue(WORK);
  await saveAs('Closed');
  const ask = await screen.findByRole('dialog', { name: 'These are left. Close anyway?' });
  expect(within(ask).getAllByRole('listitem').map((l) => l.textContent)).toEqual(['50 players trained', '1 report']);
  expect(csrAPI.projects.update).not.toHaveBeenCalled();
  await userEvent.click(within(ask).getByRole('button', { name: 'Close anyway' }));
  await waitFor(() => expect(csrAPI.projects.update).toHaveBeenCalledWith('11', expect.objectContaining({ status: 'Closed' })));
});

test('"Go back and finish" opens the grant on its deliverables and saves nothing', async () => {
  csrAPI.workOrders.getAll.mockResolvedValue(WORK);
  await saveAs('Closed');
  await userEvent.click(await screen.findByRole('button', { name: 'Go back and finish' }));
  expect(mockNavigate).toHaveBeenCalledWith('/csr/11', { state: { tab: 4 } });
  expect(csrAPI.projects.update).not.toHaveBeenCalled();
});

test('with nothing left it closes without asking', async () => {
  csrAPI.workOrders.getAll.mockResolvedValue([{ id: 1, deliverables: WORK[0].deliverables.slice(1, 3) }]);
  await saveAs('Closed');
  await waitFor(() => expect(csrAPI.projects.update).toHaveBeenCalled());
  expect(screen.queryByText(/These are left/)).toBeNull();
});

test('if the check fails it says so instead of closing quietly', async () => {
  csrAPI.workOrders.getAll.mockRejectedValue(new Error('down'));
  await saveAs('Closed');
  const ask = await screen.findByRole('dialog', { name: 'Close this grant?' });
  expect(within(ask).getByText(/Could not check whether any deliverables are still left/)).toBeInTheDocument();
  expect(csrAPI.projects.update).not.toHaveBeenCalled();
});

test('an ordinary save, and one on a grant already Closed, do not ask', async () => {
  await saveAs();
  await waitFor(() => expect(csrAPI.projects.update).toHaveBeenCalledTimes(1));
  expect(csrAPI.workOrders.getAll).not.toHaveBeenCalled();
});
