// D-021: a CSR partner is a vendor picked from the TTA Admin vendor-name list,
// never typed, plus its partner types. The vendor is fixed once the partner
// exists; only the types and active state change. Address, PAN and bank stay
// on the TTA vendor record.
// D-039: CSR never chooses which TTA vendor record a partner is. An admin links
// the record to the vendor name in TTA; CSR only shows what that link reads.
// A partner may have several partner types, at least one.
import React, { useEffect, useMemo, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';

import { csrAPI } from '../../services/api';
import useFreshConfigList from './useFreshConfigList';
import ConfigListHelp from './ConfigListHelp';
import CSRCombobox from './CSRCombobox';
import PartnerTTASummary from './PartnerTTASummary';
import '../../styles/csrDesign.css';

const VENDOR_HELP = 'Added in Admin > Vendor Names, by an admin.';
const CATEGORY_HELP = 'Added in Admin > CSR > CSR Partner Types, by an admin.';
const REMOVED = ' (removed in TTA)';

const fieldError = (data, key) => {
  const v = data?.[key];
  if (!v) return '';
  return Array.isArray(v) ? v[0] : String(v);
};

const sameId = (a, b) => String(a) === String(b);

export default function CSRPartnerFormPage() {
  const { id } = useParams();
  const navigate = useNavigate();
  const isEdit = Boolean(id);

  const [partner, setPartner] = useState(null);
  const [vendorOptions, setVendorOptions] = useState([]);
  const [form, setForm] = useState({ vendorNameId: '', partnerCategoryIds: [], isActive: true });
  const [errors, setErrors] = useState({});
  const [saveError, setSaveError] = useState('');
  const [loading, setLoading] = useState(true);
  const [loadFailed, setLoadFailed] = useState(false);
  const [saving, setSaving] = useState(false);

  const categoryList = useFreshConfigList('partner_category');
  const partnerCategories = categoryList.items;

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setLoadFailed(false);
    const request = isEdit ? csrAPI.partnerRecords.getById(id) : csrAPI.partnerRecords.vendorOptions();
    request
      .then((data) => {
        if (cancelled) return;
        if (isEdit) {
          setPartner(data);
          let held = [];
          if (Array.isArray(data.partnerCategoryIds)) held = data.partnerCategoryIds;
          else if (data.partnerCategoryId != null) held = [data.partnerCategoryId];
          setForm({
            vendorNameId: data.vendorNameId ?? '',
            partnerCategoryIds: held,
            isActive: data.isActive !== false,
          });
        } else {
          setVendorOptions(Array.isArray(data) ? data : data?.results || []);
        }
        setLoading(false);
      })
      .catch(() => {
        if (cancelled) return;
        setLoadFailed(true);
        setLoading(false);
      });
    return () => { cancelled = true; };
  }, [id, isEdit]);

  const vendorChoices = useMemo(() => [...vendorOptions]
    .sort((a, b) => (a.name || '').localeCompare(b.name || ''))
    .map((v) => ({ id: v.id, label: v.name })), [vendorOptions]);

  // Active Admin types are offered. A type this partner already holds that
  // Admin has since removed stays listed, marked, so an edit does not silently
  // drop it; new partners cannot pick it.
  const categoryChoices = useMemo(() => {
    const active = partnerCategories.map((c) => ({ id: c.id, label: c.name }));
    const heldIds = Array.isArray(partner?.partnerCategoryIds) ? partner.partnerCategoryIds : [];
    const heldNames = Array.isArray(partner?.partnerCategoryNames) ? partner.partnerCategoryNames : [];
    const removed = heldIds
      .map((cid, i) => ({ cid, name: heldNames[i] }))
      .filter(({ cid }) => !active.some((c) => sameId(c.id, cid)))
      .map(({ cid, name }) => {
        const base = name || `#${cid}`;
        return { id: cid, label: base.endsWith(REMOVED) ? base : `${base}${REMOVED}` };
      });
    return [...active, ...removed];
  }, [partnerCategories, partner]);

  const pickVendor = (value) => {
    setForm((f) => ({ ...f, vendorNameId: value }));
    setErrors((errs) => ({ ...errs, vendorNameId: '' }));
  };

  const toggleCategory = (cid) => {
    setForm((f) => ({
      ...f,
      partnerCategoryIds: f.partnerCategoryIds.some((v) => sameId(v, cid))
        ? f.partnerCategoryIds.filter((v) => !sameId(v, cid))
        : [...f.partnerCategoryIds, cid],
    }));
    setErrors((errs) => ({ ...errs, partnerCategoryIds: '' }));
  };

  const setActive = (e) => setForm((f) => ({ ...f, isActive: e.target.checked }));

  const back = () => navigate(isEdit ? `/csr/partners/${id}` : '/csr/partners');

  const blockedNoVendors = !isEdit && vendorOptions.length === 0;

  const handleSubmit = async (e) => {
    e.preventDefault();
    const next = {};
    if (!isEdit && form.vendorNameId === '') next.vendorNameId = 'Pick a vendor.';
    if (form.partnerCategoryIds.length === 0) next.partnerCategoryIds = 'Pick at least one partner type.';
    setErrors(next);
    if (Object.keys(next).length) return;

    const body = { partnerCategoryIds: form.partnerCategoryIds.map(Number) };
    if (isEdit) body.isActive = form.isActive;
    else body.vendorNameId = Number(form.vendorNameId);

    setSaving(true);
    setSaveError('');
    try {
      const saved = isEdit
        ? await csrAPI.partnerRecords.update(id, body)
        : await csrAPI.partnerRecords.create(body);
      navigate(`/csr/partners/${saved?.id ?? id}`, { state: { saved: isEdit ? 'Partner updated.' : 'Partner added.' } });
    } catch (err) {
      const data = err?.response?.data;
      const fields = {
        vendorNameId: fieldError(data, 'vendorNameId'),
        partnerCategoryIds: fieldError(data, 'partnerCategoryIds') || fieldError(data, 'partnerCategoryId'),
      };
      setErrors(fields);
      if (!Object.values(fields).some(Boolean)) {
        setSaveError(err?.message || 'Could not save this partner. Please try again.');
      }
      setSaving(false);
    }
  };

  const vendorHelp = blockedNoVendors ? `No vendor names left to pick. ${VENDOR_HELP}` : VENDOR_HELP;
  const categoryHelp = partnerCategories.length === 0 ? `No partner types yet. ${CATEGORY_HELP}` : CATEGORY_HELP;

  if (loading) {
    return (
      <div className="csrx csrx-page">
        <p className="pform-state">{isEdit ? 'Loading partner…' : 'Loading vendor list…'}</p>
      </div>
    );
  }

  if (loadFailed) {
    return (
      <div className="csrx csrx-page">
        <div className="pform-state pform-state-bad">
          <h2>{isEdit ? 'Partner not found' : 'Vendor list unavailable'}</h2>
          <p>
            {isEdit
              ? `No partner could be loaded for reference ${id}. It may have been removed, or you may not have access to it.`
              : 'The TTA vendor list could not be loaded. Try again in a moment.'}
          </p>
          <button type="button" className="ghostbtn" onClick={() => navigate('/csr/partners')}>
            Back to partners
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="csrx csrx-page">
      <nav className="pform-crumb" aria-label="Breadcrumb">
        <button type="button" className="pform-back" onClick={() => navigate('/csr/partners')}>
          Partners
        </button>
        <span aria-hidden="true">/</span>
        <span className="pform-crumb-now">{isEdit ? `Edit ${partner?.name || 'Partner'}` : 'New Partner'}</span>
      </nav>

      <form className="pform" onSubmit={handleSubmit} noValidate>
        <section className="pform-sec pform-sec--grant">
          <h2 className="pform-legend">Partner</h2>

          <div className="pform-field">
            <label htmlFor="p-vendor">
              Partner name {!isEdit && <span className="pform-req" aria-hidden="true">*</span>}
            </label>
            {isEdit ? (
              <input
                id="p-vendor" type="text" readOnly
                value={partner?.name || ''}
                aria-describedby="p-vendor-help"
              />
            ) : (
              <CSRCombobox
                id="p-vendor"
                value={form.vendorNameId}
                options={vendorChoices}
                onChange={pickVendor}
                placeholder="Search vendor names"
                emptyText="No vendor name matches."
                disabled={blockedNoVendors}
                aria-invalid={Boolean(errors.vendorNameId)}
                aria-describedby="p-vendor-help"
              />
            )}
            <p id="p-vendor-help" className={`pform-help${errors.vendorNameId ? ' bad' : ''}`}>
              {errors.vendorNameId || (isEdit ? VENDOR_HELP : vendorHelp)}
            </p>
          </div>

          <fieldset
            className="pform-field"
            aria-describedby="p-category-help"
            aria-invalid={errors.partnerCategoryIds ? true : undefined}
          >
            <legend>Partner types <span className="pform-req" aria-hidden="true">*</span></legend>
            {categoryList.status === 'ready' && categoryChoices.length > 0 && (
              <div className="pform-cities">
                {categoryChoices.map((c) => (
                  <label key={c.id} className="chk">
                    <input
                      type="checkbox"
                      checked={form.partnerCategoryIds.some((v) => sameId(v, c.id))}
                      onChange={() => toggleCategory(c.id)}
                    />
                    {c.label}
                  </label>
                ))}
              </div>
            )}
            <ConfigListHelp
              id="p-category-help" list={categoryList} noun="partner types"
              bad={Boolean(errors.partnerCategoryIds)}
            >
              {errors.partnerCategoryIds || categoryHelp}
            </ConfigListHelp>
          </fieldset>

          {isEdit && (
            <div className="pform-field">
              <label className="chk" htmlFor="p-active">
                <input id="p-active" type="checkbox" checked={form.isActive} onChange={setActive} />
                Active
              </label>
              <p className="pform-help">An inactive partner stays on past activities but cannot be picked for new ones.</p>
            </div>
          )}
        </section>

        {isEdit && <PartnerTTASummary record={partner?.vendorRecord || null} headingId="p-tta-h" />}

        {saveError ? <p className="pform-error" role="alert">{saveError}</p> : null}

        <div className="pform-actions">
          <button type="button" className="ghostbtn" onClick={back} disabled={saving}>
            Cancel
          </button>
          <button type="submit" className="newbtn" disabled={saving || blockedNoVendors || categoryList.status !== 'ready'}>
            {saving ? 'Saving…' : 'Save'}
          </button>
        </div>
      </form>
    </div>
  );
}
