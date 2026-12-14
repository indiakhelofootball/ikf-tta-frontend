import React from 'react';
import { render, screen, fireEvent, waitFor, within } from '@testing-library/react';
import '@testing-library/jest-dom';
import CSRPartnerDetailPage from './CSRPartnerDetailPage';

const mockNavigate = jest.fn();
jest.mock('react-router-dom', () => ({
  __esModule: true,
  useNavigate: () => mockNavigate,
  useParams: () => ({ id: '5' }),
  useLocation: () => ({ state: null }),
}), { virtual: true });

jest.mock('../../services/api', () => ({
  csrAPI: { partnerRecords: { getById: jest.fn(), delivered: jest.fn(), delete: jest.fn() } },
}));

jest.mock('../../auth/useGrants', () => ({
  __esModule: true,
  default: () => ({ canView: () => true, canEdit: () => true }),
}));

const { csrAPI } = require('../../services/api');

beforeEach(() => {
  jest.clearAllMocks();
  csrAPI.partnerRecords.getById.mockResolvedValue({
    id: 5, vendorNameId: 31, name: 'A1 Classes', serviceType: 'Coaching',
    partnerCategoryId: 7, partnerCategoryName: 'Life Skills',
    isActive: true, activityCount: 1, contactCount: 0,
  });
  csrAPI.partnerRecords.delivered.mockResolvedValue({
    activities: [{
      id: 41, title: 'Life skills camp', projectId: 11, projectName: 'Khelo Girls',
      activityType: 'Workshop', startDate: '2026-09-09', status: 'Completed', city: 'Pune',
    }],
    contacts: [],
  });
});

const NOT_SET_UP = 'Not set up in TTA yet. An admin links it in TTA Vendors.';

test('shows the partner and what it delivered; no "TTA service type" line', async () => {
  render(<CSRPartnerDetailPage />);
  expect(await screen.findByRole('heading', { name: 'A1 Classes' })).toBeInTheDocument();
  expect(screen.queryByText(/TTA service type/)).not.toBeInTheDocument();
  expect(screen.getByText('Coaching')).toBeInTheDocument();
  expect(screen.queryByText('Life Skills')).not.toBeInTheDocument();
  expect(screen.getByText('Workshop')).toBeInTheDocument();
  expect(screen.getByText('Khelo Girls')).toBeInTheDocument();
  expect(screen.getByText('No contacts represent this partner yet.')).toBeInTheDocument();
});

// D-041: the partner types are the TTA vendor's service types (serviceType).
test('the partner types are the vendor\'s service types, never the old CSR Partner Types', async () => {
  csrAPI.partnerRecords.getById.mockResolvedValue({
    id: 5, vendorNameId: 31, name: 'A1 Classes', serviceType: 'Coach, Ground',
    partnerCategoryId: 7, partnerCategoryName: 'Life Skills',
    partnerCategoryIds: [7, 8], partnerCategoryNames: ['Life Skills', 'Player Development'],
    isActive: true, vendorRecord: null,
  });
  render(<CSRPartnerDetailPage />);
  await screen.findByRole('heading', { name: 'A1 Classes' });
  expect(screen.getByText('Partner types')).toBeInTheDocument();
  expect(screen.getByText('Coach, Ground')).toBeInTheDocument();
  expect(screen.queryByText(/Life Skills|Player Development/)).not.toBeInTheDocument();
});

test('a partner whose vendor is not linked in TTA shows "Not set up in TTA" as its types', async () => {
  csrAPI.partnerRecords.getById.mockResolvedValue({
    id: 5, vendorNameId: 31, name: 'A1 Classes', serviceType: '',
    partnerCategoryNames: ['Life Skills'], isActive: true, vendorRecord: null,
  });
  render(<CSRPartnerDetailPage />);
  await screen.findByRole('heading', { name: 'A1 Classes' });
  expect(screen.getByText('Not set up in TTA')).toBeInTheDocument();
  expect(screen.queryByText('Life Skills')).not.toBeInTheDocument();
});

test('a partner with no TTA vendor record says so, and no removed notice shows', async () => {
  render(<CSRPartnerDetailPage />);
  await screen.findByRole('heading', { name: 'A1 Classes' });
  expect(screen.getByRole('heading', { name: 'From TTA' })).toBeInTheDocument();
  expect(screen.getByText(NOT_SET_UP)).toBeInTheDocument();
  expect(screen.queryByText('Registered name')).not.toBeInTheDocument();
  expect(screen.queryByText(/removed in TTA Admin/)).not.toBeInTheDocument();
});

test('a linked TTA record shows registered name, service types, city and state; never PAN, bank or address', async () => {
  csrAPI.partnerRecords.getById.mockResolvedValue({
    id: 5, vendorNameId: 31, name: 'A1 Classes',
    partnerCategoryId: 7, partnerCategoryName: 'Life Skills', isActive: true,
    vendorRecord: {
      id: 301, name: 'A1 Classes', registeredName: 'A1 Classes Pvt Ltd',
      serviceTypes: ['Coaching', 'Transport'], city: 'Pune', state: 'Maharashtra',
      panNumber: 'ABCDE1234F', bankName: 'HDFC Bank', accountNumber: '000111222333',
      ifscCode: 'HDFC0001234', address: '12 MG Road',
    },
  });
  render(<CSRPartnerDetailPage />);
  await screen.findByRole('heading', { name: 'A1 Classes' });
  const tta = screen.getByRole('region', { name: 'From TTA' });
  expect(within(tta).getByText('Registered name')).toBeInTheDocument();
  expect(within(tta).getByText('A1 Classes Pvt Ltd')).toBeInTheDocument();
  expect(within(tta).getByText('Service types')).toBeInTheDocument();
  expect(within(tta).getByText('Coaching, Transport')).toBeInTheDocument();
  expect(within(tta).getByText('Pune, Maharashtra')).toBeInTheDocument();
  expect(screen.queryByText(NOT_SET_UP)).not.toBeInTheDocument();
  ['ABCDE1234F', 'HDFC Bank', '000111222333', 'HDFC0001234', '12 MG Road'].forEach((v) => {
    expect(screen.queryByText(new RegExp(v))).not.toBeInTheDocument();
  });
  expect(screen.queryByText(/PAN|bank|address/i)).not.toBeInTheDocument();
});

test('a linked record missing a registered name says Not set rather than inventing one', async () => {
  csrAPI.partnerRecords.getById.mockResolvedValue({
    id: 5, vendorNameId: 31, name: 'A1 Classes', partnerCategoryName: 'Life Skills', isActive: true,
    vendorRecord: { id: 301, name: 'A1 Classes', registeredName: '', serviceTypes: ['Coaching'], city: '', state: 'Goa' },
  });
  render(<CSRPartnerDetailPage />);
  await screen.findByRole('heading', { name: 'A1 Classes' });
  const tta = screen.getByRole('region', { name: 'From TTA' });
  expect(within(tta).getByText('Not set')).toBeInTheDocument();
  expect(within(tta).getByText('Goa')).toBeInTheDocument();
});

test('a vendor name removed in TTA Admin carries a notice', async () => {
  csrAPI.partnerRecords.getById.mockResolvedValue({
    id: 5, vendorNameId: 31, name: 'A1 Classes (removed in TTA)', vendorNameRemoved: true,
    serviceType: 'Coaching', partnerCategoryId: 7, partnerCategoryName: 'Life Skills',
    isActive: true, vendorId: null, vendorRecord: null,
  });
  render(<CSRPartnerDetailPage />);
  expect(await screen.findByRole('heading', { name: 'A1 Classes (removed in TTA)' })).toBeInTheDocument();
  expect(screen.getByText(
    "This vendor name was removed in TTA Admin. Past activities keep it; it can't be picked for new ones.",
  )).toBeInTheDocument();
});

test('an activity title opens its grant on the Activities tab', async () => {
  render(<CSRPartnerDetailPage />);
  fireEvent.click(await screen.findByRole('button', { name: 'Life skills camp' }));
  expect(mockNavigate).toHaveBeenCalledWith('/csr/11', { state: { tab: 2 } });
});

test('a partner in use cannot be removed and the server says why', async () => {
  const detail = "This partner is named on 1 activity, so it can't be removed. Make it inactive instead.";
  const err = new Error(detail);
  err.response = { status: 409, data: { detail } };
  csrAPI.partnerRecords.delete.mockRejectedValue(err);

  render(<CSRPartnerDetailPage />);
  fireEvent.click(await screen.findByRole('button', { name: 'Remove' }));
  const dialog = await screen.findByRole('dialog');
  fireEvent.click(within(dialog).getByRole('button', { name: 'Remove' }));

  expect(await screen.findByText(detail)).toBeInTheDocument();
  expect(csrAPI.partnerRecords.delete).toHaveBeenCalledWith('5');
  await waitFor(() => expect(mockNavigate).not.toHaveBeenCalledWith('/csr/partners'));
});
