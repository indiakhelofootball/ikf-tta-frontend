// D-039 (30 Nov 2026): a vendor's name is picked from Admin > Vendor Names,
// its service types are a list of at least one, and picking a name that
// already has a vendor record opens that record with its own data.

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
  vendor_name: [{ id: 11, value: 'Alpha Sports' }, { id: 12, value: 'Beta Prints' }, { id: 13, value: 'Gamma Grounds' }],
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

beforeEach(async () => {
  jest.clearAllMocks();
  localStorage.clear();
  clearConfigCache();
  configAPI.getByCategory.mockImplementation(async (category) => CONFIG[category] || []);
  await act(async () => { await refreshAllFromAPI(); });
});

const nameInput = () => screen.getByPlaceholderText('Type to search Admin vendor names...');

async function pickFilter(currentLabel, option) {
  await userEvent.click(screen.getByText(currentLabel));
  await userEvent.click(await screen.findByRole('option', { name: option }));
}

async function fillNewVendorBasics() {
  await userEvent.type(screen.getByPlaceholderText('AABCU9603R'), 'BCDEF2345G');
  await userEvent.type(screen.getByPlaceholderText('Enter contact person name'), 'Sita');
  await userEvent.type(screen.getByPlaceholderText('Enter phone number'), '9123456780');
  const file = new File(['pan'], 'pan.png', { type: 'image/png' });
  await userEvent.upload(document.querySelector('input[type="file"]'), file);
  await screen.findByAltText('PAN');
}

describe('Add Vendor: name comes from the Admin list only', () => {
  test('a name not in Admin > Vendor Names cannot be typed in; the form says where to add it', async () => {
    render(<VendorModal open onClose={jest.fn()} onSave={jest.fn()} vendors={[ALPHA]} />);
    await userEvent.type(nameInput(), 'Zeta Unknown');
    expect(await screen.findByText('This name is not in Admin > Vendor Names. Ask an admin to add it there first.')).toBeInTheDocument();
    await userEvent.keyboard('{Enter}');
    expect(screen.getByRole('button', { name: 'Save' })).toBeDisabled();
  });

  test('a new vendor from an Admin name sends that name and its vendorNameId', async () => {
    const onSave = jest.fn();
    render(<VendorModal open onClose={jest.fn()} onSave={onSave} vendors={[ALPHA]} />);
    await userEvent.type(nameInput(), 'Beta');
    await userEvent.click(await screen.findByText('New vendor (from admin list)'));
    await userEvent.click(screen.getByPlaceholderText('Select one or more service types...'));
    await userEvent.click(await screen.findByRole('option', { name: 'Printing' }));
    await userEvent.keyboard('{Escape}');
    await fillNewVendorBasics();
    await userEvent.click(screen.getByRole('button', { name: 'Save' }));
    await waitFor(() => expect(onSave).toHaveBeenCalledTimes(1));
    const [payload, id] = onSave.mock.calls[0];
    expect(id).toBeUndefined();
    expect(payload.vendorName).toBe('Beta Prints');
    expect(payload.vendorNameId).toBe(12);
    expect(payload.serviceTypes).toEqual(['Printing']);
  });

  test('saving with no service type is refused with a clear message', async () => {
    const onSave = jest.fn();
    render(<VendorModal open onClose={jest.fn()} onSave={onSave} vendors={[]} />);
    await userEvent.type(nameInput(), 'Gamma');
    await userEvent.click(await screen.findByText('New vendor (from admin list)'));
    await fillNewVendorBasics();
    await userEvent.click(screen.getByRole('button', { name: 'Save' }));
    expect(await screen.findByText('Pick at least one service type for this vendor')).toBeInTheDocument();
    expect(onSave).not.toHaveBeenCalled();
  });
});

describe('Add Vendor: a name that already has a vendor record', () => {
  test('is offered as the existing vendor even when the search filters hide it (defect 2)', async () => {
    render(<VendorModal open onClose={jest.fn()} onSave={jest.fn()} vendors={[ALPHA]} />);
    await pickFilter('All service types', 'Ground Staff');
    await userEvent.type(nameInput(), 'Alpha');
    const listbox = await screen.findByRole('listbox');
    expect(within(listbox).getByText('Alpha Sports')).toBeInTheDocument();
    expect(within(listbox).getByText('Printing, Coaching · Private Limited')).toBeInTheDocument();
    expect(within(listbox).queryByText('New vendor (from admin list)')).not.toBeInTheDocument();
  });

  test('opens with its own entity type and registered name, never the top filters (defect 3)', async () => {
    const onSave = jest.fn();
    render(<VendorModal open onClose={jest.fn()} onSave={onSave} vendors={[ALPHA]} />);
    await pickFilter('All entity types', 'Proprietorship');
    await userEvent.type(nameInput(), 'Alpha');
    await userEvent.click(within(await screen.findByRole('listbox')).getByText('Alpha Sports'));
    expect(screen.getByDisplayValue('Alpha Sports Private Limited')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Save' }));
    await waitFor(() => expect(onSave).toHaveBeenCalledTimes(1));
    const [payload, id] = onSave.mock.calls[0];
    expect(id).toBe(7);
    expect(payload.companyType).toBe('Private Limited');
    expect(payload.entityName).toBe('Alpha Sports Private Limited');
    expect(payload).not.toHaveProperty('serviceTypes');
    expect(payload).not.toHaveProperty('vendorNameId');
  });
});

describe('Edit Vendor', () => {
  test('shows its entity type and registered name; an unchanged save leaves service types and the name link out', async () => {
    const onSave = jest.fn();
    render(<VendorModal open onClose={jest.fn()} onSave={onSave} vendor={ALPHA} vendors={[ALPHA]} />);
    expect(screen.getByText('Private Limited')).toBeInTheDocument();
    expect(screen.getByDisplayValue('Alpha Sports Private Limited')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Save' }));
    await waitFor(() => expect(onSave).toHaveBeenCalledTimes(1));
    const [payload] = onSave.mock.calls[0];
    expect(payload).not.toHaveProperty('serviceTypes');
    expect(payload).not.toHaveProperty('vendorNameId');
    expect(payload.companyType).toBe('Private Limited');
  });

  test('a changed service-type list is sent', async () => {
    const onSave = jest.fn();
    render(<VendorModal open onClose={jest.fn()} onSave={onSave} vendor={ALPHA} vendors={[ALPHA]} />);
    const field = screen.getByText('Coaching').closest('.MuiAutocomplete-root');
    await userEvent.click(within(field).getByRole('combobox'));
    await userEvent.click(await screen.findByRole('option', { name: 'Ground Staff' }));
    await userEvent.keyboard('{Escape}');
    await userEvent.click(screen.getByRole('button', { name: 'Save' }));
    await waitFor(() => expect(onSave).toHaveBeenCalledTimes(1));
    expect(onSave.mock.calls[0][0].serviceTypes).toEqual(['Printing', 'Coaching', 'Ground Staff']);
  });

  test('staff who are not SUPER_ADMIN or ADMIN see the linked name but cannot change it', () => {
    render(<VendorModal open onClose={jest.fn()} onSave={jest.fn()} vendor={ALPHA} vendors={[ALPHA]} />);
    expect(screen.queryByPlaceholderText('Pick the Admin vendor name for this record')).not.toBeInTheDocument();
    expect(screen.getAllByText('Alpha Sports').length).toBeGreaterThan(0);
  });

  test('an admin can relink the record to another Admin name, and only then is vendorNameId sent', async () => {
    const onSave = jest.fn();
    render(<VendorModal open onClose={jest.fn()} onSave={onSave} vendor={ALPHA} vendors={[ALPHA]} canChangeNameLink />);
    const picker = screen.getByPlaceholderText('Pick the Admin vendor name for this record');
    expect(picker).toHaveValue('Alpha Sports');
    await userEvent.clear(picker);
    await userEvent.type(picker, 'Gamma');
    await userEvent.click(await screen.findByRole('option', { name: 'Gamma Grounds' }));
    await userEvent.click(screen.getByRole('button', { name: 'Save' }));
    await waitFor(() => expect(onSave).toHaveBeenCalledTimes(1));
    const [payload] = onSave.mock.calls[0];
    expect(payload.vendorNameId).toBe(13);
    expect(payload.vendorName).toBe('Gamma Grounds');
  });
});
