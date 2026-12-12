// D-044 (owner, 3 Dec 2026): contacts are kept on CSR > Contacts, not in
// Admin. CSR staff who can edit grants add and edit people; read-only staff
// see the list; only admins delete.
import React from 'react';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import '@testing-library/jest-dom';
import CSRContactsPage from './CSRContactsPage';

jest.mock('../../services/api', () => ({
  csrAPI: {
    people: {
      getAll: jest.fn(),
      create: jest.fn(),
      update: jest.fn(),
      delete: jest.fn(),
    },
  },
}));

let mockCanEdit = true;
let mockIsAdmin = false;
jest.mock('../../auth/useGrants', () => ({
  __esModule: true,
  default: () => ({ canView: () => true, canEdit: () => mockCanEdit, isAdminRole: mockIsAdmin }),
}));

const { csrAPI } = require('../../services/api');

const ASHA = {
  id: 5, name: 'Asha Rao', designation: 'CSR Head', email: 'asha@acme.org', phone: '900', isActive: true,
};
const VIKRAM = {
  id: 6, name: 'Vikram Singh', designation: 'IKF Coach', email: '', phone: '911', isActive: false,
};

beforeEach(() => {
  mockCanEdit = true;
  mockIsAdmin = false;
  csrAPI.people.getAll.mockReset().mockResolvedValue({ results: [VIKRAM, ASHA] });
  csrAPI.people.create.mockReset().mockResolvedValue({ id: 7 });
  csrAPI.people.update.mockReset().mockResolvedValue({});
  csrAPI.people.delete.mockReset().mockResolvedValue(null);
});

const typeInto = (label, value) => fireEvent.change(screen.getByLabelText(label), { target: { value } });

test('lists every person from the CSR people API, by name, with details and state', async () => {
  render(<CSRContactsPage />);
  expect(await screen.findByText('Asha Rao')).toBeInTheDocument();
  expect(screen.getByRole('heading', { name: 'Contacts' })).toBeInTheDocument();
  expect(screen.getByText('CSR Head')).toBeInTheDocument();
  expect(screen.getByText('asha@acme.org')).toBeInTheDocument();
  expect(screen.getByText('900')).toBeInTheDocument();
  expect(screen.getByText('Active')).toBeInTheDocument();
  expect(screen.getByText('Inactive')).toBeInTheDocument();
  expect(screen.getByText('Showing 2 of 2 people')).toBeInTheDocument();
  const names = screen.getAllByText(/^(Asha Rao|Vikram Singh)$/).map((n) => n.textContent);
  expect(names).toEqual(['Asha Rao', 'Vikram Singh']);
  expect(csrAPI.people.getAll).toHaveBeenCalledWith({ limit: 1000, page: 1 });
});

test('search narrows the list by name, designation, email or phone', async () => {
  render(<CSRContactsPage />);
  await screen.findByText('Asha Rao');
  const search = screen.getByLabelText('Search contacts');

  fireEvent.change(search, { target: { value: 'ikf coach' } });
  expect(screen.queryByText('Asha Rao')).not.toBeInTheDocument();
  expect(screen.getByText('Vikram Singh')).toBeInTheDocument();

  fireEvent.change(search, { target: { value: 'ACME.org' } });
  expect(screen.getByText('Asha Rao')).toBeInTheDocument();
  expect(screen.queryByText('Vikram Singh')).not.toBeInTheDocument();

  fireEvent.change(search, { target: { value: '911' } });
  expect(screen.getByText('Vikram Singh')).toBeInTheDocument();
  expect(screen.queryByText('Asha Rao')).not.toBeInTheDocument();

  fireEvent.change(search, { target: { value: 'nobody' } });
  expect(screen.getByText('No people match. Clear the search.')).toBeInTheDocument();
});

test('a CSR editor adds a person, trimmed, and the list is read again', async () => {
  render(<CSRContactsPage />);
  await screen.findByText('Asha Rao');
  fireEvent.click(screen.getByRole('button', { name: 'Add person' }));

  const submit = screen.getByRole('button', { name: 'Add person' });
  expect(submit).toBeDisabled();
  typeInto('Name *', '  Meera Nair ');
  typeInto('Designation', 'Head of CSR');
  typeInto('Email', 'meera@example.org');
  typeInto('Phone', '98900');
  fireEvent.click(submit);

  await waitFor(() => expect(csrAPI.people.create).toHaveBeenCalledWith({
    name: 'Meera Nair', designation: 'Head of CSR', email: 'meera@example.org', phone: '98900',
  }));
  await waitFor(() => expect(csrAPI.people.getAll).toHaveBeenCalledTimes(2));
  expect(screen.queryByLabelText('Name *')).not.toBeInTheDocument();
});

test('an email already on the list is refused before saving', async () => {
  render(<CSRContactsPage />);
  await screen.findByText('Asha Rao');
  fireEvent.click(screen.getByRole('button', { name: 'Add person' }));
  typeInto('Name *', 'A. Rao');
  typeInto('Email', 'ASHA@acme.org');
  fireEvent.click(screen.getByRole('button', { name: 'Add person' }));

  expect(await screen.findByRole('alert')).toHaveTextContent('already on the list');
  expect(csrAPI.people.create).not.toHaveBeenCalled();
});

test('the server reason for a refused save is shown and the form stays open', async () => {
  csrAPI.people.create.mockRejectedValue({
    response: { data: { email: ['A person with this email is already on the list.'] } },
  });
  render(<CSRContactsPage />);
  await screen.findByText('Asha Rao');
  fireEvent.click(screen.getByRole('button', { name: 'Add person' }));
  typeInto('Name *', 'New Person');
  fireEvent.click(screen.getByRole('button', { name: 'Add person' }));

  expect(await screen.findByRole('alert')).toHaveTextContent('A person with this email is already on the list.');
  expect(screen.getByLabelText('Name *')).toHaveValue('New Person');
});

test('a CSR editor edits a person by id, every field and the active state', async () => {
  render(<CSRContactsPage />);
  await screen.findByText('Asha Rao');
  fireEvent.click(screen.getByRole('button', { name: 'Edit Asha Rao' }));

  expect(screen.getByLabelText('Name *')).toHaveValue('Asha Rao');
  typeInto('Phone', '98200 11223');
  fireEvent.click(screen.getByLabelText('Active (offered on grants)'));
  fireEvent.click(screen.getByRole('button', { name: 'Save' }));

  await waitFor(() => expect(csrAPI.people.update).toHaveBeenCalledWith(5, {
    name: 'Asha Rao', designation: 'CSR Head', email: 'asha@acme.org', phone: '98200 11223', isActive: false,
  }));
  expect(csrAPI.people.create).not.toHaveBeenCalled();
});

test('a read-only CSR user sees the list without add, edit or delete', async () => {
  mockCanEdit = false;
  render(<CSRContactsPage />);
  expect(await screen.findByText('Asha Rao')).toBeInTheDocument();
  expect(screen.getByText('Vikram Singh')).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Add person' })).not.toBeInTheDocument();
  expect(screen.queryByRole('button', { name: /^Edit / })).not.toBeInTheDocument();
  expect(screen.queryByRole('button', { name: /^Delete / })).not.toBeInTheDocument();
});

test('a CSR editor who is not an admin gets no Delete', async () => {
  render(<CSRContactsPage />);
  await screen.findByText('Asha Rao');
  expect(screen.getByRole('button', { name: 'Edit Asha Rao' })).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Delete Asha Rao' })).not.toBeInTheDocument();
});

test('an admin without the csr edit grant can still add, edit and delete', async () => {
  mockCanEdit = false;
  mockIsAdmin = true;
  csrAPI.people.delete.mockRejectedValue({
    response: { data: { detail: "Asha Rao is a contact on 2 grants, so they can't be deleted." } },
  });
  render(<CSRContactsPage />);
  await screen.findByText('Asha Rao');
  expect(screen.getByRole('button', { name: 'Add person' })).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Edit Asha Rao' })).toBeInTheDocument();

  fireEvent.click(screen.getByRole('button', { name: 'Delete Asha Rao' }));
  fireEvent.click(await screen.findByRole('button', { name: 'Delete' }));

  await waitFor(() => expect(csrAPI.people.delete).toHaveBeenCalledWith(5));
  expect(await screen.findByText(/a contact on 2 grants, so they can't be deleted/)).toBeInTheDocument();
  expect(screen.getByText('Asha Rao')).toBeInTheDocument();
});
