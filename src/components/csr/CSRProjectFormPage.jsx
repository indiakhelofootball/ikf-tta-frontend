// CSR project form — a PAGE, not a dialog. The previous surface was an MUI
// <Dialog>, the last thing in this module still rendering outside .csrx, which
// is why it arrived unstyled: none of the design tokens live outside that
// scope. A grant is also the largest record the module holds, and a record you
// have to scroll inside a 600px box is a record nobody checks before saving.
//
// Fields, validation and payload shape are carried over unchanged from
// CSRProjectModal; the comments that explain WHY a field behaves as it does
// come with them.
import React, { useState, useEffect, useMemo, useCallback } from 'react';
import { useParams, useNavigate, useLocation } from 'react-router-dom';
import { Typography } from '@mui/material';

import { csrAPI } from '../../services/api';
import { getAllPages } from '../../services/allPages';
import { pendingDeliverables } from './csrContractRules';
import { GRANT_TABS, grantTabState } from './grantTabs';
import useFreshConfigList from './useFreshConfigList';
import ConfigListHelp from './ConfigListHelp';
import ConfirmDialog from '../common/ConfirmDialog';
import CSRCombobox from './CSRCombobox';
import GrantCityPicker from './GrantCityPicker';
import { fyLabel, fyOf, fyOptions } from './financialYear';
import '../../styles/csrDesign.css';

// A grant created Closed freezes its certificate before it has an id, so before
// any expense can count. Closing is an edit, never a starting state.
const STATUS_OPTIONS = ['Active', 'Closed'];
const CREATE_STATUS_OPTIONS = ['Active'];
const FIELD_ERROR_KEYS = ['status', 'financialYear', 'funderId'];
const firstMessage = (v) => (Array.isArray(v) ? v[0] : v);

const EMPTY = {
  name: '', funderId: '', sanctionedAmount: '',
  startDate: '', endDate: '', fundsReceivedOn: '', agreedBudget: [], status: 'Active', description: '',
  financialYear: '',
  projectRefId: '', season: '', showHeldBackToFunder: false, cityIds: [],
};

// The five fields the completion bar tracks. Three of them are what the form
// actually refuses to save without; start and end date are tracked because a
// grant with no term is the single most common thing that comes back from the
// funder for correction — counting them puts that omission on screen while the
// form is still open, without hardening into a validation rule the office
// cannot get past when a date genuinely is not agreed yet.
const filled = (f) => ({
  name: f.name.trim() !== '',
  funder: f.funderId !== '',
  sanctionedAmount: f.sanctionedAmount !== '' && !Number.isNaN(Number(f.sanctionedAmount)) && Number(f.sanctionedAmount) >= 0,
  startDate: f.startDate !== '',
  endDate: f.endDate !== '',
});
const TRACKED_COUNT = 5;

const END_BEFORE_START = 'End date must be on or after the start date.';
// ISO yyyy-mm-dd strings order the same way the dates do.
const endsBeforeStart = (f) => f.startDate !== '' && f.endDate !== '' && f.endDate < f.startDate;
// A grant of ₹0 is possible but rarely meant, so it is confirmed rather than
// refused. An already-saved ₹0 was confirmed once and is not asked again.
const needsZeroConfirm = (amount, saved) => Number(amount) === 0 && Number(saved) !== 0;
const NO_CITIES = [];
const NO_CITIES_LEFT = 'This grant has no cities left. Pick the cities it funds before saving.';

export default function CSRProjectFormPage() {
  const { id } = useParams();
  const navigate = useNavigate();
  const location = useLocation();
  const isEdit = Boolean(id);

  const [form, setForm] = useState(EMPTY);
  const [errors, setErrors] = useState({});
  const [project, setProject] = useState(null);
  const [loading, setLoading] = useState(isEdit);
  const [loadFailed, setLoadFailed] = useState(false);
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState('');
  const [confirmZero, setConfirmZero] = useState(false);
  // Closing a grant with promised work still open: { failed, titles }.
  const [closing, setClosing] = useState(null);
  // On a new grant the year follows the start date until someone picks one.
  const [fyPicked, setFyPicked] = useState(false);
  // null until the picker has loaded the project + season's cities.
  const [cityOptions, setCityOptions] = useState(null);

  // The record is loaded here rather than handed down, so the edit route is
  // reachable directly — a bookmark, a refresh, a link in a mail. A form that
  // rendered empty because nothing passed it a project would silently POST a
  // duplicate grant on save, so a failed load is a dead end on purpose.
  useEffect(() => {
    if (!isEdit) {
      setProject(null);
      setForm(EMPTY);
      setErrors({});
      setFyPicked(false);
      setLoading(false);
      setLoadFailed(false);
      return undefined;
    }
    let cancelled = false;
    setLoading(true);
    setLoadFailed(false);
    csrAPI.projects.getById(id)
      .then((data) => {
        if (cancelled) return;
        setProject(data);
        setForm({
          name: data.name || '',
          funderId: data.funderId ?? '',
          sanctionedAmount: data.sanctionedAmount ?? '',
          startDate: data.startDate || '',
          endDate: data.endDate || '',
          fundsReceivedOn: data.fundsReceivedOn || '',
          agreedBudget: (data.agreedBudget || []).map((r) => ({ head: r.head || '', amount: r.amount ?? '' })),
          status: data.status || 'Active',
          financialYear: (data.financialYear || '').replace(/^FY\s*/i, ''),
          description: data.description || '',
          projectRefId: data.projectRefId ?? '',
          season: data.season || '',
          showHeldBackToFunder: Boolean(data.showHeldBackToFunder),
          cityIds: (data.cities || []).map((c) => c.id),
        });
        setLoading(false);
      })
      .catch(() => {
        if (cancelled) return;
        setLoadFailed(true);
        setLoading(false);
      });
    return () => { cancelled = true; };
  }, [id, isEdit]);

  // Read from the server when the form opens. Only ConfigOption rows with a
  // numeric primary key are offered — anything else would post a value the
  // backend must reject.
  const projectList = useFreshConfigList('project_name');
  const seasonList = useFreshConfigList('season');
  const funderList = useFreshConfigList('csr_funder');
  const ttaProjects = useMemo(
    () => projectList.items.filter((p) => typeof p.id === 'number'),
    [projectList.items],
  );
  // The same catalogue TrialWizard reads (TrialWizard.jsx:74). Both halves of a
  // TTA project's identity come from config, so no `trials` grant is needed and
  // the 403 on /api/trials/ is not in the way.
  const ttaSeasons = useMemo(() => seasonList.items.map((x) => x.name).filter(Boolean), [seasonList.items]);
  // D-037: the funder is one Admin record, picked here and never typed.
  const funders = useMemo(() => funderList.items.filter((f) => typeof f.id === 'number'), [funderList.items]);
  // Only the funder is required. A grant with no TTA link must save even when the
  // TTA project or season list failed to load (owner, 2 Dec 2026).
  const listPending = funderList.status !== 'ready';

  const setBudget = (i, key, value) => setForm((f) => ({
    ...f,
    agreedBudget: f.agreedBudget.map((r, j) => (j === i ? { ...r, [key]: value } : r)),
  }));
  const budgetTotal = form.agreedBudget.reduce((sum, r) => sum + (Number(r.amount) || 0), 0);

  const setField = (k) => (e) => {
    const { value } = e.target;
    setForm((f) => ({ ...f, [k]: value }));
  };
  // A city belongs to one project + season, so changing either clears them.
  const setFunder = (value) => {
    setForm((f) => ({ ...f, funderId: value }));
    setErrors((x) => ({ ...x, funderId: undefined }));
  };
  const setIdentity = (k) => (e) => {
    const { value } = e.target;
    setForm((f) => ({ ...f, [k]: value, cityIds: [] }));
    setCityOptions(null);
  };
  const onCityOptions = useCallback((opts) => setCityOptions(opts), []);
  // The grant's stored cities are offered back only while the form still names
  // the project + season they were stored under; changing either clears them.
  const storedIdentity = Boolean(project)
    && String(form.projectRefId) === String(project.projectRefId ?? '')
    && form.season === (project.season || '');
  const heldCities = storedIdentity && project.cities ? project.cities : NO_CITIES;
  // A saved linked grant can lose its last city in TTA; Save would refuse it, so
  // the edit says so on open instead of only after Save.
  const noCitiesLeft = storedIdentity && form.projectRefId !== ''
    && heldCities.length === 0 && form.cityIds.length === 0;
  const setStartDate = (e) => {
    const { value } = e.target;
    setForm((f) => ({
      ...f,
      startDate: value,
      ...(!isEdit && !fyPicked ? { financialYear: fyOf(value) } : {}),
    }));
  };
  const setFinancialYear = (e) => {
    const { value } = e.target;
    setFyPicked(true);
    setForm((f) => ({ ...f, financialYear: value }));
    setErrors((x) => ({ ...x, financialYear: undefined }));
  };
  const fyChoices = fyOptions(form.startDate, form.financialYear);
  const derivedFy = fyOf(form.startDate);
  const statusChoices = isEdit ? STATUS_OPTIONS : CREATE_STATUS_OPTIONS;

  const progress = filled(form);
  const endDateError = endsBeforeStart(form) ? END_BEFORE_START : '';
  const done = Object.values(progress).filter(Boolean).length;
  const pct = Math.round((done / TRACKED_COUNT) * 100);

  const validate = () => {
    const next = {};
    if (!form.name.trim()) next.name = 'Required';
    if (form.funderId === '') next.funderId = 'Pick the funder.';
    if (form.sanctionedAmount === '' || Number.isNaN(Number(form.sanctionedAmount))) {
      next.sanctionedAmount = 'Enter an amount';
    } else if (Number(form.sanctionedAmount) < 0) {
      next.sanctionedAmount = "The sanctioned amount can't be negative.";
    }
    if (endsBeforeStart(form)) next.endDate = END_BEFORE_START;
    if (form.projectRefId !== '' && cityOptions?.length && form.cityIds.length === 0) {
      next.cityIds = 'Pick the cities this grant funds.';
    }
    setErrors(next);
    return Object.keys(next).length === 0;
  };

  // The confirmation toast lives on the list page as local state, so it cannot
  // be raised from here — the save now happens on a different route than the
  // one that reports it. Handing the message through navigation state keeps the
  // old behaviour: before this, a silent redirect was the only signal a save
  // had worked at all.
  // Edit grant on the grant's own page sends its path as returnTo, so Save and
  // Cancel go back there. Only a CSR path is honoured.
  const requested = location?.state?.returnTo;
  const returnTo = typeof requested === 'string' && requested.startsWith('/csr/') ? requested : '/csr/projects';
  const leave = useCallback(
    (saved) => navigate(returnTo, saved ? { state: { saved } } : undefined),
    [navigate, returnTo],
  );

  const handleSubmit = (e) => {
    e.preventDefault();
    if (!validate()) return;
    if (needsZeroConfirm(form.sanctionedAmount, isEdit ? project?.sanctionedAmount : undefined)) {
      setConfirmZero(true);
      return;
    }
    checkClosing();
  };

  // Closing freezes the certificate, so deliverables still open are named first.
  // Never a block, and a failed check says it could not look.
  const checkClosing = async () => {
    setConfirmZero(false);
    if (!isEdit || form.status !== 'Closed' || project?.status === 'Closed') {
      save();
      return;
    }
    setSaving(true);
    let found;
    try {
      const contracts = await getAllPages(csrAPI.workOrders.getAll, { project: id });
      found = { failed: false, titles: pendingDeliverables(contracts).map((d) => d.title) };
    } catch {
      found = { failed: true, titles: [] };
    }
    if (!found.failed && found.titles.length === 0) {
      save();
      return;
    }
    setSaving(false);
    setClosing(found);
  };

  const save = async () => {
    setClosing(null);
    const payload = {
      name: form.name.trim(),
      funderId: Number(form.funderId),
      sanctionedAmount: form.sanctionedAmount,
      status: form.status,
      financialYear: form.financialYear,
      description: form.description.trim(),
      startDate: form.startDate || null,
      endDate: form.endDate || null,
      fundsReceivedOn: form.fundsReceivedOn || null,
      agreedBudget: form.agreedBudget
        .filter((r) => r.head.trim() !== '' || String(r.amount).trim() !== '')
        .map((r) => ({ head: r.head.trim(), amount: r.amount })),
      projectRefId: form.projectRefId === '' ? null : Number(form.projectRefId),
      // Half of the TTA project's identity, and collected again for now.
      //
      // 26 Aug, 04:35 asked for it NOT to be asked: «तुमको season पूछने की जरूरत
      // ही नहीं रह जाएगा। वो trial तो किसी season का ही आएगा» — the trial carries
      // a season, so do not ask. That is the right end state and it is not
      // reachable yet: CSRProject.project is a FK to a config.ConfigOption row
      // holding only a NAME, and in TTA a project IS the pair
      // (trial_type, season) -- TrialWizard.jsx:117 refuses to submit without
      // both, and :124 rejects a duplicate on the pair. So the name alone does
      // not identify a TTA project: "IKF Trials" is two different projects,
      // Season 1 and Season 5.
      //
      // Until the link points at a trial (see TTA_PROJECT_LINK_PROPOSAL.md),
      // the season is picked ALONGSIDE the project from the same two catalogues
      // TTA's own wizard uses, so the stored pair matches what TTA considers a
      // project instead of naming half of one.
      season: form.season,
      showHeldBackToFunder: form.showHeldBackToFunder,
      cityIds: form.projectRefId === '' ? [] : form.cityIds,
    };
    setSaving(true);
    setSaveError('');
    try {
      if (isEdit) await csrAPI.projects.update(id, payload);
      else await csrAPI.projects.create(payload);
      leave(isEdit ? 'Project updated.' : 'Project created.');
    } catch (err) {
      // Stay on the page. Navigating away on a failed save is how typed work
      // gets thrown out — the grant is gone and the person has nothing to retry.
      const data = err?.response?.data;
      const fieldErrors = {};
      FIELD_ERROR_KEYS.forEach((k) => {
        if (data && data[k]) fieldErrors[k] = firstMessage(data[k]);
      });
      if (Object.keys(fieldErrors).length) {
        setErrors((x) => ({ ...x, ...fieldErrors }));
        setSaveError('Not saved. Fix the field marked below.');
      } else {
        setSaveError(err?.message || 'Could not save this grant. Please try again.');
      }
      setSaving(false);
    }
  };

  // A saved reference whose catalog row has not arrived yet (or is no longer
  // offered) still has to render as itself. Falling back to the server's
  // read-only ttaProjectName keeps editing an unrelated field from silently
  // clearing the identity.
  const selectedTTAProject = form.projectRefId === '' ? null
    : ttaProjects.find((p) => p.id === Number(form.projectRefId))
      || { id: Number(form.projectRefId), name: project?.ttaProjectName || `#${form.projectRefId}` };
  // The native <select> can only offer what it lists, so an orphaned reference
  // is appended as its own option rather than left to fall through to the empty
  // value — which is exactly the silent clearing the fallback exists to stop.
  const options = selectedTTAProject && !ttaProjects.some((p) => p.id === selectedTTAProject.id)
    ? [...ttaProjects, selectedTTAProject]
    : ttaProjects;
  // Same for a funder Admin has since removed: the grant keeps it, by the name
  // the server still reads through it.
  const funderOptions = form.funderId !== '' && !funders.some((f) => f.id === Number(form.funderId))
    ? [...funders, { id: Number(form.funderId), name: project?.clientName || `#${form.funderId}` }]
    : funders;
  const funderChoices = funderOptions.map((f) => ({ id: f.id, label: f.name }));
  const funderName = funderChoices.find((f) => String(f.id) === String(form.funderId))?.label || '';

  if (loading) {
    return (
      <div className="csrx csrx-page">
        <p className="pform-state">Loading grant…</p>
      </div>
    );
  }

  if (loadFailed) {
    return (
      <div className="csrx csrx-page">
        <div className="pform-state pform-state-bad">
          <h2>Grant not found</h2>
          <p>
            No CSR project could be loaded for reference {id}. It may have been
            deleted, or you may not have access to it.
          </p>
          <button type="button" className="ghostbtn" onClick={() => navigate('/csr/projects')}>
            Back to projects
          </button>
        </div>
      </div>
    );
  }

  // The four passes a grant is entered in. Each names what it is for, and the
  // rail reports back what actually landed in it -- a step reading
  // "Rs 12,00,000 - Bharat Forge" beats a tick, because it lets someone confirm
  // the figure without scrolling back up to the field it came from.
  const money = form.sanctionedAmount === '' || Number.isNaN(Number(form.sanctionedAmount))
    ? '' : `\u20b9${Number(form.sanctionedAmount).toLocaleString('en-IN')}`;
  const steps = [
    {
      n: 1, label: 'Project details', hint: 'Name & description',
      done: progress.name, summary: form.name.trim(),
    },
    {
      n: 2, label: 'Funder & grant', hint: 'Who pays, and how much',
      done: progress.funder && progress.sanctionedAmount,
      summary: [money, funderName].filter(Boolean).join(' \u00b7 '),
    },
    {
      n: 3, label: 'Term & status', hint: 'When it runs',
      done: progress.startDate && progress.endDate,
      summary: form.startDate && form.endDate ? `${form.startDate} \u2192 ${form.endDate}` : '',
    },
    {
      n: 4, label: 'TTA link', hint: 'Optional',
      done: form.projectRefId !== '',
      summary: selectedTTAProject
        ? [selectedTTAProject.name, form.cityIds.length ? `${form.cityIds.length} ${form.cityIds.length === 1 ? 'city' : 'cities'}` : '']
          .filter(Boolean).join(' · ')
        : '',
    },
  ];
  // The ring is drawn from the same count the steps read, so the number and the
  // ticks can never disagree. 2*pi*r, r=26.
  const RING = 163.4;

  return (
    <div className="csrx csrx-page">
      <nav className="pform-crumb" aria-label="Breadcrumb">
        <button type="button" className="pform-back" onClick={() => leave()}>Projects</button>
        <span aria-hidden="true">/</span>
        <span className="pform-crumb-now">{isEdit ? 'Edit Project' : 'New Project'}</span>
      </nav>

      <div className="pform-shell">
        <form className="pform" onSubmit={handleSubmit} noValidate>

          <section className="pform-sec pform-sec--grant">
            <h2 className="pform-legend">Project details</h2>
            <p className="pform-sub">Name the initiative and describe what it sets out to do.</p>

            <div className="pform-field">
              <label htmlFor="csr-name">Project name <span className="pform-req" aria-hidden="true">*</span></label>
              <div className={`pform-input${progress.name ? ' ok' : ''}`}>
                <input
                  id="csr-name" type="text" value={form.name} onChange={setField('name')}
                  aria-invalid={Boolean(errors.name)} aria-describedby="csr-name-help"
                />
              </div>
              <p id="csr-name-help" className={`pform-help${errors.name ? ' bad' : ''}`}>
                {errors.name || 'Appears on the project card and every funder report.'}
              </p>
            </div>

            <div className="pform-field">
              <label htmlFor="csr-desc">Description</label>
              <textarea
                id="csr-desc" rows={4} value={form.description} onChange={setField('description')}
                placeholder="What the initiative does, where, and for whom."
              />
            </div>
          </section>

          <section className="pform-sec pform-sec--funder">
            <h2 className="pform-legend">Funder &amp; grant</h2>
            <p className="pform-sub">Who is funding this, and how much is sanctioned.</p>

            <div className="pform-row">
              <div className="pform-field">
                <label htmlFor="csr-client">Client / Funder <span className="pform-req" aria-hidden="true">*</span></label>
                <CSRCombobox
                  id="csr-client"
                  value={form.funderId}
                  options={funderChoices}
                  onChange={setFunder}
                  placeholder="Search funders"
                  emptyText="No funder matches."
                  disabled={funderList.status !== 'ready'}
                  aria-invalid={Boolean(errors.funderId)}
                  aria-describedby="csr-client-help"
                />
                <ConfigListHelp id="csr-client-help" list={funderList} noun="funders" bad={Boolean(errors.funderId)}>
                  {errors.funderId || 'Added in Admin > CSR > Funder Organisations, by an admin.'}
                </ConfigListHelp>
              </div>

              <div className="pform-field">
                <label htmlFor="csr-amount">Sanctioned amount (₹) <span className="pform-req" aria-hidden="true">*</span></label>
                <div className={`pform-input${progress.sanctionedAmount ? ' ok' : ''}`}>
                  <input
                    id="csr-amount" type="number" value={form.sanctionedAmount}
                    onChange={setField('sanctionedAmount')}
                    aria-invalid={Boolean(errors.sanctionedAmount)}
                    aria-describedby={errors.sanctionedAmount ? 'csr-amount-help' : undefined}
                  />
                </div>
                {errors.sanctionedAmount ? (
                  <p id="csr-amount-help" className="pform-help bad">{errors.sanctionedAmount}</p>
                ) : null}
              </div>
              <div className="pform-field">
                <label htmlFor="csr-received">Money received on</label>
                <input
                  id="csr-received" type="date" value={form.fundsReceivedOn}
                  onChange={setField('fundsReceivedOn')} aria-describedby="csr-received-help"
                />
                <p id="csr-received-help" className="pform-help">The funder sees this date.</p>
              </div>
            </div>

            <fieldset className="pform-field pform-budget">
              <legend>Agreed budget</legend>
              <p className="pform-help">
                The budget heads the grant agreed, as the proposal states them. The funder sees them beside what was spent.
              </p>
              {form.agreedBudget.map((row, i) => (
                <div className="pform-row" key={i}>
                  <div className="pform-field">
                    <label htmlFor={`csr-bh-${i}`}>Head {i + 1}</label>
                    <input
                      id={`csr-bh-${i}`} type="text" maxLength={120} value={row.head}
                      onChange={(e) => setBudget(i, 'head', e.target.value)}
                    />
                  </div>
                  <div className="pform-field">
                    <label htmlFor={`csr-ba-${i}`}>Amount (₹)</label>
                    <input
                      id={`csr-ba-${i}`} type="number" min="0" value={row.amount}
                      onChange={(e) => setBudget(i, 'amount', e.target.value)}
                    />
                  </div>
                  <button
                    type="button" className="ghostbtn" aria-label={`Remove head ${i + 1}`}
                    onClick={() => setForm((f) => ({ ...f, agreedBudget: f.agreedBudget.filter((_, j) => j !== i) }))}
                  >
                    Remove
                  </button>
                </div>
              ))}
              <button
                type="button" className="ghostbtn"
                onClick={() => setForm((f) => ({ ...f, agreedBudget: [...f.agreedBudget, { head: '', amount: '' }] }))}
              >
                Add a budget head
              </button>
              {budgetTotal > 0 && (
                <p className="pform-help">Total of the heads: ₹{budgetTotal.toLocaleString('en-IN')}</p>
              )}
            </fieldset>

            <div className="pform-field">
              <label className="chk">
                <input
                  type="checkbox" role="switch" checked={form.showHeldBackToFunder}
                  aria-describedby="csr-heldback-help"
                  onChange={(e) => setForm((f) => ({ ...f, showHeldBackToFunder: e.target.checked }))}
                />
                Show cancelled and overdue activities to the funder
              </label>
              <p id="csr-heldback-help" className="pform-help">
                Off: the funder does not see cancelled activities, or planned ones whose date has passed. On: they see them, labelled with their status.
              </p>
            </div>
          </section>

          <section className="pform-sec pform-sec--dates">
            <h2 className="pform-legend">Term &amp; status</h2>
            <p className="pform-sub">The period the grant covers, and where it stands today.</p>

            {/* Two dates, and only ever two. A grant has a term; anything else a
                date could describe here belongs to a report or an activity. */}
            <div className="pform-row pform-row3">
              <div className="pform-field">
                <label htmlFor="csr-start">Start date</label>
                <div className={`pform-input${progress.startDate ? ' ok' : ''}`}>
                  <input id="csr-start" type="date" value={form.startDate} onChange={setStartDate} />
                </div>
              </div>
              <div className="pform-field">
                <label htmlFor="csr-end">End date</label>
                <div className={`pform-input${progress.endDate && !endDateError ? ' ok' : ''}`}>
                  <input
                    id="csr-end" type="date" value={form.endDate} onChange={setField('endDate')}
                    aria-invalid={Boolean(endDateError)}
                    aria-describedby={endDateError ? 'csr-end-help' : undefined}
                  />
                </div>
                {endDateError ? (
                  <p id="csr-end-help" className="pform-help bad">{endDateError}</p>
                ) : null}
              </div>
              <div className="pform-field">
                <label htmlFor="csr-status">Status</label>
                <select
                  id="csr-status" className="sel" value={form.status}
                  onChange={(e) => {
                    setField('status')(e);
                    setErrors((x) => ({ ...x, status: undefined }));
                  }}
                  aria-invalid={Boolean(errors.status)}
                  aria-describedby={errors.status ? 'csr-status-help' : undefined}
                >
                  {statusChoices.map((s) => (
                    <option key={s} value={s}>{s}</option>
                  ))}
                </select>
                {errors.status ? (
                  <p id="csr-status-help" className="pform-help bad">{errors.status}</p>
                ) : null}
              </div>
            </div>
            <div className="pform-row pform-row3">
              <div className="pform-field">
                <label htmlFor="csr-fy">Financial year</label>
                <select
                  id="csr-fy" className="sel" value={form.financialYear} onChange={setFinancialYear}
                  aria-invalid={Boolean(errors.financialYear)}
                  aria-describedby="csr-fy-help"
                >
                  <option value="">Not set</option>
                  {fyChoices.map((fy) => (
                    <option key={fy} value={fy}>{fyLabel(fy)}</option>
                  ))}
                </select>
                {errors.financialYear ? (
                  <p id="csr-fy-help" className="pform-help bad">{errors.financialYear}</p>
                ) : (
                  <p id="csr-fy-help" className="pform-help">
                    {!form.financialYear && derivedFy
                      ? `Funder sees ${fyLabel(derivedFy)} (from the start date)`
                      : 'The funder portal groups grants by this year.'}
                  </p>
                )}
              </div>
            </div>
          </section>

          <section className="pform-sec pform-sec--detail">
            <h2 className="pform-legend">TTA link</h2>
            <p className="pform-sub">Optional. Connects this grant to an existing TTA project.</p>

            {/* Both halves, side by side, because in TTA they are ONE identity:
                a project is the pair (name, season), and the name on its own
                names two different projects when a season is missing. Asked
                together for the same reason TrialWizard asks them together. */}
            <div className="pform-row">
              <div className="pform-field">
                <label htmlFor="csr-tta">TTA project</label>
                <select
                  id="csr-tta" className="sel"
                  value={form.projectRefId === '' ? '' : String(form.projectRefId)}
                  onChange={setIdentity('projectRefId')}
                  disabled={projectList.status !== 'ready'}
                  aria-describedby="csr-tta-help"
                >
                  <option value="">None</option>
                  {options.map((p) => (
                    <option key={p.id} value={String(p.id)}>{p.name}</option>
                  ))}
                </select>
                {/* Not "Runs Under" -- the 26 Aug review (03:27-04:17) called out
                    exactly this phrasing on the CSR project screen: a grant does
                    not run under a trial catalogue entry, the relationship reads
                    backwards. This is a link to the catalogue row, not a container. */}
                <ConfigListHelp id="csr-tta-help" list={projectList} noun="TTA projects">
                  Which existing TTA project this grant funds.
                </ConfigListHelp>
              </div>

              <div className="pform-field">
                <label htmlFor="csr-season">Season</label>
                <select
                  id="csr-season" className="sel"
                  value={form.season}
                  onChange={setIdentity('season')}
                  disabled={seasonList.status !== 'ready'}
                  aria-describedby="csr-season-help"
                >
                  <option value="">None</option>
                  {/* A season already stored that is no longer in the catalogue
                      still has to render as itself, or editing an unrelated
                      field would silently blank it -- the same fallback the
                      project picker above needs and for the same reason. */}
                  {(ttaSeasons.includes(form.season) || !form.season
                    ? ttaSeasons
                    : [...ttaSeasons, form.season]
                  ).map((x) => (
                    <option key={x} value={x}>{x}</option>
                  ))}
                </select>
                <ConfigListHelp id="csr-season-help" list={seasonList} noun="seasons">
                  Which season of that project. A project name without a season names two.
                </ConfigListHelp>
              </div>
            </div>

            {form.projectRefId !== '' && (
              <GrantCityPicker
                projectRefId={form.projectRefId}
                season={form.season}
                value={form.cityIds}
                onChange={(cityIds) => {
                  setForm((f) => ({ ...f, cityIds }));
                  if (cityIds.length) setErrors((e) => ({ ...e, cityIds: undefined }));
                }}
                onOptions={onCityOptions}
                error={errors.cityIds || (noCitiesLeft ? NO_CITIES_LEFT : undefined)}
                held={heldCities}
                staleIds={project?.staleCityIds || NO_CITIES}
              />
            )}
          </section>

          {saveError ? <p className="pform-error" role="alert">{saveError}</p> : null}

          <div className="pform-actions">
            <button type="button" className="ghostbtn" onClick={() => leave()} disabled={saving}>
              Cancel
            </button>
            <button type="submit" className="newbtn" disabled={saving || listPending}>
              {saving ? 'Saving\u2026' : 'Save'}
            </button>
          </div>
        </form>
        <ConfirmDialog
          open={confirmZero}
          title="Save a ₹0 grant?"
          message="The sanctioned amount is ₹0. Is that right?"
          confirmLabel="Yes, save"
          cancelLabel="Change amount"
          destructive={false}
          onConfirm={checkClosing}
          onClose={() => setConfirmZero(false)}
        />
        <ConfirmDialog
          open={closing !== null}
          title={closing?.failed ? 'Close this grant?' : 'These are left. Close anyway?'}
          message={closing?.failed
            ? "Could not check whether any deliverables are still left. Nothing has been saved yet."
            : (
              <>
                <Typography variant="body2" gutterBottom>Promised to the funder and not finished yet:</Typography>
                <ul className="csr-delete-list">{(closing?.titles || []).map((t, i) => <li key={`${i}-${t}`}>{t}</li>)}</ul>
                <Typography variant="body2">
                  If one will not be done, mark it Not Delivered. Nothing has been saved yet.
                </Typography>
              </>
            )}
          confirmLabel="Close anyway"
          cancelLabel={closing?.failed ? 'Go back' : 'Go back and finish'}
          onConfirm={save}
          onClose={() => setClosing(null)}
          onCancel={closing?.failed
            ? undefined
            : () => navigate(`/csr/${id}`, grantTabState(GRANT_TABS.contracts))}
        />

        <aside className="pform-rail" aria-label="Setup progress">
          <h2 className="pform-rail-h">Setup progress</h2>

          <ol className="pform-steps">
            {steps.map((s) => (
              <li key={s.n} className={`pform-step${s.done ? ' done' : ''}`}>
                <span className="pform-step-mark" aria-hidden="true">
                  {s.done ? (
                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3"
                         strokeLinecap="round" strokeLinejoin="round"><path d="M4 12l5 5L20 6" /></svg>
                  ) : s.n}
                </span>
                <span className="pform-step-body">
                  <span className="pform-step-label">{s.label}</span>
                  <span className="pform-step-hint">{s.summary || s.hint}</span>
                </span>
              </li>
            ))}
          </ol>

          <div
            className="pform-ring-card"
            role="progressbar"
            aria-label="Required fields completed"
            aria-valuenow={done}
            aria-valuemin={0}
            aria-valuemax={TRACKED_COUNT}
            aria-valuetext={`${done} of ${TRACKED_COUNT} fields complete`}
          >
            <svg className="pform-ring" viewBox="0 0 60 60" aria-hidden="true">
              <circle cx="30" cy="30" r="26" className="pform-ring-track" />
              <circle
                cx="30" cy="30" r="26" className="pform-ring-fill"
                strokeDasharray={`${(pct / 100) * RING} ${RING}`}
              />
            </svg>
            <p className="pform-ring-pc">{pct}% complete</p>
            <p className="pform-ring-note">
              {done === TRACKED_COUNT
                ? 'Everything a funder report needs is recorded.'
                : 'A complete grant links faster to funders and reports.'}
            </p>
          </div>
        </aside>
      </div>
    </div>
  );
}
