// D-039 point 7: a partner holds a list of partner types. Rows written before
// the list existed carry only the single partnerCategoryName, which stands in.
export function partnerTypeNames(p) {
  if (!p) return [];
  if (Array.isArray(p.partnerCategoryNames) && p.partnerCategoryNames.length > 0) {
    return p.partnerCategoryNames.filter(Boolean);
  }
  return p.partnerCategoryName ? [p.partnerCategoryName] : [];
}

export const joinPartnerTypes = (p) => partnerTypeNames(p).join(', ');
