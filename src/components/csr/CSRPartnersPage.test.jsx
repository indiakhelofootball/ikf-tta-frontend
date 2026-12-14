import React from 'react';
import { render, screen, fireEvent } from '@testing-library/react';
import '@testing-library/jest-dom';
import CSRPartnersPage from './CSRPartnersPage';

const mockNavigate = jest.fn();
jest.mock('react-router-dom', () => ({ __esModule: true, useNavigate: () => mockNavigate }), {
  virtual: true,
});

jest.mock('../../services/api', () => ({
  csrAPI: { partnerRecords: { getAll: jest.fn() } },
}));

let mockCanEdit = true;
jest.mock('../../auth/useGrants', () => ({
  __esModule: true,
  default: () => ({ canView: () => true, canEdit: () => mockCanEdit }),
}));

const { csrAPI } = require('../../services/api');

const PARTNER = {
  id: 5, vendorNameId: 31, name: 'A1 Classes', serviceType: 'Coaching',
  partnerCategoryId: 7, partnerCategoryName: 'Life Skills',
  isActive: true, activityCount: 3, contactCount: 1,
};

beforeEach(() => {
  mockNavigate.mockClear();
  mockCanEdit = true;
  csrAPI.partnerRecords.getAll.mockResolvedValue({ results: [
    PARTNER,
    { ...PARTNER, id: 6, name: 'Kick Academy', isActive: false, activityCount: 0, contactCount: 0 },
  ] });
});

test('lists each partner with its type, counts and state', async () => {
  render(<CSRPartnersPage />);
  expect(await screen.findByText('A1 Classes')).toBeInTheDocument();
  expect(screen.getByText('Kick Academy')).toBeInTheDocument();
  expect(screen.getAllByText('Coaching')).toHaveLength(2);
  expect(screen.getByText('3 activities')).toBeInTheDocument();
  expect(screen.getByText('1 contact')).toBeInTheDocument();
  expect(screen.getByText('Active')).toBeInTheDocument();
  expect(screen.getByText('Inactive')).toBeInTheDocument();
});

test('a row opens the partner page', async () => {
  render(<CSRPartnersPage />);
  fireEvent.click(await screen.findByRole('button', { name: 'Open A1 Classes' }));
  expect(mockNavigate).toHaveBeenCalledWith('/csr/partners/5');
});

test('Add partner shows with CSR edit and is hidden without it', async () => {
  const { unmount } = render(<CSRPartnersPage />);
  await screen.findByText('A1 Classes');
  expect(screen.getByRole('button', { name: /add partner/i })).toBeInTheDocument();
  unmount();

  mockCanEdit = false;
  render(<CSRPartnersPage />);
  await screen.findByText('A1 Classes');
  expect(screen.queryByRole('button', { name: /add partner/i })).toBeNull();
});

// D-041: a partner's type is its TTA vendor's service types (serviceType),
// never the old CSR Partner Types it was once given.
test('a partner\'s type is its vendor\'s service types, and search finds it by any', async () => {
  csrAPI.partnerRecords.getAll.mockResolvedValue({ results: [
    {
      ...PARTNER,
      serviceType: 'Coach, Ground',
      partnerCategoryIds: [7, 8],
      partnerCategoryNames: ['Life Skills', 'Education'],
    },
    { ...PARTNER, id: 6, name: 'Kick Academy', serviceType: 'Transport' },
  ] });
  render(<CSRPartnersPage />);
  expect(await screen.findByText('Coach, Ground')).toBeInTheDocument();
  expect(screen.queryByText(/Life Skills|Education/)).toBeNull();
  fireEvent.change(screen.getByLabelText('Search partners'), { target: { value: 'ground' } });
  expect(screen.getByText('A1 Classes')).toBeInTheDocument();
  expect(screen.queryByText('Kick Academy')).toBeNull();
  fireEvent.change(screen.getByLabelText('Search partners'), { target: { value: 'life' } });
  expect(screen.queryByText('A1 Classes')).toBeNull();
});

test('a partner whose vendor is not linked in TTA says so as its type', async () => {
  csrAPI.partnerRecords.getAll.mockResolvedValue({ results: [
    { ...PARTNER, serviceType: '', partnerCategoryNames: ['Life Skills'] },
  ] });
  render(<CSRPartnersPage />);
  expect(await screen.findByText('Not set up in TTA')).toBeInTheDocument();
  expect(screen.queryByText('Life Skills')).toBeNull();
  expect(screen.getByText('Partner type')).toBeInTheDocument();
});

test('a partner whose linked vendor has no service type says that, not that it is missing from TTA', async () => {
  csrAPI.partnerRecords.getAll.mockResolvedValue({ results: [
    { ...PARTNER, serviceType: '', vendorRecord: { id: 9, name: 'A1 Classes', serviceTypes: [] } },
  ] });
  render(<CSRPartnersPage />);
  expect(await screen.findByText('No service type in TTA')).toBeInTheDocument();
  expect(screen.queryByText('Not set up in TTA')).toBeNull();
});

test('search narrows the list', async () => {
  render(<CSRPartnersPage />);
  await screen.findByText('A1 Classes');
  fireEvent.change(screen.getByLabelText('Search partners'), { target: { value: 'kick' } });
  expect(screen.queryByText('A1 Classes')).toBeNull();
  expect(screen.getByText('Kick Academy')).toBeInTheDocument();
});

test('an empty list says how to add a partner', async () => {
  csrAPI.partnerRecords.getAll.mockResolvedValue([]);
  render(<CSRPartnersPage />);
  expect(await screen.findByText(
    'No partners yet. Add a vendor from the TTA vendor list as a CSR partner.',
  )).toBeInTheDocument();
});
