// src/components/vendors/vendorConstants.js

export const VENDOR_STATUSES = ['Verified', 'Pending', 'Rejected'];


export const VENDOR_STATUS_COLORS = {
  Verified: { bg: '#f0fdf4', color: '#16a34a', border: '#bbf7d0' },
  Active: { bg: '#f0fdf4', color: '#16a34a', border: '#bbf7d0' },
  Pending: { bg: '#fff7ed', color: '#ea580c', border: '#fed7aa' },
  Inactive: { bg: '#f1f5f9', color: '#64748b', border: '#cbd5e1' },
  Rejected: { bg: '#fef2f2', color: '#dc2626', border: '#fecaca' },
};

export const SORT_OPTIONS = [
  { value: 'latest', label: 'Latest First' },
  { value: 'oldest', label: 'Oldest First' },
  { value: 'name-asc', label: 'Name A-Z' },
  { value: 'name-desc', label: 'Name Z-A' },
];

// A vendor's service types as the screens show them. A row from a server that
// predates the list carries only the single vendorType.
export function getVendorServiceTypes(vendor) {
  if (!vendor) return [];
  if (Array.isArray(vendor.serviceTypes) && vendor.serviceTypes.length > 0) return vendor.serviceTypes;
  return vendor.vendorType ? [vendor.vendorType] : [];
}

export function sameServiceTypes(a = [], b = []) {
  return a.length === b.length && a.every((name, i) => name === b[i]);
}

export function normaliseVendorName(name) {
  return (name || '').trim().replace(/\s+/g, ' ').toLowerCase();
}

// The server's own words for a refused save. A DRF field error arrives as
// { panNumber: ["..."] }; the message is shown without the field's code name.
export function vendorSaveRefusal(error, fallback = 'Failed to save vendor') {
  const data = error?.response?.data;
  if (data && typeof data === 'object') {
    if (typeof data.message === 'string' && data.message) return data.message;
    if (typeof data.detail === 'string' && data.detail) return data.detail;
    for (const value of Object.values(data)) {
      const first = Array.isArray(value) ? value[0] : value;
      if (typeof first === 'string' && first.trim()) return first;
    }
  }
  return error?.message || fallback;
}
