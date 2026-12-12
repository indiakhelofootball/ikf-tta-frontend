// D-044 (owner, 3 Dec 2026): the contacts list lives in CSR, not Admin. A
// person is stored once (D-037) and a grant's IKF representatives are picked
// from here, so an edit on this page reaches every grant that names them.
// Client and partner representatives are typed on the grant (owner, 3 Dec).
import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Alert } from '@mui/material';

import { csrAPI } from '../../services/api';
import { getAllPages } from '../../services/allPages';
import useGrants from '../../auth/useGrants';
import ConfirmDialog from '../common/ConfirmDialog';
import '../../styles/csrDesign.css';

const asList = (data) => (Array.isArray(data) ? data : data?.results || []);

const FIELDS = [
  { key: 'name', label: 'Name', required: true },
  { key: 'designation', label: 'Designation' },
  { key: 'email', label: 'Email', type: 'email' },
  { key: 'phone', label: 'Phone', type: 'tel' },
];
const EMPTY = { name: '', designation: '', email: '', phone: '', isActive: true };

const trimPerson = (p) => ({
  name: (p.name || '').trim(),
  designation: (p.designation || '').trim(),
  email: (p.email || '').trim(),
  phone: (p.phone || '').trim(),
});

const errorText = (err, fallback) => {
  const data = err?.response?.data;
  if (data?.detail) return data.detail;
  const field = data && ['email', 'name', 'phone', 'designation'].find((k) => data[k]);
  if (field) return [].concat(data[field])[0];
  return err?.message || fallback;
};

export default function CSRContactsPage() {
  const { canView, canEdit, isAdminRole } = useGrants();
  const canWrite = canEdit('csr') || isAdminRole;

  const [people, setPeople] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [search, setSearch] = useState('');

  const [formOpen, setFormOpen] = useState(false);
  const [editingId, setEditingId] = useState(null);
  const [form, setForm] = useState(EMPTY);
  const [formError, setFormError] = useState('');
  const [saving, setSaving] = useState(false);

  const [toDelete, setToDelete] = useState(null);
  const [deleting, setDeleting] = useState(false);

  const load = useCallback(async () => {
    try {
      setPeople(asList(await getAllPages(csrAPI.people.getAll)));
      setError('');
    } catch (e) {
      setError(e.message || 'Could not load contacts.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  const rows = useMemo(() => {
    const q = search.trim().toLowerCase();
    const sorted = [...people].sort((a, b) => (a.name || '').localeCompare(b.name || ''));
    if (!q) return sorted;
    return sorted.filter((p) => [p.name, p.designation, p.email, p.phone]
      .some((v) => (v || '').toLowerCase().includes(q)));
  }, [people, search]);

  if (!canView('csr')) {
    return <Alert severity="warning">You do not have access to CSR.</Alert>;
  }

  const openAdd = () => {
    setEditingId(null);
    setForm(EMPTY);
    setFormError('');
    setFormOpen(true);
  };

  const openEdit = (p) => {
    setEditingId(p.id);
    setForm({ ...EMPTY, ...trimPerson(p), isActive: p.isActive !== false });
    setFormError('');
    setFormOpen(true);
  };

  const closeForm = () => {
    setFormOpen(false);
    setEditingId(null);
    setFormError('');
  };

  const setField = (key) => (e) => {
    setForm((f) => ({ ...f, [key]: e.target.value }));
    setFormError('');
  };

  // Stored once: a second person with the same email is the same person typed
  // twice. The server refuses it too; this says so before the round trip.
  const emailTaken = (email) => {
    const lower = email.toLowerCase();
    return Boolean(lower) && people.some(
      (p) => (p.email || '').trim().toLowerCase() === lower && p.id !== editingId,
    );
  };

  const save = async (e) => {
    e.preventDefault();
    const person = trimPerson(form);
    if (!person.name || saving) return;
    if (emailTaken(person.email)) {
      setFormError(`A person with the email "${person.email}" is already on the list.`);
      return;
    }
    setSaving(true);
    try {
      if (editingId === null) {
        await csrAPI.people.create(person);
      } else {
        await csrAPI.people.update(editingId, { ...person, isActive: form.isActive });
      }
      closeForm();
      await load();
    } catch (err) {
      setFormError(errorText(err, 'Could not save the person. Try again.'));
    } finally {
      setSaving(false);
    }
  };

  const remove = async () => {
    const target = toDelete;
    let refusal = '';
    setDeleting(true);
    try {
      await csrAPI.people.delete(target.id);
    } catch (err) {
      refusal = errorText(err, `Could not delete ${target.name}. Try again.`);
    }
    setDeleting(false);
    setToDelete(null);
    await load();
    if (refusal) setError(refusal);
  };

  const editingName = editingId !== null
    ? (people.find((p) => p.id === editingId)?.name || form.name)
    : '';

  return (
    <div className="csrx csrx-page">
      <div className="ph">
        <div>
          <h2>Contacts</h2>
          <p>
            The IKF people picked as IKF representatives on each grant&apos;s
            Contacts tab. Client and partner representatives are typed on the
            grant itself. Editing a person here updates every grant.
          </p>
        </div>
        {canWrite && !formOpen && (
          <button type="button" className="newbtn" onClick={openAdd}>
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5"><path d="M12 5v14M5 12h14" /></svg>
            Add person
          </button>
        )}
      </div>

      {error && <Alert severity="error" className="pt-alert">{error}</Alert>}

      {canWrite && formOpen && (
        <form className="pform people-form" onSubmit={save} noValidate>
          <section className="pform-sec pform-sec--detail">
            <h3 className="pform-legend">{editingId === null ? 'New person' : `Edit ${editingName}`}</h3>
            <div className="pform-row">
              {FIELDS.slice(0, 2).map((f) => (
                <div className="pform-field" key={f.key}>
                  <label htmlFor={`person-${f.key}`}>
                    {f.label}
                    {f.required && <span className="pform-req" aria-hidden="true"> *</span>}
                  </label>
                  <input
                    id={`person-${f.key}`}
                    type={f.type || 'text'}
                    value={form[f.key]}
                    onChange={setField(f.key)}
                    required={f.required}
                    autoFocus={f.required}
                  />
                </div>
              ))}
            </div>
            <div className="pform-row">
              {FIELDS.slice(2).map((f) => (
                <div className="pform-field" key={f.key}>
                  <label htmlFor={`person-${f.key}`}>{f.label}</label>
                  <input
                    id={`person-${f.key}`}
                    type={f.type || 'text'}
                    value={form[f.key]}
                    onChange={setField(f.key)}
                    aria-invalid={f.key === 'email' && Boolean(formError)}
                  />
                </div>
              ))}
            </div>
            {editingId !== null && (
              <label className="chk">
                <input
                  type="checkbox"
                  checked={form.isActive}
                  onChange={(e) => setForm((f) => ({ ...f, isActive: e.target.checked }))}
                />
                Active (offered on grants)
              </label>
            )}
            {formError ? <p className="pform-error" role="alert">{formError}</p> : null}
            <div className="pform-actions">
              <button type="submit" className="newbtn" disabled={!form.name.trim() || saving}>
                {editingId === null ? 'Add person' : 'Save'}
              </button>
              <button type="button" className="ghostbtn" onClick={closeForm} disabled={saving}>
                Cancel
              </button>
            </div>
          </section>
        </form>
      )}

      <div className="toolbar">
        <label className="sb">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><circle cx="11" cy="11" r="7" /><path d="M21 21l-4-4" /></svg>
          <input
            placeholder="Search name, designation, email or phone"
            aria-label="Search contacts"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </label>
      </div>

      {loading ? (
        <div className="loading"><div className="spin" /></div>
      ) : (
        <div className="twrap">
          <div className="lgrid lgrid--people lgrid-head">
            {['Name', 'Designation', 'Email', 'Phone', 'Status'].map((h) => <span key={h}>{h}</span>)}
          </div>

          {rows.length === 0 ? (
            <div className="empty">
              {people.length === 0
                ? 'No people yet.'
                : 'No people match. Clear the search.'}
            </div>
          ) : rows.map((p) => (
            <div className="lwrap" key={p.id}>
              <div className="lgrid lgrid--people lrow">
                <span className="t1">{p.name}</span>
                <span className="t2">{p.designation || '—'}</span>
                <span className="t2">{p.email || '—'}</span>
                <span className="fig nowrap">{p.phone || '—'}</span>
                <span className="lend">
                  <span className={`pill ${p.isActive !== false ? 'act' : 'closed'}`}>
                    {p.isActive !== false ? 'Active' : 'Inactive'}
                  </span>
                  {canWrite && (
                    <button
                      type="button" className="ghostbtn tight"
                      aria-label={`Edit ${p.name}`}
                      onClick={() => openEdit(p)}
                    >
                      Edit
                    </button>
                  )}
                  {isAdminRole && (
                    <button
                      type="button" className="ghostbtn tight"
                      aria-label={`Delete ${p.name}`}
                      onClick={() => setToDelete(p)}
                    >
                      Delete
                    </button>
                  )}
                </span>
              </div>
            </div>
          ))}

          {people.length > 0 && (
            <div className="tfoot">
              <span className="cnt">
                Showing {rows.length} of {people.length}
                {' '}{people.length === 1 ? 'person' : 'people'}
              </span>
            </div>
          )}
        </div>
      )}

      <ConfirmDialog
        open={Boolean(toDelete)}
        title="Delete person"
        message={toDelete ? `Delete ${toDelete.name} from the contacts list? This cannot be undone.` : ''}
        busy={deleting}
        onConfirm={remove}
        onClose={() => setToDelete(null)}
      />
    </div>
  );
}
