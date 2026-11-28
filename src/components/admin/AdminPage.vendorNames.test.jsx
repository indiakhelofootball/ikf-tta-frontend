// A CSR partner is a vendor name whose service type is Partner (owner, 10 Oct
// 2026). The bulk save is get_or_create on (category, value), so editing a
// saved name through it skipped a service-type change and turned a rename into
// a second row. These tests pin the edit of a saved row onto an in-place update.
import React from 'react';
import { render, screen, waitFor, fireEvent, within } from '@testing-library/react';

jest.mock('react-router-dom', () => ({ __esModule: true, useNavigate: () => jest.fn() }), {
  virtual: true,
});

jest.mock('../../services/api', () => ({
  configAPI: {
    getByCategory: jest.fn(),
    bulk: jest.fn(),
    delete: jest.fn(),
    rename: jest.fn(),
    update: jest.fn(),
  },
}));

import { configAPI } from '../../services/api';
import AdminPage from './AdminPage';

let vendorNameRows;

beforeEach(() => {
  vendorNameRows = [{ id: 57, value: 'A1 Classes', comment: '' }];
  configAPI.getByCategory.mockImplementation((category) => {
    if (category === 'vendor_name') return Promise.resolve(vendorNameRows);
    if (category === 'service_type') {
      return Promise.resolve([{ id: 1, value: 'Partner' }, { id: 2, value: 'Printing' }]);
    }
    return Promise.resolve([]);
  });
  configAPI.bulk.mockResolvedValue(undefined);
  configAPI.delete.mockResolvedValue(undefined);
  configAPI.update.mockResolvedValue({});
  localStorage.clear();
  jest.spyOn(console, 'error').mockImplementation(() => {});
});

afterEach(() => {
  console.error.mockRestore();
});

const vendorPanel = () => screen.getByText('Vendor Names').closest('.MuiPaper-root');

async function renameA1() {
  render(<AdminPage />);
  await waitFor(() => expect(within(vendorPanel()).getByText('A1 Classes')).toBeInTheDocument());

  fireEvent.click(within(vendorPanel()).getByLabelText('Edit'));
  const input = within(vendorPanel()).getByDisplayValue('A1 Classes');
  fireEvent.change(input, { target: { value: 'A1 Classes Pvt Ltd' } });
  fireEvent.click(within(vendorPanel()).getByLabelText('Save'));
}

test('the panel tells admins a vendor becomes a CSR partner on the CSR Partners page', async () => {
  render(<AdminPage />);
  expect(within(vendorPanel()).getByText(/To use a vendor as a CSR partner, add it on the CSR Partners page/i))
    .toBeInTheDocument();
});

test('editing a saved vendor name updates that row in place, not through the bulk save', async () => {
  configAPI.update.mockImplementation(() => {
    vendorNameRows = [{ ...vendorNameRows[0], value: 'A1 Classes Pvt Ltd' }];
    return Promise.resolve({});
  });

  await renameA1();

  await waitFor(() => expect(configAPI.update).toHaveBeenCalledWith(57, {
    category: 'vendor_name', value: 'A1 Classes Pvt Ltd', isActive: true,
  }));
  expect(configAPI.bulk).not.toHaveBeenCalled();
  expect(configAPI.delete).not.toHaveBeenCalled();
  await waitFor(() => expect(within(vendorPanel()).getByText('A1 Classes Pvt Ltd')).toBeInTheDocument());
});

test('a refused update shows the server message and keeps the saved row', async () => {
  configAPI.update.mockRejectedValue(new Error('value: "A1 Classes Pvt Ltd" already exists in vendor_name.'));

  await renameA1();

  expect(await screen.findByText('value: "A1 Classes Pvt Ltd" already exists in vendor_name.')).toBeInTheDocument();
  expect(within(vendorPanel()).getByText('A1 Classes')).toBeInTheDocument();
  expect(configAPI.bulk).not.toHaveBeenCalled();
});

test('the filter box narrows the vendor names by name', async () => {
  vendorNameRows = [
    { id: 57, value: 'A1 Classes', comment: '' },
    { id: 58, value: 'Bright Lens', comment: '' },
  ];
  render(<AdminPage />);
  await waitFor(() => expect(within(vendorPanel()).getByText('Bright Lens')).toBeInTheDocument());
  const filter = within(vendorPanel()).getByLabelText('Filter vendor names');

  fireEvent.change(filter, { target: { value: 'bright' } });
  expect(within(vendorPanel()).getByText('Bright Lens')).toBeInTheDocument();
  expect(within(vendorPanel()).queryByText('A1 Classes')).not.toBeInTheDocument();

  fireEvent.change(filter, { target: { value: 'zzz' } });
  expect(within(vendorPanel()).getByText('Nothing matches this filter.')).toBeInTheDocument();
  expect(configAPI.bulk).not.toHaveBeenCalled();
  expect(configAPI.update).not.toHaveBeenCalled();
});
