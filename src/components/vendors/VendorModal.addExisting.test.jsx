// One PAN is one vendor. A vendor stored under a name other than its Admin
// name is found by its PAN while adding, and opened instead of retyped; a
// service type picked in Find Vendor is added to an existing vendor opened.

import React from 'react';
import { render, screen, waitFor, within, act } from '@testing-library/react';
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

const CONFIG = {
  service_type: [{ id: 1, value: 'Printing' }, { id: 2, value: 'Ground Staff' }, { id: 3, value: 'Coaching' }],
  entity_type: [{ id: 21, value: 'Proprietorship' }, { id: 22, value: 'Private Limited' }],
  vendor_name: [{ id: 11, value: 'Alpha Sports' }, { id: 12, value: 'Beta Prints' }, { id: 14, value: 'Delta Kits' }],
  bank_name: [{ id: 31, value: 'HDFC Bank' }],
  account_type: [{ id: 41, value: 'Current' }],
};

const ALPHA = {
  id: 7, vendorName: 'Alpha Sports', vendorNameId: 11, vendorNameLinked: 'Alpha Sports',
  vendorType: 'Printing', serviceTypes: ['Printing', 'Coaching'],
  companyType: 'Private Limited', entityName: 'Alpha Sports Private Limited',
  partnerCategory: '', gstNumber: '', panNumber: 'ABCDE1234F', gstVerified: false, panVerified: false,
  tdsType: 'None', contactPerson: 'Ravi', phone: '9876543210', email: '', address: '',
  contactPinCode: '', state: '', city: '', bankName: '', accountHolderName: '', accountNumber: '',
  accountType: '', ifscCode: '', bankPinCode: '', branchAddress: '', status: 'Verified', hasPanCard: false,
};

// Stored under a name that is not its Admin name and not linked to one.
const DELTA = {
  id: 9, vendorName: 'Delta Kits Pvt', vendorNameId: null, vendorNameLinked: '',
  vendorType: 'Printing', serviceTypes: ['Printing'],
  companyType: 'Proprietorship', entityName: 'Delta Kits Pvt',
  partnerCategory: '', gstNumber: '', panNumber: 'DELTA1234K', gstVerified: false, panVerified: false,
  tdsType: 'None', contactPerson: 'Meena', phone: '9988776655', email: 'meena@deltakits.in', address: '',
  contactPinCode: '', state: '', city: '', bankName: 'HDFC Bank', accountHolderName: 'Delta Kits',
  accountNumber: '50100123456789', accountType: 'Current', ifscCode: 'HDFC0001234',
  bankPinCode: '', branchAddress: '', status: 'Verified', hasPanCard: false,
};

beforeEach(async () => {
  jest.clearAllMocks();
  localStorage.clear();
  clearConfigCache();
  configAPI.getByCategory.mockImplementation(async (category) => CONFIG[category] || []);
  await act(async () => { await refreshAllFromAPI(); });
});

const nameInput = () => screen.getByPlaceholderText('Type to search Admin vendor names...');
const panInput = () => screen.getByPlaceholderText('AABCU9603R');
const saveButton = () => screen.getByRole('button', { name: 'Save' });
const panNotice = () => screen.queryByText(/^This PAN belongs to/);

async function pickFilter(currentLabel, option) {
  await userEvent.click(screen.getByText(currentLabel));
  await userEvent.click(await screen.findByRole('option', { name: option }));
}

async function startNewVendor(query) {
  await userEvent.type(nameInput(), query);
  await userEvent.click(await screen.findByText('New vendor (from admin list)'));
}

async function chooseServiceType(name) {
  await userEvent.click(screen.getByPlaceholderText('Select one or more service types...'));
  await userEvent.click(await screen.findByRole('option', { name }));
  await userEvent.keyboard('{Escape}');
}

async function fillContactAndPanCard() {
  await userEvent.type(screen.getByPlaceholderText('Enter contact person name'), 'Sita');
  await userEvent.type(screen.getByPlaceholderText('Enter phone number'), '9123456780');
  const file = new File(['pan'], 'pan.png', { type: 'image/png' });
  await userEvent.upload(document.querySelector('input[type="file"]'), file);
  await screen.findByAltText('PAN');
}

async function pickExistingVendor(query, name) {
  await userEvent.type(nameInput(), query);
  await userEvent.click(within(await screen.findByRole('listbox')).getByText(name));
}

const serviceTypeField = (chipLabel) => screen.getByText(chipLabel).closest('.MuiAutocomplete-root');

describe('Add Vendor: a PAN already on file', () => {
  test('a new vendor typed with an existing PAN is told whose it is, and Save stays blocked', async () => {
    const onSave = jest.fn();
    render(<VendorModal open onClose={jest.fn()} onSave={onSave} vendors={[ALPHA, DELTA]} />);
    await startNewVendor('Delta');
    await chooseServiceType('Ground Staff');
    await fillContactAndPanCard();

    await userEvent.type(panInput(), ' delta1234');
    expect(panNotice()).not.toBeInTheDocument();
    expect(saveButton()).toBeEnabled();

    await userEvent.type(panInput(), 'k ');
    expect(await screen.findByText('This PAN belongs to Delta Kits Pvt.')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Open Delta Kits Pvt' })).toBeInTheDocument();
    expect(saveButton()).toBeDisabled();
    expect(onSave).not.toHaveBeenCalled();
  });

  test('Open <name> loads that vendor, keeps the service types chosen, and Save updates that vendor', async () => {
    const onSave = jest.fn();
    render(<VendorModal open onClose={jest.fn()} onSave={onSave} vendors={[ALPHA, DELTA]} />);
    await startNewVendor('Delta');
    await chooseServiceType('Ground Staff');
    await userEvent.type(panInput(), 'DELTA1234K');
    await userEvent.click(await screen.findByRole('button', { name: 'Open Delta Kits Pvt' }));

    expect(panNotice()).not.toBeInTheDocument();
    expect(nameInput()).toHaveValue('Delta Kits Pvt');
    expect(panInput()).toHaveValue('DELTA1234K');
    expect(screen.getByDisplayValue('Meena')).toBeInTheDocument();
    expect(screen.getByDisplayValue('9988776655')).toBeInTheDocument();
    expect(screen.getByDisplayValue('meena@deltakits.in')).toBeInTheDocument();
    expect(screen.getByDisplayValue('HDFC Bank')).toBeInTheDocument();
    expect(screen.getByDisplayValue('50100123456789')).toBeInTheDocument();
    expect(screen.getByDisplayValue('HDFC0001234')).toBeInTheDocument();
    const field = serviceTypeField('Ground Staff');
    expect(within(field).getByText('Printing')).toBeInTheDocument();
    expect(field.querySelectorAll('.MuiChip-root')).toHaveLength(2);

    expect(saveButton()).toBeEnabled();
    await userEvent.click(saveButton());
    await waitFor(() => expect(onSave).toHaveBeenCalledTimes(1));
    const [payload, id] = onSave.mock.calls[0];
    expect(id).toBe(9);
    expect(payload.serviceTypes).toEqual(['Printing', 'Ground Staff']);
    expect(payload.vendorName).toBe('Delta Kits Pvt');
    expect(payload.panNumber).toBe('DELTA1234K');
    expect(payload.accountNumber).toBe('50100123456789');
    expect(payload).not.toHaveProperty('vendorNameId');
  });

  test('a PAN not on file shows no notice and the new vendor saves', async () => {
    const onSave = jest.fn();
    render(<VendorModal open onClose={jest.fn()} onSave={onSave} vendors={[ALPHA, DELTA]} />);
    await startNewVendor('Beta');
    await chooseServiceType('Printing');
    await fillContactAndPanCard();

    await userEvent.type(panInput(), 'DELTA1234K');
    expect(await screen.findByText('This PAN belongs to Delta Kits Pvt.')).toBeInTheDocument();
    await userEvent.clear(panInput());
    await userEvent.type(panInput(), 'BCDEF2345G');
    expect(panNotice()).not.toBeInTheDocument();
    expect(saveButton()).toBeEnabled();

    await userEvent.click(saveButton());
    await waitFor(() => expect(onSave).toHaveBeenCalledTimes(1));
    const [payload, id] = onSave.mock.calls[0];
    expect(id).toBeUndefined();
    expect(payload.vendorName).toBe('Beta Prints');
    expect(payload.vendorNameId).toBe(12);
    expect(payload.panNumber).toBe('BCDEF2345G');
  });
});

describe('Add Vendor: the Find Vendor service type on an existing vendor', () => {
  test('a type the vendor lacks is added to its list and sent on Save', async () => {
    const onSave = jest.fn();
    render(<VendorModal open onClose={jest.fn()} onSave={onSave} vendors={[ALPHA]} />);
    await pickFilter('All service types', 'Ground Staff');
    await pickExistingVendor('Alpha', 'Alpha Sports');

    const field = serviceTypeField('Coaching');
    expect(within(field).getByText('Printing')).toBeInTheDocument();
    expect(within(field).getByText('Ground Staff')).toBeInTheDocument();

    await userEvent.click(saveButton());
    await waitFor(() => expect(onSave).toHaveBeenCalledTimes(1));
    const [payload, id] = onSave.mock.calls[0];
    expect(id).toBe(7);
    expect(payload.serviceTypes).toEqual(['Printing', 'Coaching', 'Ground Staff']);
  });

  test('a type the vendor already has leaves its list unchanged', async () => {
    const onSave = jest.fn();
    render(<VendorModal open onClose={jest.fn()} onSave={onSave} vendors={[ALPHA]} />);
    await pickFilter('All service types', 'Coaching');
    await pickExistingVendor('Alpha', 'Alpha Sports');

    const field = serviceTypeField('Printing');
    expect(field.querySelectorAll('.MuiChip-root')).toHaveLength(2);

    await userEvent.click(saveButton());
    await waitFor(() => expect(onSave).toHaveBeenCalledTimes(1));
    const [payload, id] = onSave.mock.calls[0];
    expect(id).toBe(7);
    expect(payload).not.toHaveProperty('serviceTypes');
  });
});

describe('Edit Vendor', () => {
  test('never shows the PAN notice, for its own PAN or another vendor\'s', async () => {
    render(<VendorModal open onClose={jest.fn()} onSave={jest.fn()} vendor={ALPHA} vendors={[ALPHA, DELTA]} />);
    expect(panInput()).toHaveValue('ABCDE1234F');
    expect(panNotice()).not.toBeInTheDocument();

    await userEvent.clear(panInput());
    await userEvent.type(panInput(), 'DELTA1234K');
    expect(panNotice()).not.toBeInTheDocument();
    expect(saveButton()).toBeEnabled();
  });
});
