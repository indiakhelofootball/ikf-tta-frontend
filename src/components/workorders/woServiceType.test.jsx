// D-039 defect 6: the work-order list filter, the work-order PDF and the
// detail view follow the type each order was raised for, never the vendor's.
// WorkOrderManagementPage reaches react-router-dom, which CRA's Jest cannot
// load, so its two call sites are checked as source.

import fs from 'fs';
import path from 'path';
import React from 'react';
import { render, screen } from '@testing-library/react';
import '@testing-library/jest-dom';

import { workOrdersAPI } from '../../services/api';
import { filterWorkOrdersByService, getWOServiceType, initialWOServiceType } from './workOrderData';
import WorkOrderDetailView from './WorkOrderDetailView';

jest.mock('../../services/api', () => ({
  workOrdersAPI: { getById: jest.fn() },
}));

jest.mock('../../auth/useGrants', () => ({
  __esModule: true,
  default: () => ({ canEdit: () => false, canView: () => true }),
}));

const PRINT_WO = { id: 1, workOrderNumber: 'WO-PR-SH-001', serviceType: 'Printing', vendorType: 'Coaching' };
const COACH_WO = { id: 2, workOrderNumber: 'WO-CO-SH-001', serviceType: 'Coaching', vendorType: 'Coaching' };

test('the service filter keeps orders by their own type', () => {
  expect(filterWorkOrdersByService([PRINT_WO, COACH_WO], 'Printing')).toEqual([PRINT_WO]);
  expect(filterWorkOrdersByService([PRINT_WO, COACH_WO], 'Coaching')).toEqual([COACH_WO]);
  expect(filterWorkOrdersByService([PRINT_WO, COACH_WO], '')).toEqual([PRINT_WO, COACH_WO]);
});

test('an order with no stored type falls back to the copy the server sends', () => {
  expect(getWOServiceType({ serviceType: null, vendorType: 'Printing' })).toBe('Printing');
  expect(getWOServiceType({})).toBe('');
});

test('only a vendor with exactly one type gets it chosen for a new order', () => {
  expect(initialWOServiceType(['Printing'])).toBe('Printing');
  expect(initialWOServiceType(['Printing', 'Coaching'])).toBe('');
  expect(initialWOServiceType([])).toBe('');
});

test('WorkOrderManagementPage filters and prints with the order\'s own type', () => {
  const src = fs.readFileSync(path.join(__dirname, 'WorkOrderManagementPage.jsx'), 'utf8');
  expect(src).toContain('list = filterWorkOrdersByService(list, filterService);');
  expect(src).toContain("doc.text(`${wo.vendorName || ''} - ${getWOServiceType(wo)}`, 14, 47);");
  expect(src).not.toMatch(/wo\.vendorType\s*===\s*filterService/);
});

test('the detail view shows one Service Type, the order\'s', async () => {
  workOrdersAPI.getById.mockResolvedValue({
    ...PRINT_WO, type: 'Fixed', amount: 1000, vendorName: 'Shree Services', status: 'Issued', changeLogs: [],
  });
  render(<WorkOrderDetailView open onClose={() => {}} workOrder={{ ...PRINT_WO, vendorName: 'Shree Services' }} />);
  expect(await screen.findByText('Printing')).toBeInTheDocument();
  expect(screen.getAllByText('Service Type')).toHaveLength(1);
  expect(screen.queryByText('Coaching')).not.toBeInTheDocument();
});
