// D-044 (owner, 3 Dec 2026): Programmes & Workshops is kept in CSR. A CSR
// editor adds, renames and removes entries; a read-only CSR user sees the list
// only. A rename goes through the backend rename so every activity holding the
// row by ForeignKey follows it.
import React from 'react';
import { render, screen, waitFor, fireEvent } from '@testing-library/react';
import '@testing-library/jest-dom';

jest.mock('react-router-dom', () => ({ __esModule: true, useNavigate: () => jest.fn() }), {
  virtual: true,
});

jest.mock('../../services/api', () => ({
  configAPI: {
    getByCategory: jest.fn(),
    bulk: jest.fn(),
    delete: jest.fn(),
    rename: jest.fn(),
  },
  csrAPI: {},
}));

let mockCanEdit = true;
jest.mock('../../auth/useGrants', () => ({
  __esModule: true,
  default: () => ({ canView: () => true, canEdit: () => mockCanEdit }),
}));

const { configAPI } = require('../../services/api');
const CSRProgrammesPage = require('./CSRProgrammesPage').default;

let rows;

beforeEach(() => {
  mockCanEdit = true;
  localStorage.clear();
  rows = [
    { id: 1, value: 'Career Guidance', comment: '' },
    { id: 2, value: 'Financial Literacy', comment: '' },
  ];
  configAPI.getByCategory.mockReset();
  configAPI.getByCategory.mockImplementation(() => Promise.resolve(rows.map((r) => ({ ...r }))));
  configAPI.bulk.mockReset();
  configAPI.bulk.mockImplementation(([item]) => {
    rows = [...rows, { id: 3, value: item.value, comment: '' }];
    return Promise.resolve({});
  });
  configAPI.delete.mockReset();
  configAPI.delete.mockImplementation((id) => {
    rows = rows.filter((r) => r.id !== id);
    return Promise.resolve();
  });
  configAPI.rename.mockReset();
  configAPI.rename.mockImplementation((category, oldValue, newValue) => {
    rows = rows.map((r) => (r.value === oldValue ? { ...r, value: newValue } : r));
    return Promise.resolve({ message: 'ok', cascade: {} });
  });
});

// Rows render in server order: Career Guidance, then Financial Literacy.
const ROW = { 'Career Guidance': 0, 'Financial Literacy': 1 };
const control = (label, name) => screen.getAllByLabelText(label)[ROW[name]];

test('lists the training_programme entries and filters them', async () => {
  render(<CSRProgrammesPage />);

  expect(screen.getByRole('heading', { name: 'Programmes & Workshops' })).toBeInTheDocument();
  expect(await screen.findByText('Career Guidance')).toBeInTheDocument();
  expect(screen.getByText('Financial Literacy')).toBeInTheDocument();
  expect(configAPI.getByCategory).toHaveBeenCalledWith('training_programme');
  expect(configAPI.getByCategory).not.toHaveBeenCalledWith('workshop_name');

  fireEvent.change(screen.getByLabelText('Filter Programmes & Workshops'), { target: { value: 'money' } });
  expect(screen.getByText('Nothing matches this filter.')).toBeInTheDocument();
  fireEvent.change(screen.getByLabelText('Filter Programmes & Workshops'), { target: { value: 'career' } });
  expect(screen.getByText('Career Guidance')).toBeInTheDocument();
  expect(screen.queryByText('Financial Literacy')).not.toBeInTheDocument();
});

test('a CSR editor adds an entry to training_programme', async () => {
  render(<CSRProgrammesPage />);
  await screen.findByText('Career Guidance');

  fireEvent.change(screen.getByPlaceholderText('Option name'), { target: { value: 'Goal Setting' } });
  fireEvent.click(screen.getByRole('button', { name: 'Add' }));

  await waitFor(() => expect(configAPI.bulk).toHaveBeenCalledWith([
    expect.objectContaining({ category: 'training_programme', value: 'Goal Setting' }),
  ]));
  expect(await screen.findByText('Goal Setting')).toBeInTheDocument();
});

test('a CSR editor renames an entry in place through the backend rename', async () => {
  render(<CSRProgrammesPage />);
  await screen.findByText('Career Guidance');

  fireEvent.click(control('Edit', 'Career Guidance'));
  fireEvent.change(screen.getByDisplayValue('Career Guidance'), { target: { value: 'Career Day' } });
  fireEvent.click(screen.getByLabelText('Save'));

  await waitFor(() => expect(configAPI.rename)
    .toHaveBeenCalledWith('training_programme', 'Career Guidance', 'Career Day'));
  expect(await screen.findByText('Career Day')).toBeInTheDocument();
  expect(screen.getByText(/Every CSR activity using it follows automatically/)).toBeInTheDocument();
  expect(configAPI.bulk).not.toHaveBeenCalled();
  expect(configAPI.delete).not.toHaveBeenCalled();
});

test('a refused rename says so and keeps the old name', async () => {
  configAPI.rename.mockRejectedValue(new Error('"Money Skills" already exists.'));
  render(<CSRProgrammesPage />);
  await screen.findByText('Career Guidance');

  fireEvent.click(control('Edit', 'Career Guidance'));
  fireEvent.change(screen.getByDisplayValue('Career Guidance'), { target: { value: 'Money Skills' } });
  fireEvent.click(screen.getByLabelText('Save'));

  expect(await screen.findByText('"Money Skills" already exists.')).toBeInTheDocument();
  expect(await screen.findByText('Career Guidance')).toBeInTheDocument();
});

test('a CSR editor removes an entry', async () => {
  render(<CSRProgrammesPage />);
  await screen.findByText('Financial Literacy');

  fireEvent.click(control('Delete', 'Financial Literacy'));

  await waitFor(() => expect(configAPI.delete).toHaveBeenCalledWith(2));
  await waitFor(() => expect(screen.queryByText('Financial Literacy')).not.toBeInTheDocument());
  expect(screen.getByText('Career Guidance')).toBeInTheDocument();
});

test('a read-only CSR user sees the list and no way to change it', async () => {
  mockCanEdit = false;
  render(<CSRProgrammesPage />);

  expect(await screen.findByText('Career Guidance')).toBeInTheDocument();
  expect(screen.queryByLabelText('Edit')).not.toBeInTheDocument();
  expect(screen.queryByLabelText('Delete')).not.toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Add' })).not.toBeInTheDocument();
  expect(screen.queryByPlaceholderText('Option name')).not.toBeInTheDocument();
});
