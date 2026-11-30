// D-039 point 5: what TTA holds for this partner, read through the link an
// admin sets on the TTA vendor record. CSR never chooses or changes that link.
// Only these four facts cross over; PAN, bank and address stay in TTA, and
// none of this ever reaches the funder portal.
import React from 'react';

export const NOT_SET_UP = 'Not set up in TTA yet. An admin links it in TTA Vendors.';

const fact = (label, value) => (
  <div className="fc" key={label}>
    <div className="fl">{label}</div>
    <div className={`fv${value ? '' : ' em'}`}>{value || 'Not set'}</div>
  </div>
);

export default function PartnerTTASummary({ record, headingId = 'pt-tta-h' }) {
  const where = record ? [record.city, record.state].filter(Boolean).join(', ') : '';
  const services = record && Array.isArray(record.serviceTypes) ? record.serviceTypes.filter(Boolean).join(', ') : '';

  return (
    <section className="pt-sec" aria-labelledby={headingId}>
      <h3 id={headingId} className="pt-h">From TTA</h3>
      <div className="panel pt-facts">
        <div className="dtl">
          <div className="facts nb">
            {record ? [
              fact('Registered name', record.registeredName),
              fact('Service types', services),
              fact('City, State', where),
            ] : (
              <div className="fc">
                <div className="fl">TTA vendor record</div>
                <div className="fv em">{NOT_SET_UP}</div>
              </div>
            )}
          </div>
        </div>
      </div>
      <p className="pform-help">Read-only. Kept in TTA Vendors.</p>
    </section>
  );
}
