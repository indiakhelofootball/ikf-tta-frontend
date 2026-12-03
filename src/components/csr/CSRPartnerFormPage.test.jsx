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

// mockCategories is what the server holds now. mockCachedCategories is the
// shared cache as it stood at login; the form must never read it.
let mockCategories = [];
let mockCachedCategories = [];
jest.mock('../../utils/adminStorage', () => ({
  getPartnerCategories: () => mockCachedCategories,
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
const serverCategories = () => Promise.resolve(mockCategories.map((c) => ({ id: c.id, value: c.name })));
const { addConfigOption } = require('../../utils/adminStorage');

const CATEGORIES = [
  { id: 7, name: 'Life Skills' },
  { id: 8, name: 'Player Development' },
];

const pick = async (label, name) => {
  const input = screen.getByRole('combobox', { name: label });
  await userEvent.clear(input);
  await userEvent.type(input, name);
  await userEvent.click(await screen.findByRole('option', { name }));
};

const NAME = /^partner name/i;
const TYPES = /partner types/i;
const RECORD = /tta vendor record/i;
const NOT_SET_UP = 'Not set up in TTA yet. An admin links it in TTA Vendors.';

const VENDORS = [
  { id: 31, name: 'A1 Classes', serviceType: 'Coaching' },
  { id: 32, name: 'Kick Academy', serviceType: 'Partner' },
];

const typeBox = (name) => within(screen.getByRole('group', { name: TYPES })).getByRole('checkbox', { name });

const fieldErr = (data) => {
  const err = new Error('vendorNameId: This vendor is already a CSR partner.');
  err.response = { status: 400, data };
  return err;
};

beforeEach(() => {
  jest.clearAllMocks();
  mockParams = {};
  mockCategories = CATEGORIES;
  mockCachedCategories = CATEGORIES;
  mockCfgVersion = 0;
  configAPI.getByCategory.mockImplementation(serverCategories);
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
    expect(screen.getByRole('group', { name: TYPES }))
      .toHaveAccessibleDescription('Added in Admin > CSR > CSR Partner Types, by an admin.');
    expect(screen.queryByText(/ask an admin/i)).not.toBeInTheDocument();
  });

  test('D-039: no TTA vendor record picker and no vendor-records call, before or after a pick', async () => {
    csrAPI.partnerRecords.create.mockResolvedValue({ id: 9 });
    render(<CSRPartnerFormPage />);
    await screen.findByRole('combobox', { name: NAME });
    expect(screen.queryByLabelText(RECORD)).not.toBeInTheDocument();
    await pick(NAME, 'A1 Classes');
    await userEvent.click(typeBox('Life Skills'));
    expect(screen.queryByLabelText(RECORD)).not.toBeInTheDocument();
    expect(screen.queryByRole('combobox', { name: RECORD })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: /save/i }));
    await waitFor(() => expect(csrAPI.partnerRecords.create).toHaveBeenCalled());
    expect(csrAPI.partnerRecords.vendorRecords).not.toHaveBeenCalled();
    expect(csrAPI.partnerRecords.create.mock.calls[0][0]).not.toHaveProperty('vendorId');
  });

  test('every active partner type is offered as a checkbox, none ticked', async () => {
    render(<CSRPartnerFormPage />);
    await screen.findByRole('combobox', { name: NAME });
    const boxes = within(screen.getByRole('group', { name: TYPES })).getAllByRole('checkbox');
    expect(boxes).toHaveLength(2);
    expect(boxes[0]).toHaveAccessibleName('Life Skills');
    expect(boxes[1]).toHaveAccessibleName('Player Development');
    boxes.forEach((b) => expect(b).not.toBeChecked());
  });

  test('saves the picked vendor and every ticked type as partnerCategoryIds, then opens the partner', async () => {
    csrAPI.partnerRecords.create.mockResolvedValue({ id: 9 });
    render(<CSRPartnerFormPage />);
    await screen.findByRole('combobox', { name: NAME });
    await pick(NAME, 'A1 Classes');
    await userEvent.click(typeBox('Life Skills'));
    await userEvent.click(typeBox('Player Development'));
    expect(screen.queryByLabelText(/address/i)).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: /save/i }));

    await waitFor(() => expect(csrAPI.partnerRecords.create).toHaveBeenCalledWith({
      vendorNameId: 31, partnerCategoryIds: [7, 8],
    }));
    expect(mockNavigate).toHaveBeenCalledWith('/csr/partners/9', expect.anything());
  });

  test('unticking a type drops it from what is sent', async () => {
    csrAPI.partnerRecords.create.mockResolvedValue({ id: 9 });
    render(<CSRPartnerFormPage />);
    await screen.findByRole('combobox', { name: NAME });
    await pick(NAME, 'A1 Classes');
    await userEvent.click(typeBox('Life Skills'));
    await userEvent.click(typeBox('Player Development'));
    await userEvent.click(typeBox('Life Skills'));
    await userEvent.click(screen.getByRole('button', { name: /save/i }));
    await waitFor(() => expect(csrAPI.partnerRecords.create).toHaveBeenCalledWith({
      vendorNameId: 31, partnerCategoryIds: [8],
    }));
  });

  test('at least one partner type is required before anything is sent', async () => {
    render(<CSRPartnerFormPage />);
    await screen.findByRole('combobox', { name: NAME });
    await pick(NAME, 'A1 Classes');
    await userEvent.click(screen.getByRole('button', { name: /save/i }));
    expect(await screen.findByText('Pick at least one partner type.')).toBeInTheDocument();
    expect(screen.getByRole('group', { name: TYPES })).toHaveAttribute('aria-invalid', 'true');
    expect(csrAPI.partnerRecords.create).not.toHaveBeenCalled();
  });

  test('a server vendor error shows under the vendor field', async () => {
    csrAPI.partnerRecords.create.mockRejectedValue(
      fieldErr({ vendorNameId: ['This vendor is already a CSR partner.'] }),
    );
    render(<CSRPartnerFormPage />);
    await screen.findByRole('combobox', { name: NAME });
    await pick(NAME, 'A1 Classes');
    await userEvent.click(typeBox('Life Skills'));
    await userEvent.click(screen.getByRole('button', { name: /save/i }));
    const help = await screen.findByText('This vendor is already a CSR partner.');
    expect(help).toHaveAttribute('id', 'p-vendor-help');
    expect(mockNavigate).not.toHaveBeenCalled();
  });

  test('a server partner-type error shows under the partner types', async () => {
    csrAPI.partnerRecords.create.mockRejectedValue(
      fieldErr({ partnerCategoryIds: ['That partner type was removed in TTA Admin.'] }),
    );
    render(<CSRPartnerFormPage />);
    await screen.findByRole('combobox', { name: NAME });
    await pick(NAME, 'A1 Classes');
    await userEvent.click(typeBox('Life Skills'));
    await userEvent.click(screen.getByRole('button', { name: /save/i }));
    const help = await screen.findByText('That partner type was removed in TTA Admin.');
    expect(help).toHaveAttribute('id', 'p-category-help');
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

  test('no partner types in Admin: says so and names the Admin list', async () => {
    mockCategories = [];
    render(<CSRPartnerFormPage />);
    await screen.findByRole('combobox', { name: NAME });
    expect(screen.getByText('No partner types yet. Added in Admin > CSR > CSR Partner Types, by an admin.')).toBeInTheDocument();
    expect(screen.queryByRole('checkbox')).not.toBeInTheDocument();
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

  test('the vendor is read-only, shows the bare name, and the PATCH carries types and state only', async () => {
    csrAPI.partnerRecords.update.mockResolvedValue({ id: 5 });
    render(<CSRPartnerFormPage />);
    const vendor = await screen.findByLabelText(NAME);
    expect(vendor).toHaveAttribute('readonly');
    expect(vendor).toHaveValue('A1 Classes');
    expect(typeBox('Life Skills')).toBeChecked();
    expect(typeBox('Player Development')).toBeChecked();

    await userEvent.click(screen.getByLabelText(/active/i));
    await userEvent.click(screen.getByRole('button', { name: /save/i }));
    await waitFor(() => expect(csrAPI.partnerRecords.update).toHaveBeenCalledWith('5', {
      partnerCategoryIds: [7, 8], isActive: false,
    }));
    expect(csrAPI.partnerRecords.vendorOptions).not.toHaveBeenCalled();
    expect(csrAPI.partnerRecords.vendorRecords).not.toHaveBeenCalled();
  });

  test('a type removed in Admin stays ticked and marked, and is kept on save', async () => {
    mockCategories = [{ id: 7, name: 'Life Skills' }];
    csrAPI.partnerRecords.getById.mockResolvedValue({
      ...PARTNER,
      partnerCategoryNames: ['Life Skills', 'Player Development (removed in TTA)'],
    });
    csrAPI.partnerRecords.update.mockResolvedValue({ id: 5 });
    render(<CSRPartnerFormPage />);
    await screen.findByLabelText(NAME);
    const boxes = within(screen.getByRole('group', { name: TYPES })).getAllByRole('checkbox');
    expect(boxes).toHaveLength(2);
    expect(boxes[0]).toHaveAccessibleName('Life Skills');
    expect(boxes[1]).toHaveAccessibleName('Player Development (removed in TTA)');
    expect(typeBox('Player Development (removed in TTA)')).toBeChecked();
    await userEvent.click(screen.getByRole('button', { name: /save/i }));
    await waitFor(() => expect(csrAPI.partnerRecords.update).toHaveBeenCalledWith('5', {
      partnerCategoryIds: [7, 8], isActive: true,
    }));
  });

  test('a removed type without the marker in its name still reads "(removed in TTA)"', async () => {
    mockCategories = [{ id: 7, name: 'Life Skills' }];
    render(<CSRPartnerFormPage />);
    await screen.findByLabelText(NAME);
    expect(typeBox('Player Development (removed in TTA)')).toBeChecked();
  });

  test('unticking every type is refused before anything is sent', async () => {
    render(<CSRPartnerFormPage />);
    await screen.findByLabelText(NAME);
    await userEvent.click(typeBox('Life Skills'));
    await userEvent.click(typeBox('Player Development'));
    await userEvent.click(screen.getByRole('button', { name: /save/i }));
    expect(await screen.findByText('Pick at least one partner type.')).toBeInTheDocument();
    expect(csrAPI.partnerRecords.update).not.toHaveBeenCalled();
  });

  test('a partner with only the single legacy type loads it ticked', async () => {
    csrAPI.partnerRecords.getById.mockResolvedValue({
      id: 5, vendorNameId: 31, name: 'A1 Classes', partnerCategoryId: 8,
      partnerCategoryName: 'Player Development', isActive: true, vendorRecord: null,
    });
    render(<CSRPartnerFormPage />);
    await screen.findByLabelText(NAME);
    expect(typeBox('Player Development')).toBeChecked();
    expect(typeBox('Life Skills')).not.toBeChecked();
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

// Owner rule (7 Sep): partner types are fetched when the form opens, never read
// from the login-time cache.
describe('partner types are fetched when the form opens', () => {
  const deferred = () => {
    let resolve;
    const promise = new Promise((res) => { resolve = res; });
    return { promise, resolve };
  };
  const expectTypes = (names) => {
    const boxes = within(screen.getByRole('group', { name: TYPES })).getAllByRole('checkbox');
    expect(boxes).toHaveLength(names.length);
    boxes.forEach((box, i) => expect(box).toHaveAccessibleName(names[i]));
  };

  test('says it is loading, holds Save, then shows the types the server sent', async () => {
    const pending = deferred();
    configAPI.getByCategory.mockReturnValue(pending.promise);
    render(<CSRPartnerFormPage />);
    await screen.findByRole('combobox', { name: NAME });

    expect(screen.getByRole('group', { name: TYPES })).toHaveAccessibleDescription('Loading partner types…');
    expect(screen.queryByRole('checkbox')).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: /save/i })).toBeDisabled();

    pending.resolve([{ id: 7, value: 'Life Skills' }, { id: 8, value: 'Player Development' }]);
    await waitFor(() => expectTypes(['Life Skills', 'Player Development']));
    expect(screen.getByRole('group', { name: TYPES }))
      .toHaveAccessibleDescription('Added in Admin > CSR > CSR Partner Types, by an admin.');
    expect(screen.getByRole('button', { name: /save/i })).toBeEnabled();
    expect(configAPI.getByCategory).toHaveBeenCalledWith('partner_category');
  });

  test('a type added in Admin after login is offered, and one retired since is not', async () => {
    mockCachedCategories = [...CATEGORIES, { id: 9, name: 'Retired Type' }];
    mockCategories = [...CATEGORIES, { id: 10, name: 'Added After Login' }];
    render(<CSRPartnerFormPage />);
    await screen.findByRole('combobox', { name: NAME });
    await waitFor(() => expectTypes(['Life Skills', 'Player Development', 'Added After Login']));
  });

  test('a failed fetch says so with Retry, keeps Save disabled, and Retry loads the types', async () => {
    configAPI.getByCategory.mockRejectedValue(new Error('Network error'));
    render(<CSRPartnerFormPage />);
    await screen.findByRole('combobox', { name: NAME });
    expect(await screen.findByRole('alert')).toHaveTextContent('Could not load the partner types.');
    expect(screen.queryByRole('checkbox')).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: /save/i })).toBeDisabled();

    configAPI.getByCategory.mockImplementation(serverCategories);
    await userEvent.click(screen.getByRole('button', { name: 'Retry' }));
    await waitFor(() => expectTypes(['Life Skills', 'Player Development']));
    expect(screen.queryByRole('alert')).toBeNull();
    expect(screen.getByRole('button', { name: /save/i })).toBeEnabled();
  });

  test('an edit keeps its retired type, marked, once the fresh list lands', async () => {
    mockParams = { id: '5' };
    mockCachedCategories = CATEGORIES;
    mockCategories = [{ id: 7, name: 'Life Skills' }];
    csrAPI.partnerRecords.getById.mockResolvedValue({
      id: 5, vendorNameId: 31, name: 'A1 Classes', isActive: true, vendorRecord: null,
      partnerCategoryIds: [7, 8], partnerCategoryNames: ['Life Skills', 'Player Development'],
    });
    render(<CSRPartnerFormPage />);
    await screen.findByLabelText(NAME);
    await waitFor(() => expectTypes(['Life Skills', 'Player Development (removed in TTA)']));
    expect(typeBox('Player Development (removed in TTA)')).toBeChecked();
  });
});
