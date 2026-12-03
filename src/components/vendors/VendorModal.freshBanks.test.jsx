// A bank added in Admin by someone else while the Vendors page is open must be
// offered the next time the vendor form opens, without a reload (owner rule:
// show only data fetched for this view).

import React from 'react';
import { render, screen, act } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import '@testing-library/jest-dom';

import { configAPI } from '../../services/api';
import { refreshAllFromAPI, clearConfigCache } from '../../utils/adminStorage';
import VendorModal from './VendorModal';

jest.mock('../../services/api', () => ({
  configAPI: { getByCategory: jest.fn(), bulk: jest.fn(), delete: jest.fn() },
  vendorsAPI: { getPanCard: jest.fn() },
}));

jest.setTimeout(30000);

let config;

const VENDOR = {
  id: 7, vendorName: 'Alpha Sports', vendorNameId: null, vendorType: 'Printing', serviceTypes: ['Printing'],
  companyType: 'Private Limited', entityName: '', partnerCategory: '', gstNumber: '', panNumber: 'ABCDE1234F',
  gstVerified: false, panVerified: false, tdsType: 'None', contactPerson: 'Ravi', phone: '9876543210',
  email: '', address: '', contactPinCode: '', state: '', city: '', bankName: '', accountHolderName: '',
  accountNumber: '', accountType: '', ifscCode: '', bankPinCode: '', branchAddress: '', status: 'Verified',
  hasPanCard: false,
};

beforeEach(async () => {
  jest.clearAllMocks();
  localStorage.clear();
  clearConfigCache();
  config = {
    service_type: [{ id: 1, value: 'Printing' }],
    bank_name: [{ id: 31, value: 'First Bank' }],
    account_type: [{ id: 41, value: 'Savings' }],
  };
  configAPI.getByCategory.mockImplementation(async (category) => config[category] || []);
  await act(async () => { await refreshAllFromAPI(); });
});

async function bankOptions() {
  await userEvent.click(screen.getByPlaceholderText('Select bank'));
  const options = (await screen.findAllByRole('option')).map((o) => o.textContent);
  await userEvent.keyboard('{Escape}');
  return options;
}

test('a bank added in Admin while the page is open is offered when the form opens again', async () => {
  const props = { onClose: jest.fn(), onSave: jest.fn(), vendor: VENDOR, vendors: [VENDOR] };
  const { rerender } = render(<VendorModal open {...props} />);
  expect(await bankOptions()).toEqual(['First Bank']);

  rerender(<VendorModal open={false} {...props} />);
  config.bank_name = [...config.bank_name, { id: 32, value: 'Second Bank' }];
  rerender(<VendorModal open {...props} />);

  expect(await bankOptions()).toEqual(['First Bank', 'Second Bank']);
});

test('the bank list is read from the server each time the form opens, not while it is closed', async () => {
  const props = { onClose: jest.fn(), onSave: jest.fn(), vendor: VENDOR, vendors: [VENDOR] };
  const { rerender } = render(<VendorModal open={false} {...props} />);
  const bankCalls = () => configAPI.getByCategory.mock.calls.filter(([c]) => c === 'bank_name').length;
  const before = bankCalls();

  rerender(<VendorModal open {...props} />);
  await bankOptions();
  expect(bankCalls()).toBe(before + 1);
});
