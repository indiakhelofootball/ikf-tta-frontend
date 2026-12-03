// A CSR catalog row is held by ForeignKey, so a rename has to happen IN PLACE.
// The ordinary save path does not rename: it adds the new name as a second row
// and leaves every holder pointing at the old one. These tests pin the funder
// list onto the backend rename endpoint, and pin D-044: the workshop and
// training programme lists are no longer kept in Admin (CSR > Programmes &
// Workshops keeps them).
import React from 'react';
import { render, screen, waitFor, fireEvent } from '@testing-library/react';

// react-router-dom v7 ships an "exports"-only entry that Jest's CRA resolver
// cannot follow; AdminPage only needs useNavigate.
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
}));

import { configAPI } from '../../services/api';
import AdminPage from './AdminPage';

// Only the funder list has a row, so the page holds exactly one editable item
// and the Edit control is unambiguous.
const seedCatalogs = () => {
  configAPI.getByCategory.mockImplementation((category) =>
    Promise.resolve(
      category === 'csr_funder'
        ? [{ id: 41, value: 'Acme', comment: '' }]
        : []
    )
  );
};

beforeEach(() => {
  seedCatalogs();
  configAPI.bulk.mockResolvedValue(undefined);
  configAPI.delete.mockResolvedValue(undefined);
  configAPI.rename.mockResolvedValue({ message: 'ok' });
  localStorage.clear();
  jest.spyOn(console, 'error').mockImplementation(() => {});
});

afterEach(() => {
  console.error.mockRestore();
});

async function openCsrSectionAndEditTheFunder(newName) {
  render(<AdminPage />);
  fireEvent.click(screen.getByText('CSR'));
  expect(await screen.findByText('Acme')).toBeInTheDocument();

  fireEvent.click(screen.getByLabelText('Edit'));
  const field = screen.getByDisplayValue('Acme');
  fireEvent.change(field, { target: { value: newName } });
  fireEvent.click(screen.getByLabelText('Save'));
}

test('Admin > CSR no longer keeps the workshop or training programme list', async () => {
  render(<AdminPage />);
  fireEvent.click(screen.getByText('CSR'));
  expect(await screen.findByText('Acme')).toBeInTheDocument();

  expect(screen.getByText('Funder Organisations')).toBeInTheDocument();
  expect(screen.queryByText('Workshop Names')).not.toBeInTheDocument();
  expect(screen.queryByText('Training Programmes')).not.toBeInTheDocument();
  expect(configAPI.getByCategory).not.toHaveBeenCalledWith('workshop_name');
  expect(configAPI.getByCategory).not.toHaveBeenCalledWith('training_programme');
});

test('renaming a funder goes through the backend rename, not delete-and-recreate', async () => {
  await openCsrSectionAndEditTheFunder('Acme Foundation');

  await waitFor(() =>
    expect(configAPI.rename).toHaveBeenCalledWith('csr_funder', 'Acme', 'Acme Foundation')
  );
  // The path that would fork the ForeignKey.
  expect(configAPI.delete).not.toHaveBeenCalled();
  expect(configAPI.bulk).not.toHaveBeenCalled();
});

test('a refused rename says so and leaves the old name on screen', async () => {
  configAPI.rename.mockRejectedValue(new Error('"Acme Foundation" already exists.'));

  await openCsrSectionAndEditTheFunder('Acme Foundation');

  expect(await screen.findByText('"Acme Foundation" already exists.')).toBeInTheDocument();
  expect(screen.getByText('Acme')).toBeInTheDocument();
});
