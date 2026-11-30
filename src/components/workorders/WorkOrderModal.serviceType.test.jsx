// D-039: each work order says which of the vendor's service types it buys.
// Several types: staff must choose. One: it is taken. An old order keeps its
// own type, and an edit sends a type only when the user changed it.

import React from 'react';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import '@testing-library/jest-dom';

import { vendorsAPI, trialsAPI } from '../../services/api';
import WorkOrderModal from './WorkOrderModal';

jest.mock('../../services/api', () => ({
  configAPI: { getByCategory: jest.fn(), bulk: jest.fn(), delete: jest.fn() },
  vendorsAPI: { getOptions: jest.fn() },
  trialsAPI: { getAll: jest.fn() },
}));

jest.setTimeout(30000);

const vendor = (extra) => ({
  id: 42, vendorName: 'Shree Services', companyType: 'Proprietorship',
  contactPerson: 'Ravi', phone: '9876543210', panNumber: 'ABCDE1234F', tdsType: 'None',
  bankName: 'HDFC Bank', accountNumber: '50100012345678', ifscCode: 'HDFC0000123',
  ...extra,
});
const MULTI = vendor({ vendorType: 'Printing', serviceTypes: ['Printing', 'Coaching'] });
const SINGLE = vendor({ vendorType: 'Ground Staff', serviceTypes: ['Ground Staff'] });

beforeEach(() => {
  jest.clearAllMocks();
  trialsAPI.getAll.mockResolvedValue([]);
  localStorage.clear();
});

async function openCreate(v) {
  vendorsAPI.getOptions.mockResolvedValue({ vendors: [v], total: 1 });
  const onSave = jest.fn();
  render(<WorkOrderModal open onClose={() => {}} onSave={onSave} saving={false} />);
  await waitFor(() => expect(vendorsAPI.getOptions).toHaveBeenCalled());
  await userEvent.type(screen.getByPlaceholderText('Type to search vendor name...'), 'Shree');
  await userEvent.click(await screen.findByText(v.vendorName));
  await userEvent.click(screen.getByRole('button', { name: 'Create New Work Order' }));
  await userEvent.type(screen.getByPlaceholderText('e.g. 100000'), '5000');
  await userEvent.type(
    screen.getByPlaceholderText(`Describe the specific work for ${v.vendorName}...`),
    'Event work',
  );
  return onSave;
}

const serviceSelect = (shown) =>
  screen.getAllByRole('combobox').find((el) => el.textContent === shown);

async function chooseService(current, next) {
  await userEvent.click(serviceSelect(current));
  await userEvent.click(await screen.findByRole('option', { name: next }));
}

describe('new work order', () => {
  test('a vendor with several service types gets none pre-selected and the required error fires (defect 1)', async () => {
    const onSave = await openCreate(MULTI);
    expect(screen.getByText('Select service type')).toBeInTheDocument();
    expect(screen.queryByText(/^WO-/)).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Save Work Order' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Select the service type for this work order');
    expect(onSave).not.toHaveBeenCalled();
  });

  test('the chosen type is sent and sets the work order number prefix', async () => {
    const onSave = await openCreate(MULTI);
    await chooseService('Select service type', 'Coaching');
    expect(screen.getByText('WO-CO-SH-001')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Save Work Order' }));
    expect(onSave).toHaveBeenCalledTimes(1);
    expect(onSave.mock.calls[0][0].serviceType).toBe('Coaching');
    expect(onSave.mock.calls[0][0].workOrderNumber).toBe('WO-CO-SH-001');
  });

  test('a vendor with exactly one service type has it selected', async () => {
    const onSave = await openCreate(SINGLE);
    expect(screen.getByText('WO-GR-SH-001')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Save Work Order' }));
    expect(onSave).toHaveBeenCalledTimes(1);
    expect(onSave.mock.calls[0][0].serviceType).toBe('Ground Staff');
  });
});

describe('editing an existing work order', () => {
  const OLD_WO = {
    id: 9, vendorId: 42, workOrderNumber: 'WO-PR-SH-001', type: 'Fixed', amount: 5000,
    serviceDescription: 'Banners', status: 'Issued', serviceType: 'Printing', vendorType: 'Printing',
  };

  async function openEdit(wo, v) {
    vendorsAPI.getOptions.mockResolvedValue({ vendors: [v], total: 1 });
    const onSave = jest.fn();
    render(<WorkOrderModal open onClose={() => {}} onSave={onSave} saving={false} workOrder={wo} />);
    await screen.findByText(v.vendorName);
    return onSave;
  }

  test('shows its own type even after the vendor list changed, and an untouched save sends no serviceType', async () => {
    const onSave = await openEdit(OLD_WO, vendor({ vendorType: 'Coaching', serviceTypes: ['Coaching', 'Ground Staff'] }));
    expect(serviceSelect('Printing')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Update Work Order' }));
    expect(onSave).toHaveBeenCalledTimes(1);
    expect(onSave.mock.calls[0][0]).not.toHaveProperty('serviceType');
  });

  test('a type the user changed is sent, and the work order number stays', async () => {
    const onSave = await openEdit(OLD_WO, vendor({ vendorType: 'Printing', serviceTypes: ['Printing', 'Coaching'] }));
    await chooseService('Printing', 'Coaching');
    await userEvent.click(screen.getByRole('button', { name: 'Update Work Order' }));
    expect(onSave).toHaveBeenCalledTimes(1);
    expect(onSave.mock.calls[0][0].serviceType).toBe('Coaching');
    expect(onSave.mock.calls[0][0].workOrderNumber).toBe('WO-PR-SH-001');
  });

  test('an order shown with the vendor type as fallback is saved without inventing a serviceType', async () => {
    const legacy = { ...OLD_WO, serviceType: null, vendorType: 'Printing' };
    const onSave = await openEdit(legacy, vendor({ vendorType: 'Printing', serviceTypes: ['Printing'] }));
    await userEvent.click(screen.getByRole('button', { name: 'Update Work Order' }));
    expect(onSave).toHaveBeenCalledTimes(1);
    expect(onSave.mock.calls[0][0]).not.toHaveProperty('serviceType');
  });
});
