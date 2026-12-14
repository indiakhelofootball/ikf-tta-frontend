// D-041: a partner's type is its linked TTA vendor's service types, read-only
// (serviceType, comma-joined). It is empty until the vendor is linked in TTA.
// CSR never picks or stores a type.
export const NOT_IN_TTA = 'Not set up in TTA';
export const NO_SERVICE_TYPE = 'No service type in TTA';

export function partnerTypeNames(p) {
  if (!p || !p.serviceType) return [];
  return String(p.serviceType).split(',').map((s) => s.trim()).filter(Boolean);
}

export const joinPartnerTypes = (p) => partnerTypeNames(p).join(', ');

export const emptyTypeNote = (p) => (p && p.vendorRecord ? NO_SERVICE_TYPE : NOT_IN_TTA);
