// D-039 on the Vendors page: the server's refusal is shown in its own words,
// only SUPER_ADMIN and ADMIN get the Admin-name link picker, and Bulk Add
// picks names and service types from Admin instead of free typing.

import React from 'react';
import { render, screen, waitFor, within, act } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import '@testing-library/jest-dom';

import { vendorsAPI, configAPI } from '../../services/api';
import { refreshAllFromAPI, clearConfigCache } from '../../utils/adminStorage';
import VendorManagementPage from './VendorManagementPage';
import VendorBulkModal from './VendorBulkModal';

jest.mock('../../services/api', () => ({
  configAPI: { getByCategory: jest.fn(), bulk: jest.fn(), delete: jest.fn() },
  paymentRequestsAPI: { getAll: jest.fn() },
  tdsAPI: { getAll: jest.fn() },
  vendorsAPI: {
    getAll: jest.fn(), getSlim: jest.fn(), getPanCard: jest.fn(),
    update: jest.fn(), create: jest.fn(), delete: jest.fn(),
  },
}));

let mockGrants;
jest.mock('../../auth/useGrants', () => ({
  __esModule: true,
  default: () => mockGrants,
}));

jest.setTimeout(30000);

const CONFIG = {
  service_type: [{ id: 1, value: 'Printing' }, { id: 2, value: 'Coaching' }],
  vendor_name: [{ id: 11, value: 'Alpha Sports' }, { id: 12, value: 'Beta Prints' }],
};

const ALPHA = {
  id: 7, vendorName: 'Alpha Sports', vendorNameId: 11, vendorNameLinked: 'Alpha Sports',
  vendorType: 'Printing', serviceTypes: ['Printing'], companyType: 'Individual', entityName: '',
  partnerCategory: '', gstNumber: '', panNumber: 'ABCDE1234F', gstVerified: false, panVerified: false,
  tdsType: 'None', contactPerson: 'Ravi', phone: '9876543210', email: '', address: '',
  contactPinCode: '', state: '', city: '', bankName: '', accountHolderName: '', accountNumber: '',
  accountType: '', ifscCode: '', bankPinCode: '', branchAddress: '', status: 'Verified',
  hasPanCard: false, createdAt: '2026-10-01T00:00:00Z',
};

beforeEach(async () => {
  jest.clearAllMocks();
  localStorage.clear();
  clearConfigCache();
  mockGrants = { canEdit: () => true, canView: () => true, isAdminRole: false };
  configAPI.getByCategory.mockImplementation(async (category) => CONFIG[category] || []);
  await act(async () => { await refreshAllFromAPI(); });
  vendorsAPI.getSlim.mockResolvedValue({ vendors: [ALPHA], total: 1 });
});

async function openEdit() {
  render(<VendorManagementPage />);
  const title = await screen.findByText('Alpha Sports');
  await userEvent.click(within(title.closest('.MuiCard-root')).getByRole('button', { name: 'Edit' }));
  return screen.findByRole('dialog');
}

test('a PAN-duplicate refusal is shown exactly as the server words it', async () => {
  const err = new Error('panNumber: PAN ABCDE1234F already belongs to Beta Prints.');
  err.response = { status: 400, data: { panNumber: ['PAN ABCDE1234F already belongs to Beta Prints.'] } };
  vendorsAPI.update.mockRejectedValue(err);
  const dialog = await openEdit();
  await userEvent.click(within(dialog).getByRole('button', { name: 'Save' }));
  expect(await screen.findByText('PAN ABCDE1234F already belongs to Beta Prints.')).toBeInTheDocument();
});

test('staff without the SUPER_ADMIN or ADMIN role get no Admin-name link picker', async () => {
  const dialog = await openEdit();
  expect(within(dialog).queryByPlaceholderText('Pick the Admin vendor name for this record')).not.toBeInTheDocument();
});

test('SUPER_ADMIN or ADMIN get the Admin-name link picker', async () => {
  mockGrants = { ...mockGrants, isAdminRole: true };
  const dialog = await openEdit();
  expect(within(dialog).getByPlaceholderText('Pick the Admin vendor name for this record')).toHaveValue('Alpha Sports');
});

describe('Bulk Add', () => {
  test('offers only Admin names with no vendor record, needs a service type, and sends both links', async () => {
    vendorsAPI.create.mockResolvedValue({});
    render(<VendorBulkModal open onClose={() => {}} onBulkComplete={() => {}} vendors={[ALPHA]} />);
    const name = screen.getByPlaceholderText('Admin vendor name');
    await userEvent.click(name);
    const listbox = await screen.findByRole('listbox');
    expect(within(listbox).queryByText('Alpha Sports')).not.toBeInTheDocument();
    await userEvent.click(within(listbox).getByText('Beta Prints'));
    await userEvent.type(screen.getByPlaceholderText('Contact name'), 'Sita');
    await userEvent.type(screen.getByPlaceholderText('10-digit mobile'), '9123456780');
    await userEvent.type(screen.getByPlaceholderText('email@example.com'), 'sita@example.com');
    await userEvent.type(screen.getByPlaceholderText('AABCU9603R'), 'BCDEF2345G');
    await userEvent.click(screen.getByRole('button', { name: 'Add 1 Vendor' }));
    expect(await screen.findByText('Pick at least one')).toBeInTheDocument();
    expect(vendorsAPI.create).not.toHaveBeenCalled();

    await userEvent.click(screen.getByPlaceholderText('e.g. Printing'));
    await userEvent.click(await screen.findByRole('option', { name: 'Coaching' }));
    await userEvent.keyboard('{Escape}');
    await userEvent.click(screen.getByRole('button', { name: 'Add 1 Vendor' }));
    await waitFor(() => expect(vendorsAPI.create).toHaveBeenCalledTimes(1));
    const payload = vendorsAPI.create.mock.calls[0][0];
    expect(payload.vendorName).toBe('Beta Prints');
    expect(payload.vendorNameId).toBe(12);
    expect(payload.serviceTypes).toEqual(['Coaching']);
  });
});
