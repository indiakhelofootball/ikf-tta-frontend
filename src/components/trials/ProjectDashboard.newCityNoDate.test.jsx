// Owner, 14 Dec 2026: a new city starts with no date. It used to be given
// 10 July of the current year whenever nobody picked one.
import React from 'react';
import { render, screen, fireEvent, waitFor, within } from '@testing-library/react';
import '@testing-library/jest-dom';
import ProjectDashboard from './ProjectDashboard';

jest.mock('react-router-dom', () => ({
  __esModule: true,
  useParams: () => ({ id: '7' }),
  useNavigate: () => jest.fn(),
}), { virtual: true });

jest.mock('../../services/api', () => ({
  trialsAPI: { getById: jest.fn(), addCity: jest.fn() },
}));

jest.mock('../../auth/useGrants', () => ({
  __esModule: true,
  default: () => ({ canEdit: () => true, canView: () => true, isSuper: true }),
}));

jest.mock('../../hooks/useRefetchOnFocus', () => ({ __esModule: true, default: () => {} }));

const { trialsAPI } = require('../../services/api');

jest.setTimeout(60000);

const TRIAL = {
  id: 7, trialName: 'TRI-S6-001', trialCode: 'TRI-S6-001', season: 'Season 6',
  trialType: 'IKF Season 6 Trials', tierType: 'Not Any', scheduleType: 'Tentative', status: 'Active',
  assignedCities: [],
};

beforeEach(() => {
  jest.clearAllMocks();
  trialsAPI.getById.mockResolvedValue({ trial: TRIAL });
  trialsAPI.addCity.mockResolvedValue({ trial: TRIAL });
});

const pick = async (input, name) => {
  fireEvent.mouseDown(input);
  fireEvent.change(input, { target: { value: name } });
  fireEvent.click(await screen.findByRole('option', { name }));
};

const YEAR = new Date().getFullYear();
const sent = () => trialsAPI.addCity.mock.calls.map(([, city]) => city);

const emptyMonth = () => screen.getAllByRole('combobox').find((el) => el.textContent === 'Select month');

const openAddForm = async (city) => {
  render(<ProjectDashboard />);
  fireEvent.click(await screen.findByRole('button', { name: 'Add Trial Location' }, { timeout: 15000 }));
  await pick(screen.getByPlaceholderText('State...'), 'Jharkhand');
  await pick(screen.getByPlaceholderText('City...'), city);
};

test('Add Trial Location starts with no month or date, and saves none', async () => {
  await openAddForm('Godda');
  expect(emptyMonth()).toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: 'Save Location' }));
  await waitFor(() => expect(trialsAPI.addCity).toHaveBeenCalledTimes(1));
  expect(sent()[0]).toMatchObject({ cityName: 'Godda', state: 'Jharkhand', tentativeMonth: '', tentativeDate: null });
});

test('a month picked on Add Trial Location still fills the 10th, as before', async () => {
  await openAddForm('Godda');
  fireEvent.mouseDown(emptyMonth());
  fireEvent.click(await screen.findByRole('option', { name: 'November' }));
  fireEvent.click(screen.getByRole('button', { name: 'Save Location' }));
  await waitFor(() => expect(trialsAPI.addCity).toHaveBeenCalledTimes(1));
  expect(sent()[0]).toMatchObject({ tentativeMonth: 'November', tentativeDate: `${YEAR}-11-10` });
});

test('Bulk Add saves a row with no date as no date, and keeps a date that was picked', async () => {
  render(<ProjectDashboard />);
  fireEvent.click(await screen.findByRole('button', { name: 'Bulk Add' }, { timeout: 15000 }));
  const dialog = await screen.findByRole('dialog');
  expect(within(dialog).queryByText(/10 July/)).toBeNull();
  const states = within(dialog).getAllByPlaceholderText('State...');
  await pick(states[0], 'Jharkhand');
  await pick(within(dialog).getAllByPlaceholderText('City...')[0], 'Godda');
  await pick(states[1], 'Jharkhand');
  await pick(within(dialog).getAllByPlaceholderText('City...')[1], 'Ranchi');
  const secondRow = within(dialog).getAllByRole('row')[2];
  fireEvent.mouseDown(within(secondRow).getAllByRole('combobox').pop());
  fireEvent.click(await screen.findByRole('option', { name: 'November' }));
  fireEvent.click(within(dialog).getByRole('button', { name: 'Confirm' }));
  await waitFor(() => expect(trialsAPI.addCity).toHaveBeenCalledTimes(2));
  expect(sent()[0]).toMatchObject({ cityName: 'Godda', tentativeMonth: '', tentativeDate: null });
  expect(sent()[1]).toMatchObject({ cityName: 'Ranchi', tentativeMonth: 'November', tentativeDate: `${YEAR}-11-10` });
});
