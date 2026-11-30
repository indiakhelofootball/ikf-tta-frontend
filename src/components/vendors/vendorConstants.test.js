import { getVendorServiceTypes, sameServiceTypes, vendorSaveRefusal } from './vendorConstants';

test('a PAN-duplicate refusal is shown in the server\'s own words, without the field code name', () => {
  const err = new Error('panNumber: PAN ABCDE1234F already belongs to Alpha Sports.');
  err.response = { status: 400, data: { panNumber: ['PAN ABCDE1234F already belongs to Alpha Sports.'] } };
  expect(vendorSaveRefusal(err)).toBe('PAN ABCDE1234F already belongs to Alpha Sports.');
});

test('a refusal given as a plain string or detail is shown as is', () => {
  const err = new Error('x');
  err.response = { status: 400, data: { serviceTypes: 'A vendor needs at least one service type.' } };
  expect(vendorSaveRefusal(err)).toBe('A vendor needs at least one service type.');
  const denied = new Error('y');
  denied.response = { status: 403, data: { detail: 'Only an admin can change the vendor name link.' } };
  expect(vendorSaveRefusal(denied)).toBe('Only an admin can change the vendor name link.');
});

test('without a server body the error message or the fallback is used', () => {
  expect(vendorSaveRefusal(new Error('Network down'))).toBe('Network down');
  expect(vendorSaveRefusal(null)).toBe('Failed to save vendor');
});

test('a vendor\'s service types fall back to its single vendorType', () => {
  expect(getVendorServiceTypes({ serviceTypes: ['A', 'B'], vendorType: 'A' })).toEqual(['A', 'B']);
  expect(getVendorServiceTypes({ serviceTypes: [], vendorType: 'A' })).toEqual(['A']);
  expect(getVendorServiceTypes({})).toEqual([]);
  expect(sameServiceTypes(['A', 'B'], ['A', 'B'])).toBe(true);
  expect(sameServiceTypes(['A', 'B'], ['B', 'A'])).toBe(false);
});
