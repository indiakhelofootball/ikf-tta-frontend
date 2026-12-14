import React from 'react';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import '@testing-library/jest-dom';
import CSRPartnerFormPage from './CSRPartnerFormPage';

const mockNavigate = jest.fn();
let mockParams = {};
jest.mock('react-router-dom', () => ({
  __esModule: true,
  useNavigate: () => mockNavigate,
  useParams: () => mockParams,
}), { virtual: true });

jest.mock('../../services/api', () => ({
  csrAPI: {
    partnerRecords: {
      getById: jest.fn(), vendorOptions: jest.fn(), vendorRecords: jest.fn(),
      create: jest.fn(), update: jest.fn(),
    },
  },
  configAPI: { getByCategory: jest.fn() },
}));

jest.mock('../../utils/adminStorage', () => ({
  addConfigOption: jest.fn(),
}));

let mockCfgVersion = 0;
jest.mock('../../hooks/useConfigVersion', () => ({ __esModule: true, default: () => mockCfgVersion }));

let mockCanEditConfig = false;
jest.mock('../../auth/useGrants', () => ({
  __esModule: true,
  default: () => ({ canView: () => true, canEdit: (mod) => mod === 'config' && mockCanEditConfig }),
}));

const { csrAPI, configAPI } = require('../../services/api');
const { addConfigOption } = require('../../utils/adminStorage');

const pick = async (label, name) => {
  const input = screen.getByRole('combobox', { name: label });
  await userEvent.clear(input);
  await userEvent.type(input, name);
  await userEvent.click(await screen.findByRole('option', { name }));
};

const NAME = /^partner name/i;
const TYPES = /partner type/i;
const RECORD = /tta vendor record/i;
const NOT_SET_UP = 'Not set up in TTA yet. An admin links it in TTA Vendors.';

const VENDORS = [
  { id: 31, name: 'A1 Classes', serviceType: 'Coaching' },
  { id: 32, name: 'Kick Academy', serviceType: 'Partner' },
];

const fieldErr = (data) => {
  const err = new Error('vendorNameId: This vendor is already a CSR partner.');
  err.response = { status: 400, data };
  return err;
};

beforeEach(() => {
  jest.clearAllMocks();
  mockParams = {};
  mockCfgVersion = 0;
  configAPI.getByCategory.mockResolvedValue([]);
  mockCanEditConfig = false;
  csrAPI.partnerRecords.vendorOptions.mockResolvedValue(VENDORS);
  csrAPI.partnerRecords.vendorRecords.mockResolvedValue([]);
});

describe('adding a partner', () => {
  test('one search-as-you-type picker; vendors read as the bare name, no service type', async () => {
    render(<CSRPartnerFormPage />);
    await screen.findByRole('combobox', { name: NAME });
    expect(screen.queryByRole('searchbox')).not.toBeInTheDocument();
    await userEvent.type(screen.getByRole('combobox', { name: NAME }), 'a');
    expect(within(screen.getByRole('listbox')).getAllByRole('option').map((o) => o.textContent))
      .toEqual(['A1 Classes', 'Kick Academy']);
    expect(screen.queryByText(/Coaching/)).not.toBeInTheDocument();
  });

  test('help names the exact Admin lists, never "ask an admin"', async () => {
    render(<CSRPartnerFormPage />);
    await screen.findByRole('combobox', { name: NAME });
    expect(screen.getByRole('combobox', { name: NAME })).toHaveAccessibleDescription('Added in Admin > Vendor Names, by an admin.');
    expect(screen.queryByText(/ask an admin/i)).not.toBeInTheDocument();
  });

  test('D-039: no TTA vendor record picker and no vendor-records call, before or after a pick', async () => {
    csrAPI.partnerRecords.create.mockResolvedValue({ id: 9 });
    render(<CSRPartnerFormPage />);
    await screen.findByRole('combobox', { name: NAME });
    expect(screen.queryByLabelText(RECORD)).not.toBeInTheDocument();
    await pick(NAME, 'A1 Classes');
    expect(screen.queryByLabelText(RECORD)).not.toBeInTheDocument();
    expect(screen.queryByRole('combobox', { name: RECORD })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: /save/i }));
    await waitFor(() => expect(csrAPI.partnerRecords.create).toHaveBeenCalled());
    expect(csrAPI.partnerRecords.vendorRecords).not.toHaveBeenCalled();
    expect(csrAPI.partnerRecords.create.mock.calls[0][0]).not.toHaveProperty('vendorId');
  });

  // D-041: a partner's type is its TTA vendor's service types, read-only.
  test('no partner-type picker: Add is the vendor name alone, and nothing about types is sent', async () => {
    csrAPI.partnerRecords.create.mockResolvedValue({ id: 9 });
    render(<CSRPartnerFormPage />);
    await screen.findByRole('combobox', { name: NAME });
    expect(screen.queryByRole('group', { name: TYPES })).not.toBeInTheDocument();
    expect(screen.queryByText(TYPES)).not.toBeInTheDocument();
    expect(screen.queryByRole('checkbox')).not.toBeInTheDocument();
    expect(configAPI.getByCategory).not.toHaveBeenCalled();
    await pick(NAME, 'A1 Classes');
    expect(screen.queryByLabelText(/address/i)).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: /save/i }));

    await waitFor(() => expect(csrAPI.partnerRecords.create).toHaveBeenCalledWith({ vendorNameId: 31 }));
    const body = csrAPI.partnerRecords.create.mock.calls[0][0];
    expect(body).not.toHaveProperty('partnerCategoryId');
    expect(body).not.toHaveProperty('partnerCategoryIds');
    expect(mockNavigate).toHaveBeenCalledWith('/csr/partners/9', expect.anything());
  });

  test('a vendor is required before anything is sent', async () => {
    render(<CSRPartnerFormPage />);
    await screen.findByRole('combobox', { name: NAME });
    await userEvent.click(screen.getByRole('button', { name: /save/i }));
    expect(await screen.findByText('Pick a vendor.')).toBeInTheDocument();
    expect(csrAPI.partnerRecords.create).not.toHaveBeenCalled();
  });

  test('a server vendor error shows under the vendor field', async () => {
    csrAPI.partnerRecords.create.mockRejectedValue(
      fieldErr({ vendorNameId: ['This vendor is already a CSR partner.'] }),
    );
    render(<CSRPartnerFormPage />);
    await screen.findByRole('combobox', { name: NAME });
    await pick(NAME, 'A1 Classes');
    await userEvent.click(screen.getByRole('button', { name: /save/i }));
    const help = await screen.findByText('This vendor is already a CSR partner.');
    expect(help).toHaveAttribute('id', 'p-vendor-help');
    expect(mockNavigate).not.toHaveBeenCalled();
  });

  test('a new partner shows no TTA summary: the link is read after it is saved', async () => {
    render(<CSRPartnerFormPage />);
    await screen.findByRole('combobox', { name: NAME });
    await pick(NAME, 'A1 Classes');
    expect(screen.queryByRole('heading', { name: 'From TTA' })).not.toBeInTheDocument();
  });

  test('no vendor left to add: says why, names the Admin list, and cannot save', async () => {
    csrAPI.partnerRecords.vendorOptions.mockResolvedValue([]);
    render(<CSRPartnerFormPage />);
    expect(await screen.findByText('No vendor names left to pick. Added in Admin > Vendor Names, by an admin.')).toBeInTheDocument();
    expect(screen.getByRole('combobox', { name: NAME })).toBeDisabled();
    expect(screen.getByRole('button', { name: /save/i })).toBeDisabled();
  });

  test.each([false, true])('D-037: no add row is offered, even with the Admin-lists right (%s)', async (right) => {
    mockCanEditConfig = right;
    render(<CSRPartnerFormPage />);
    await screen.findByRole('combobox', { name: NAME });
    await userEvent.type(screen.getByRole('combobox', { name: NAME }), 'Star Club');
    expect(screen.getByText('No vendor name matches.')).toBeInTheDocument();
    expect(screen.queryByRole('option', { name: /^add/i })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /^add/i })).not.toBeInTheDocument();
    expect(addConfigOption).not.toHaveBeenCalled();
  });
});

describe('editing a partner', () => {
  const PARTNER = {
    id: 5, vendorNameId: 31, name: 'A1 Classes', serviceType: 'Coaching',
    partnerCategoryId: 7, partnerCategoryName: 'Life Skills',
    partnerCategoryIds: [7, 8], partnerCategoryNames: ['Life Skills', 'Player Development'],
    isActive: true, vendorRecord: null,
  };

  beforeEach(() => {
    mockParams = { id: '5' };
    csrAPI.partnerRecords.getById.mockResolvedValue(PARTNER);
  });

  test('the vendor is read-only, shows the bare name, no type picker, and the PATCH carries the state only', async () => {
    csrAPI.partnerRecords.update.mockResolvedValue({ id: 5 });
    render(<CSRPartnerFormPage />);
    const vendor = await screen.findByLabelText(NAME);
    expect(vendor).toHaveAttribute('readonly');
    expect(vendor).toHaveValue('A1 Classes');
    expect(screen.queryByRole('checkbox', { name: /life skills|player development/i })).not.toBeInTheDocument();
    expect(screen.queryByText(TYPES)).not.toBeInTheDocument();

    await userEvent.click(screen.getByLabelText(/active/i));
    await userEvent.click(screen.getByRole('button', { name: /save/i }));
    await waitFor(() => expect(csrAPI.partnerRecords.update).toHaveBeenCalledWith('5', { isActive: false }));
    expect(csrAPI.partnerRecords.vendorOptions).not.toHaveBeenCalled();
    expect(csrAPI.partnerRecords.vendorRecords).not.toHaveBeenCalled();
  });

  test('not linked in TTA: the read-only summary says so and offers no picker', async () => {
    render(<CSRPartnerFormPage />);
    await screen.findByLabelText(NAME);
    expect(screen.getByRole('heading', { name: 'From TTA' })).toBeInTheDocument();
    expect(screen.getByText(NOT_SET_UP)).toBeInTheDocument();
    expect(screen.queryByRole('combobox', { name: RECORD })).not.toBeInTheDocument();
  });

  test('linked in TTA: registered name, service types, city and state; never PAN, bank or address', async () => {
    csrAPI.partnerRecords.getById.mockResolvedValue({
      ...PARTNER,
      vendorRecord: {
        id: 301, name: 'A1 Classes', registeredName: 'A1 Classes Pvt Ltd',
        serviceTypes: ['Coaching', 'Transport'], city: 'Pune', state: 'Maharashtra',
        panNumber: 'ABCDE1234F', bankName: 'HDFC Bank', accountNumber: '000111222333', address: '12 MG Road',
      },
    });
    render(<CSRPartnerFormPage />);
    await screen.findByLabelText(NAME);
    expect(screen.getByText('A1 Classes Pvt Ltd')).toBeInTheDocument();
    expect(screen.getByText('Coaching, Transport')).toBeInTheDocument();
    expect(screen.getByText('Pune, Maharashtra')).toBeInTheDocument();
    expect(screen.queryByText(NOT_SET_UP)).not.toBeInTheDocument();
    ['ABCDE1234F', 'HDFC Bank', '000111222333', '12 MG Road'].forEach((v) => {
      expect(screen.queryByText(new RegExp(v))).not.toBeInTheDocument();
    });
    expect(screen.queryByText(/PAN|bank|address/i)).not.toBeInTheDocument();
  });
});
