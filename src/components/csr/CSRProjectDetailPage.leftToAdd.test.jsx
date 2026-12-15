// D-052 (owner, 14 Dec 2026): a deliverable is anything promised, Add Deliverable
// is where staff can see it, and the grant says what it does not have yet.
import React from 'react';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import CSRProjectDetailPage from './CSRProjectDetailPage';

const mockNavigate = jest.fn();
let mockTab;
jest.mock('react-router-dom', () => ({
  __esModule: true,
  useNavigate: () => mockNavigate,
  useParams: () => ({ id: '11' }),
  useLocation: () => ({ pathname: '/csr/11', state: mockTab === undefined ? null : { tab: mockTab } }),
}), { virtual: true });

jest.mock('../../services/api', () => ({
  csrAPI: {
    projects: { getById: jest.fn() },
    activities: { getAll: jest.fn() },
    reports: { getAll: jest.fn() },
    contacts: { getAll: jest.fn() },
    activityTypes: { getAll: jest.fn() },
    expenseTags: { getAll: jest.fn() },
    athletes: { getAll: jest.fn() },
    workOrders: { getAll: jest.fn() },
    deliverables: { create: jest.fn() },
    grantTrials: jest.fn(),
  },
}));

let mockEdit = true;
jest.mock('../../auth/useGrants', () => ({
  __esModule: true,
  default: () => ({ canEdit: () => mockEdit, canView: () => true, isSuper: false }),
}));
jest.mock('../../utils/certificatePdf', () => ({ downloadCertificatePdf: jest.fn() }));

const { csrAPI } = require('../../services/api');

jest.setTimeout(30000);

const GRANT = {
  id: 11, name: 'Ludhiana 2026', clientName: 'Vardhman', sanctionedAmount: '1000000.00', status: 'Active',
  projectRefId: 7, ttaProjectName: 'IKF Season 6 Trials', season: 'Season 6', cities: [{ id: 1, cityName: 'Kota' }],
};
const contract = (id, deliverables = []) => ({ id, reference: `C-${id}`, title: '', amount: '1.00', deliverables });
const ALL = ['Record Contract', 'Add Deliverable', 'Add Activity', 'Add Report', 'Tag Expense'];

beforeEach(() => {
  jest.clearAllMocks();
  mockEdit = true;
  mockTab = undefined;
  csrAPI.projects.getById.mockResolvedValue(GRANT);
  ['activities', 'reports', 'contacts', 'activityTypes', 'expenseTags', 'athletes', 'workOrders']
    .forEach((k) => csrAPI[k].getAll.mockResolvedValue([]));
  csrAPI.grantTrials.mockResolvedValue([]);
  csrAPI.deliverables.create.mockResolvedValue({});
});

const left = async () => (await screen.findByText('These are left. Do you still want to add them?')).closest('[role=alert]');
const labels = (box) => within(box).getAllByRole('button').map((b) => b.textContent).filter(Boolean);

test('an empty grant lists everything left, and each button opens its form', async () => {
  render(<CSRProjectDetailPage />);
  const box = await left();
  await waitFor(() => expect(labels(box)).toEqual(ALL));
  await userEvent.click(within(box).getByRole('button', { name: 'Add Activity' }));
  expect(mockNavigate).toHaveBeenCalledWith('/csr/activities/new?project=11');
  await userEvent.click(within(box).getByRole('button', { name: 'Tag Expense' }));
  expect(mockNavigate).toHaveBeenCalledWith('/csr/expenses/new?project=11');
});

test('only what is missing is listed, and nothing at all once it is all there', async () => {
  csrAPI.workOrders.getAll.mockResolvedValue([contract(1)]);
  csrAPI.reports.getAll.mockResolvedValue([{ id: 1, title: 'R' }]);
  const { unmount } = render(<CSRProjectDetailPage />);
  const box = await left();
  await waitFor(() => expect(labels(box)).toEqual(['Add Deliverable', 'Add Activity', 'Tag Expense']));
  unmount();

  csrAPI.workOrders.getAll.mockResolvedValue([contract(1, [{ id: 5, title: 'Players', status: 'Pending' }])]);
  csrAPI.activities.getAll.mockResolvedValue([{ id: 1, title: 'A', status: 'Planned' }]);
  csrAPI.expenseTags.getAll.mockResolvedValue([{ id: 1, projectId: 11, amount: '1.00', note: 'Kits' }]);
  render(<CSRProjectDetailPage />);
  await screen.findByRole('tab', { name: 'Activities (1)' });
  await waitFor(() => expect(screen.queryByText(/These are left/)).toBeNull());
});

test('a list that could not be read is never called missing', async () => {
  csrAPI.workOrders.getAll.mockRejectedValue(new Error('down'));
  csrAPI.activities.getAll.mockRejectedValue(new Error('down'));
  csrAPI.expenseTags.getAll.mockRejectedValue(new Error('down'));
  render(<CSRProjectDetailPage />);
  expect(labels(await left())).toEqual(['Add Report']);
});

test('"Not now" hides it; view-only staff and a Closed grant never see it', async () => {
  const { unmount } = render(<CSRProjectDetailPage />);
  await userEvent.click(within(await left()).getByRole('button', { name: 'Not now' }));
  expect(screen.queryByText(/These are left/)).toBeNull();
  unmount();

  mockEdit = false;
  const viewer = render(<CSRProjectDetailPage />);
  await screen.findByRole('tab', { name: 'Overview' });
  expect(screen.queryByText(/These are left/)).toBeNull();
  viewer.unmount();

  mockEdit = true;
  csrAPI.projects.getById.mockResolvedValue({ ...GRANT, status: 'Closed' });
  render(<CSRProjectDetailPage />);
  await screen.findByRole('tab', { name: 'Overview' });
  expect(screen.queryByText(/These are left/)).toBeNull();
});

test('Add Deliverable with no contract asks for the contract first, then opens it', async () => {
  render(<CSRProjectDetailPage />);
  await userEvent.click(within(await left()).getByRole('button', { name: 'Add Deliverable' }));
  const ask = await screen.findByRole('dialog', { name: 'Record the contract first' });
  expect(screen.getByRole('tab', { name: 'Contracts & Deliverables', hidden: true })).toHaveAttribute('aria-selected', 'true');
  await userEvent.click(within(ask).getByRole('button', { name: 'Record Contract' }));
  expect(await screen.findByLabelText(/amount/i)).toBeInTheDocument();
});

test('with one contract the deliverable goes straight onto it', async () => {
  mockTab = 4;
  csrAPI.workOrders.getAll.mockResolvedValue([contract(1)]);
  render(<CSRProjectDetailPage />);
  expect(await screen.findByText(/A deliverable is anything promised to the funder/)).toBeInTheDocument();
  await waitFor(() => expect(screen.getByRole('button', { name: 'Add Deliverable' })).toBeEnabled());
  await userEvent.click(screen.getByRole('button', { name: 'Add Deliverable' }));
  const form = await screen.findByRole('dialog');
  expect(within(form).queryByLabelText('Contract')).toBeNull();
  await userEvent.type(within(form).getByLabelText('Title'), '50 players trained');
  await userEvent.click(within(form).getByRole('button', { name: 'Save' }));
  await waitFor(() => expect(csrAPI.deliverables.create).toHaveBeenCalledWith(
    expect.objectContaining({ title: '50 players trained', workOrderId: 1 }),
  ));
});

test('with several contracts the form asks which one, and will not save without it', async () => {
  mockTab = 4;
  csrAPI.workOrders.getAll.mockResolvedValue([contract(1), contract(2)]);
  render(<CSRProjectDetailPage />);
  await waitFor(() => expect(screen.getByRole('button', { name: 'Add Deliverable' })).toBeEnabled());
  await userEvent.click(screen.getByRole('button', { name: 'Add Deliverable' }));
  const form = await screen.findByRole('dialog');
  await userEvent.type(within(form).getByLabelText('Title'), '4 workshops');
  await userEvent.click(within(form).getByRole('button', { name: 'Save' }));
  expect(await within(form).findByText('Pick the contract')).toBeInTheDocument();
  expect(csrAPI.deliverables.create).not.toHaveBeenCalled();
  await userEvent.click(within(form).getByLabelText('Contract'));
  await userEvent.click(await screen.findByRole('option', { name: 'C-2' }));
  await userEvent.click(within(form).getByRole('button', { name: 'Save' }));
  await waitFor(() => expect(csrAPI.deliverables.create).toHaveBeenCalledWith(
    expect.objectContaining({ title: '4 workshops', workOrderId: 2 }),
  ));
});

test('a trial named after its own code shows the project name, not the code twice', async () => {
  csrAPI.grantTrials.mockResolvedValue([
    { id: 1, trialCode: 'TRI-S6-001', trialName: 'TRI-S6-001', season: 'Season 6', status: 'Active' },
    { id: 2, trialCode: 'TRL-2', trialName: 'Kota Finals', season: 'Season 6', status: 'Active' },
  ]);
  render(<CSRProjectDetailPage />);
  expect(await screen.findAllByText('TRI-S6-001')).toHaveLength(1);
  expect(screen.getByText('Kota Finals')).toBeInTheDocument();
});

// Owner, 15 Dec 2026: deliverable numbers stay typed by hand, and the tab shows
// what the grant has recorded beside them, so a mismatch is visible.
test('the deliverables tab shows the activities and athletes the grant has recorded', async () => {
  mockTab = 4;
  csrAPI.activities.getAll.mockResolvedValue([
    { id: 1, title: 'A', status: 'Completed' }, { id: 2, title: 'B', status: 'Planned' },
    { id: 3, title: 'C', status: 'Completed' },
  ]);
  csrAPI.athletes.getAll.mockResolvedValue([{ id: 1, fullName: 'Asha' }]);
  render(<CSRProjectDetailPage />);
  expect(await screen.findByText(
    'Recorded on this grant so far: 3 activities (2 completed) and 1 athlete. Deliverable numbers are typed by hand, so check them against these.',
  )).toBeInTheDocument();
});

test('the recorded line is left out when the activities could not be read, rather than showing 0', async () => {
  mockTab = 4;
  csrAPI.activities.getAll.mockRejectedValue(new Error('down'));
  render(<CSRProjectDetailPage />);
  expect(await screen.findByText(/A deliverable is anything promised to the funder/)).toBeInTheDocument();
  await screen.findByRole('tab', { name: 'Activities' });
  expect(screen.queryByText(/Recorded on this grant so far/)).toBeNull();
});
