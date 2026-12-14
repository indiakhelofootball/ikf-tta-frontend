// Edit REP may assign a city before the project has it (that is how planning
// runs), but it used to say nothing, and work orders then could not offer the
// city (Godda on IKF Season 6 Trials, 14 Dec 2026).

import React from 'react';
import { render, screen, waitFor, fireEvent } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import '@testing-library/jest-dom';

import { trialsAPI, repAPI } from '../../services/api';
import REPModal from './REPModal';

jest.mock('../../services/api', () => ({
  trialsAPI: { getAll: jest.fn(), addCity: jest.fn() },
  repAPI: {
    getAll: jest.fn(),
    getOptions: jest.fn(),
    addAssignment: jest.fn(),
    updateAssignment: jest.fn(),
    deleteAssignment: jest.fn(),
  },
}));

const trial = (...cities) => ({
  id: 1, trialType: 'IKF Season 6 Trials', season: 'Season 6',
  assignedCities: cities.map((cityName) => ({ cityName, state: 'Jharkhand' })),
});

const REP = {
  id: 8, repName: 'Salience Foundation', contactName: 'R', phone: '9876543210', email: 'r@e.test',
  cityAssignments: [{ id: 5, trialId: 1, trialType: 'IKF Season 6 Trials', trialSeason: 'Season 6', state: 'Jharkhand', city: 'Ranchi' }],
};

const NOTE = /Work orders offer Godda only once it is in the project/;

beforeEach(() => {
  jest.clearAllMocks();
  trialsAPI.getAll.mockResolvedValue({ trials: [trial('Ranchi')] });
  trialsAPI.addCity.mockResolvedValue({});
  repAPI.getOptions.mockResolvedValue({ reps: [] });
  repAPI.getAll.mockResolvedValue({ reps: [] });
  // Rejected so the modal stays open: a success reloads the page.
  repAPI.addAssignment.mockRejectedValue(new Error('stop here'));
});

async function assign(city) {
  render(<REPModal open onClose={() => {}} onSave={() => {}} editingREP={REP} />);
  await waitFor(() => expect(trialsAPI.getAll).toHaveBeenCalled());
  await userEvent.click(await screen.findByRole('button', { name: 'Assign New Trial' }));
  // The Project select has no accessible name: it is the one just before State.
  const state = screen.getByPlaceholderText('Select state');
  const project = screen.getAllByRole('combobox').filter((el) => el !== state
    && el.compareDocumentPosition(state) === Node.DOCUMENT_POSITION_FOLLOWING).pop();
  fireEvent.mouseDown(project);
  await userEvent.click(await screen.findByRole('option', { name: /IKF Season 6 Trials/ }));
  fireEvent.change(state, { target: { value: 'Jharkhand' } });
  await userEvent.click(await screen.findByRole('option', { name: 'Jharkhand' }));
  fireEvent.change(screen.getByPlaceholderText('Select city'), { target: { value: city } });
  await userEvent.click(await screen.findByRole('option', { name: city }));
}

test('a city the project lacks is said so, and can still be saved', async () => {
  await assign('Godda');
  expect(screen.getByText('City not in project yet')).toBeInTheDocument();
  expect(screen.getByText(NOTE)).toBeInTheDocument();
  const save = screen.getByRole('button', { name: 'Save Assignment' });
  expect(save).toBeEnabled();
  await userEvent.click(save);
  await waitFor(() => expect(repAPI.addAssignment).toHaveBeenCalledWith(
    8, expect.objectContaining({ trialId: 1, city: 'Godda', state: 'Jharkhand' }),
  ));
  expect(trialsAPI.addCity).not.toHaveBeenCalled();
}, 60000);

test('"Add Godda to project" adds the city and clears the note', async () => {
  await assign('Godda');
  trialsAPI.getAll.mockResolvedValue({ trials: [trial('Ranchi', 'Godda')] });
  await userEvent.click(screen.getByRole('button', { name: 'Add Godda to project' }));
  await waitFor(() => expect(screen.queryByText(NOTE)).toBeNull());
  expect(trialsAPI.addCity).toHaveBeenCalledWith(
    1, expect.objectContaining({ cityName: 'Godda', state: 'Jharkhand', tentativeMonth: null, tentativeDate: null }),
  );
  expect(repAPI.addAssignment).not.toHaveBeenCalled();
}, 60000);

test('a city already in the project shows no note', async () => {
  await assign('Ranchi');
  expect(screen.queryByText('City not in project yet')).toBeNull();
  expect(screen.getByRole('button', { name: 'Save Assignment' })).toBeEnabled();
}, 60000);

const CARD_NOTE = 'City not in project yet. Work orders offer it only once it is added to the project.';
const card = (city, state = 'Jharkhand') => ({
  ...REP, cityAssignments: [{ ...REP.cityAssignments[0], city, state }],
});

test('a saved city the project lacks is marked on its card', async () => {
  render(<REPModal open onClose={() => {}} onSave={() => {}} editingREP={card('Godda')} />);
  expect(await screen.findByText(CARD_NOTE)).toBeInTheDocument();
});

test('a saved city the project has is not marked, whatever the case or spaces', async () => {
  render(<REPModal open onClose={() => {}} onSave={() => {}} editingREP={card(' ranchi ', 'JHARKHAND')} />);
  await waitFor(() => expect(trialsAPI.getAll).toHaveBeenCalled());
  await screen.findByRole('button', { name: 'Assign New Trial' });
  expect(screen.queryByText(CARD_NOTE)).toBeNull();
});

test('renaming the city with the pencil to one the project lacks marks it while typing', async () => {
  render(<REPModal open onClose={() => {}} onSave={() => {}} editingREP={card('Ranchi')} />);
  await waitFor(() => expect(trialsAPI.getAll).toHaveBeenCalled());
  await userEvent.click((await screen.findAllByTestId('EditIcon'))[0]);
  const city = screen.getByDisplayValue('Ranchi');
  expect(screen.queryByText(CARD_NOTE)).toBeNull();
  fireEvent.change(city, { target: { value: 'Godda' } });
  expect(screen.getByText(CARD_NOTE)).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Save Changes' })).toBeEnabled();
});
