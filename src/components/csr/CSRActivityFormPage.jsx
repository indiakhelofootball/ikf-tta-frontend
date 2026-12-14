// CSR activity form — a PAGE, not a dialog. Follows the pattern set by
// CSRProjectFormPage (5666ded): the previous surface was an MUI <Dialog>,
// outside .csrx, so it carried none of the module's tokens.
//
// Fields, validation, the type cascade and payload shape are carried over
// unchanged from CSRActivityModal; the comments explaining WHY a field behaves
// as it does come with them.
import React, { useState, useEffect, useCallback } from 'react';
import { useParams, useNavigate, useSearchParams } from 'react-router-dom';

import { csrAPI } from '../../services/api';
import { getAllPages } from '../../services/allPages';
import ActivityPhotos from './ActivityPhotos';
import CSRCombobox from './CSRCombobox';
import { activityFormFunderLine, defaultStatusFor, localToday } from './activityVisibility';
import useFreshConfigList from './useFreshConfigList';
import ConfigListHelp from './ConfigListHelp';
import { GRANT_TABS, grantTabState } from './grantTabs';
import '../../styles/csrDesign.css';

const STATUS_OPTIONS = ['Planned', 'Completed', 'Cancelled'];

// Who delivered it. Asked for four times on the 26 Aug review -- "either a self
// or a partner, there will be no option". Blank remains selectable because
// activities recorded before this field existed have no answer.
const DELIVERY_MODES = [
  { value: 'Self', label: 'Self — delivered by TTA' },
  { value: 'Partner', label: 'Partner — delivered by a partner' },
];

// The activity type's own name says what kind of activity this is (26 Aug
// review, item N1: every field showed regardless of type, which read as a
// pile of unrelated dropdowns). Keying off the name rather than adding a
// separate "kind" column means no catalog migration is needed.
function kindOfTypeName(name) {
  const n = (name || '').toLowerCase();
  if (n.includes('trial')) return 'trial';
  if (n.includes('workshop')) return 'workshop';
  if (n.includes('training')) return 'training';
  return 'generic';
}

// Which of the five category fields apply to each kind. Delivered By and
// Partner stay on both 'workshop' and 'generic' -- a partner can run either,
// and an activity whose type doesn't match a known keyword shouldn't lose
// the field outright.
const KIND_FIELDS = {
  trial: ['linkedTrialId'],
  workshop: ['workshopId', 'deliveryMode', 'partnerId'],
  // Training carries Self/Partner too. 26 Aug, 15:39-15:47, immediately after
  // listing a training programme's own fields: «उसके बाद जो होगा partner कौन है
  // इसका? self है या कौन है?» — "after that, who is its partner? Is it self or
  // who?" The first cut of this cascade gave the pair to workshop only, which
  // made a partner-delivered training impossible to record at all.
  training: ['trainingProgrammeId', 'deliveryMode', 'partnerId'],
  generic: ['deliveryMode', 'partnerId'],
};
const ALL_KIND_FIELDS = [
  'linkedTrialId', 'workshopId', 'trainingProgrammeId', 'deliveryMode', 'partnerId',
];

const EMPTY = {
  title: '', description: '', activityTypeId: '', startDate: '', endDate: '',
  location: '', status: 'Completed', linkedTrialId: '', trialCityId: '',
  workshopId: '', trainingProgrammeId: '', partnerId: '',
  deliveryMode: '',
  visibleToClient: true,
};

export default function CSRActivityFormPage() {
  const { id } = useParams();
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const isEdit = Boolean(id);

  // The grant this activity belongs to. On create it comes from the URL,
  // because the caller (the grant's Activities tab) is the only place that
  // knows it. On edit it comes from the loaded record instead, once it
  // arrives — the query param may be stale or absent on a bookmarked link,
  // and the record's own projectId is never wrong.
  const projectIdFromQuery = searchParams.get('project');

  const [form, setForm] = useState(EMPTY);
  // On a new activity the status follows the start date until the user picks
  // one. An edit keeps what is stored, so it counts as picked from the start.
  const [statusPicked, setStatusPicked] = useState(isEdit);
  const [errors, setErrors] = useState({});
  const [activity, setActivity] = useState(null);
  const [activityTypes, setActivityTypes] = useState([]);
  const [typesLoaded, setTypesLoaded] = useState(false);
  const [trials, setTrials] = useState([]);
  // D-019: the cities the grant funds; an activity picks one of them.
  const [grantCities, setGrantCities] = useState([]);
  const [grant, setGrant] = useState(null);
  // Partners are the TTA Admin vendor-name entries whose service type is
  // Partner (owner, 10 Oct 2026) — not Vendor-module records. The narrowing is
  // the endpoint's, not this component's.
  const [partners, setPartners] = useState([]);
  const [loading, setLoading] = useState(true);
  const [loadFailed, setLoadFailed] = useState(false);
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState('');

  const projectId = activity?.projectId ?? (projectIdFromQuery ? Number(projectIdFromQuery) : null);

  // The record is loaded here rather than handed down, so the edit route is
  // reachable directly. A form that rendered empty because nothing passed it
  // an activity would silently POST a duplicate on save, so a failed load is
  // a dead end on purpose — same shape as CSRProjectFormPage.
  useEffect(() => {
    if (!isEdit) {
      setActivity(null);
      setForm(EMPTY);
      setStatusPicked(false);
      setErrors({});
      setLoading(false);
      setLoadFailed(false);
      return undefined;
    }
    let cancelled = false;
    setLoading(true);
    setLoadFailed(false);
    csrAPI.activities.getById(id)
      .then((data) => {
        if (cancelled) return;
        setActivity(data);
        setStatusPicked(true);
        setForm({
          title: data.title || '',
          description: data.description || '',
          activityTypeId: data.activityTypeId ?? '',
          // A row created before the third field went carries only `date`;
          // it loads into Start so the operator sees what was recorded.
          startDate: data.startDate || data.date || '',
          endDate: data.endDate || '',
          location: data.location || '',
          status: data.status || 'Planned',
          linkedTrialId: data.linkedTrialId ?? '',
          trialCityId: data.trialCityId ?? '',
          workshopId: data.workshopId ?? '',
          trainingProgrammeId: data.trainingProgrammeId ?? '',
          partnerId: data.partnerId ?? '',
          deliveryMode: data.deliveryMode || '',
          visibleToClient: data.visibleToClient !== false,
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

  useEffect(() => {
    let active = true;
    getAllPages(csrAPI.activityTypes.getAll)
      .then((data) => {
        if (!active) return;
        setActivityTypes(Array.isArray(data) ? data : data?.results || []);
        setTypesLoaded(true);
      })
      .catch(() => { if (active) setActivityTypes([]); });
    return () => { active = false; };
  }, []);

  // The grant's own trials. /api/trials/ is closed to CSR staff (csr grant,
  // not trials), and for admins it listed every trial in TTA.
  useEffect(() => {
    if (!projectId) return undefined;
    let active = true;
    csrAPI.grantTrials(projectId)
      .then((data) => { if (active) setTrials(Array.isArray(data) ? data : data?.results || []); })
      .catch(() => { if (active) setTrials([]); });
    return () => { active = false; };
  }, [projectId]);

  useEffect(() => {
    if (!projectId) return undefined;
    let active = true;
    csrAPI.projects.getById(projectId)
      .then((data) => {
        if (!active) return;
        setGrant(data || null);
        setGrantCities(data?.cities || []);
      })
      .catch(() => {
        if (!active) return;
        setGrant(null);
        setGrantCities([]);
      });
    return () => { active = false; };
  }, [projectId]);

  useEffect(() => {
    let active = true;
    getAllPages(csrAPI.partners.getAll)
      .then((data) => {
        if (!active) return;
        setPartners(Array.isArray(data) ? data : data?.results || []);
      })
      // Still caught: the catalog can be empty, the request can fail, and an
      // empty picker with its own helper text is the honest outcome either
      // way. It must not take the page down.
      .catch(() => { if (active) setPartners([]); });
    return () => { active = false; };
  }, []);

  // D-044: workshops and training programmes are one list, Programmes & Workshops.
  const programmeList = useFreshConfigList('training_programme');
  const workshopList = programmeList;
  const workshops = workshopList.items;
  const programmes = programmeList.items;

  // An activity can hold a partner whose Admin entry has since stopped being a
  // Partner. It stays selectable for that activity, so an edit does not
  // silently clear it.
  const partnerOptions = activity?.partnerId
    && !partners.some((p) => p.id === activity.partnerId)
    ? [...partners, { id: activity.partnerId, name: activity.partnerName || `#${activity.partnerId}` }]
    : partners;

  // D-048: an activity on a restored grant can hold a type Admin has since
  // deleted. It stays the pick, marked, until changed; a new activity never
  // sees it. Before the list arrives only the record's own flag can say so.
  const heldTypeId = activity?.activityTypeId ?? null;
  const holdsRemovedType = heldTypeId !== null
    && Number(form.activityTypeId) === Number(heldTypeId)
    && (typesLoaded || Boolean(activity.activityTypeRemoved))
    && !activityTypes.some((t) => t.id === Number(heldTypeId));
  const typeOptions = holdsRemovedType
    ? [...activityTypes, {
      id: Number(heldTypeId), name: activity.activityTypeName || `#${heldTypeId}`, removed: true,
    }]
    : activityTypes;

  const setField = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }));
  const setValue = (k) => (value) => setForm((f) => ({ ...f, [k]: value }));

  const handleStartDateChange = (e) => {
    const startDate = e.target.value;
    setForm((f) => ({
      ...f,
      startDate,
      status: statusPicked ? f.status : defaultStatusFor(startDate, localToday()),
    }));
  };

  // Self means TTA delivered it, so an earlier partner pick must not ride along
  // on the save; the server accepts Self plus a partner.
  const handleDeliveryModeChange = (e) => {
    const deliveryMode = e.target.value;
    setForm((f) => ({ ...f, deliveryMode, partnerId: deliveryMode === 'Self' ? '' : f.partnerId }));
  };

  const handleStatusChange = (e) => {
    setStatusPicked(true);
    setField('status')(e);
  };

  // Changing the type changes which category fields apply. Clearing the ones
  // that no longer belong (rather than just hiding them) matters because the
  // serializer validates these per-category -- a stale workshop id surviving
  // under a trial would submit clean and come back as a confusing 400.
  const handleTypeChange = (newId) => {
    const newType = typeOptions.find((t) => t.id === Number(newId));
    const keep = new Set(KIND_FIELDS[kindOfTypeName(newType?.name)]);
    setForm((f) => {
      const next = { ...f, activityTypeId: newId };
      ALL_KIND_FIELDS.forEach((k) => { if (!keep.has(k)) next[k] = ''; });
      return next;
    });
  };

  const validate = () => {
    const next = {};
    if (!form.title.trim()) next.title = 'Required';
    if (!form.activityTypeId) next.activityTypeId = 'Pick an activity type';
    // Mirrors the serializer's rule. Caught here too so the user is told
    // before the round trip, not after it.
    if (form.deliveryMode === 'Partner' && !form.partnerId) {
      next.partnerId = 'Name the partner that delivered this, or set delivery to Self.';
    }
    // ISO yyyy-mm-dd strings order the same way the dates do.
    if (form.startDate && form.endDate && form.endDate < form.startDate) {
      next.endDate = 'End date must be on or after the start date.';
    }
    setErrors(next);
    return Object.keys(next).length === 0;
  };

  const leave = useCallback(
    (saved) => {
      if (!projectId) { navigate('/csr/projects'); return; }
      navigate(`/csr/${projectId}`, grantTabState(GRANT_TABS.activities, saved));
    },
    [navigate, projectId],
  );

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!validate()) return;
    const payload = {
      title: form.title.trim(),
      description: form.description.trim(),
      activityTypeId: Number(form.activityTypeId),
      // `date` is deliberately still sent. An activity EDITED after this
      // change would otherwise keep a stale single date the form no longer
      // shows and the user cannot correct — so the start date becomes the
      // authority for both, and the two can never disagree again.
      date: form.startDate || null,
      startDate: form.startDate || null,
      endDate: form.endDate || null,
      location: form.location.trim(),
      status: form.status,
      linkedTrialId: form.linkedTrialId === '' ? null : Number(form.linkedTrialId),
      trialCityId: form.trialCityId === '' ? null : Number(form.trialCityId),
      workshopId: form.workshopId === '' ? null : Number(form.workshopId),
      trainingProgrammeId:
        form.trainingProgrammeId === '' ? null : Number(form.trainingProgrammeId),
      partnerId: form.partnerId === '' ? null : Number(form.partnerId),
      deliveryMode: form.deliveryMode,
      visibleToClient: form.visibleToClient,
    };
    // Sent on edits too: the update is a PUT, and the server requires the grant
    // on every full write, so leaving it out made every edit fail with a 400.
    payload.projectId = projectId;
    setSaving(true);
    setSaveError('');
    try {
      if (isEdit) await csrAPI.activities.update(id, payload);
      else await csrAPI.activities.create(payload);
      leave(isEdit ? 'Activity updated.' : 'Activity logged.');
    } catch (err) {
      // Stay on the page. Navigating away on a failed save is how typed work
      // gets thrown out — the activity is gone and the person has nothing to
      // retry.
      setSaveError(err?.message || 'Could not save this activity. Please try again.');
      const partnerErr = err?.response?.data?.partnerId;
      if (partnerErr) {
        setErrors((prev) => ({
          ...prev, partnerId: Array.isArray(partnerErr) ? partnerErr[0] : String(partnerErr),
        }));
      }
      setSaving(false);
    }
  };

  const noTypes = typeOptions.length === 0;
  const selectedType = typeOptions.find((t) => t.id === Number(form.activityTypeId));
  const kind = kindOfTypeName(selectedType?.name);
  const showField = (name) => KIND_FIELDS[kind].includes(name);
  // A picker on screen whose list has not arrived cannot be trusted to save.
  const listPending = (showField('workshopId') && workshopList.status !== 'ready')
    || (showField('trainingProgrammeId') && programmeList.status !== 'ready');
  // A saved link to a trial outside this grant's list stays visible as itself,
  // so the select does not show "none" while the record still holds it.
  const trialOptions = form.linkedTrialId !== '' && !trials.some((t) => t.id === Number(form.linkedTrialId))
    ? [...trials, { id: Number(form.linkedTrialId) }]
    : trials;
  // Same for a stored city the grant has since dropped.
  const cityOptions = form.trialCityId !== '' && !grantCities.some((c) => c.id === Number(form.trialCityId))
    ? [...grantCities, { id: Number(form.trialCityId), cityName: activity?.trialCityName || `#${form.trialCityId}` }]
    : grantCities;
  // Same for a workshop or training programme Admin has since removed; the
  // activity carries its name, marked "(removed in TTA)".
  const workshopOptions = form.workshopId !== '' && !workshops.some((w) => w.id === Number(form.workshopId))
    ? [...workshops, { id: Number(form.workshopId), name: activity?.workshopName || `#${form.workshopId}` }]
    : workshops;
  const programmeOptions = form.trainingProgrammeId !== ''
    && !programmes.some((t) => t.id === Number(form.trainingProgrammeId))
    ? [...programmes, {
      id: Number(form.trainingProgrammeId),
      name: activity?.trainingProgrammeName || `#${form.trainingProgrammeId}`,
    }]
    : programmes;

  const typeChoices = typeOptions.map((t) => ({
    id: t.id,
    label: t.removed ? `${t.name} (removed in TTA)` : t.name,
    hint: t.isMaster ? 'Master template' : undefined,
  }));
  const cityChoices = cityOptions.map((c) => ({
    id: c.id, label: c.state ? `${c.cityName}, ${c.state}` : c.cityName,
  }));
  const workshopChoices = workshopOptions.map((w) => ({ id: w.id, label: w.name }));
  const programmeChoices = programmeOptions.map((t) => ({ id: t.id, label: t.name }));
  const trialChoices = trialOptions.map((t) => ({
    id: t.id, label: `${t.trialCode ? `${t.trialCode} — ` : ''}${t.trialName || `#${t.id}`}`,
  }));
  const partnerChoices = partnerOptions.map((p) => ({ id: p.id, label: p.name || `#${p.id}` }));

  const grantName = activity?.projectName || grant?.name || '';
  const ttaProject = activity?.ttaProject || grant?.ttaProjectName || '';
  const season = activity?.season || grant?.season || '';
  const contextLine = [
    grantName && `Grant: ${grantName}`,
    ttaProject && `TTA project: ${ttaProject}`,
    season,
  ].filter(Boolean).join(' · ');

  if (loading) {
    return (
      <div className="csrx csrx-page">
        <p className="pform-state">Loading activity…</p>
      </div>
    );
  }

  if (loadFailed) {
    return (
      <div className="csrx csrx-page">
        <div className="pform-state pform-state-bad">
          <h2>Activity not found</h2>
          <p>
            No activity could be loaded for reference {id}. It may have been
            deleted, or you may not have access to it.
          </p>
          <button type="button" className="ghostbtn" onClick={() => leave()}>
            Back
          </button>
        </div>
      </div>
    );
  }

  // An activity with nothing to belong to would post as an orphan — the create
  // route needs ?project=<id>, and a bookmarked create link without one is a
  // dead end rather than a silent write. Edit can never hit this: a loaded
  // record always carries its own projectId.
  if (!isEdit && !projectId) {
    return (
      <div className="csrx csrx-page">
        <div className="pform-state pform-state-bad">
          <h2>No grant selected</h2>
          <p>An activity has to belong to a grant. Open it from the grant's Activities tab.</p>
          <button type="button" className="ghostbtn" onClick={() => navigate('/csr/projects')}>
            Back to projects
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="csrx csrx-page">
      <nav className="pform-crumb" aria-label="Breadcrumb">
        <button type="button" className="pform-back" onClick={() => leave()}>
          {grantName || 'Grant'}
        </button>
        <span aria-hidden="true">/</span>
        <span className="pform-crumb-now">{isEdit ? 'Edit Activity' : 'New Activity'}</span>
      </nav>

      {contextLine && <p className="pform-sub pform-context">{contextLine}</p>}

      <form className="pform" onSubmit={handleSubmit} noValidate>
        <section className="pform-sec pform-sec--grant">
          <h2 className="pform-legend">What happened</h2>
          <p className="pform-sub">The activity's own name, and what kind it is.</p>

          <div className="pform-field">
            <label htmlFor="a-title">Title <span className="pform-req" aria-hidden="true">*</span></label>
            <div className={`pform-input${form.title.trim() ? ' ok' : ''}`}>
              <input
                id="a-title" type="text" value={form.title} onChange={setField('title')}
                aria-invalid={Boolean(errors.title)} aria-describedby="a-title-help"
              />
            </div>
            <p id="a-title-help" className={`pform-help${errors.title ? ' bad' : ''}`}>
              {errors.title || ' '}
            </p>
          </div>

          <div className="pform-field">
            <label htmlFor="a-type">Activity Type <span className="pform-req" aria-hidden="true">*</span></label>
            <CSRCombobox
              id="a-type"
              value={form.activityTypeId}
              options={typeChoices}
              onChange={handleTypeChange}
              placeholder="Search activity types"
              emptyText="No activity type matches."
              disabled={noTypes}
              aria-invalid={Boolean(errors.activityTypeId)}
              aria-describedby="a-type-help"
            />
            <p id="a-type-help" className={`pform-help${errors.activityTypeId ? ' bad' : ''}`}>
              {noTypes
                ? 'No activity types yet. They are added in Admin > CSR > Activity Types, by an admin.'
                : (errors.activityTypeId || ' ')}
            </p>
          </div>
        </section>

        <section className="pform-sec pform-sec--dates">
          <h2 className="pform-legend">Term &amp; status</h2>
          {/* TWO dates, not three. The form used to ask a single "Date" AND a
              start/end pair, and the 26 Aug review caught it: «Activities का एक
              date है। उसके नीचे फिर start date है। दोनों क्या लिख रहे हो?»
              (10:10) — "activity has one date, below it a start date, why are
              you writing both?" — and «I think यहाँ पर कुछ गलती हुआ है» (11:26).
              A single-day activity sets start and leaves end blank; nothing
              needs a third field to say so.

              `date` is no longer collected. It stays on the model for rows that
              already carry one, and every reader already falls through to
              startDate — the project Activities tab sorts by it. */}
          <p className="pform-sub">Leave End blank for a single-day activity.</p>

          <div className="pform-row pform-row3">
            <div className="pform-field">
              <label htmlFor="a-start">Start Date</label>
              <input id="a-start" type="date" value={form.startDate} onChange={handleStartDateChange} />
            </div>
            <div className="pform-field">
              <label htmlFor="a-end">End Date</label>
              <input
                id="a-end" type="date" value={form.endDate} onChange={setField('endDate')}
                aria-invalid={Boolean(errors.endDate)}
                aria-describedby={errors.endDate ? 'a-end-help' : undefined}
              />
              {errors.endDate ? (
                <p id="a-end-help" className="pform-help bad">{errors.endDate}</p>
              ) : null}
            </div>
            <div className="pform-field">
              <label htmlFor="a-status">Status</label>
              <select id="a-status" className="sel" value={form.status} onChange={handleStatusChange}>
                {STATUS_OPTIONS.map((s) => (
                  <option key={s} value={s}>{s}</option>
                ))}
              </select>
            </div>
          </div>

          <div className="pform-field">
            <label htmlFor="a-city">City</label>
            <CSRCombobox
              id="a-city"
              value={form.trialCityId}
              options={cityChoices}
              onChange={setValue('trialCityId')}
              placeholder="Search this grant's cities"
              emptyText="No city matches."
              disabled={cityOptions.length === 0}
              aria-describedby="a-city-help"
            />
            <p id="a-city-help" className="pform-help">
              {cityOptions.length === 0
                ? 'This grant has no cities yet. Pick them on the grant first.'
                : 'One of the cities this grant funds.'}
            </p>
          </div>

          <div className="pform-field">
            <label htmlFor="a-location">Location</label>
            <input id="a-location" type="text" value={form.location} onChange={setField('location')} />
          </div>

          <div className="pform-field">
            <label htmlFor="a-desc">What happened</label>
            <textarea
              id="a-desc" rows={6} value={form.description} onChange={setField('description')}
              aria-describedby="a-desc-help"
            />
            <p id="a-desc-help" className="pform-help">
              The funder reads this. Put each link on its own line and it opens from the portal.
            </p>
          </div>

          <div className="pform-field">
            <label className="chk">
              <input
                type="checkbox" role="switch" checked={form.visibleToClient}
                aria-describedby="a-visible-help"
                onChange={(e) => setForm((f) => ({ ...f, visibleToClient: e.target.checked }))}
              />
              Visible to funder
            </label>
            <p id="a-visible-help" className="pform-help">
              The funder sees this activity, labelled Planned or Completed, unless you switch this off.
            </p>
          </div>
        </section>

        {/* What this activity actually was. Which of these show is driven by
            the activity type selected above (26 Aug review, item N1) -- a
            trial gets the trial link, a workshop gets the catalog entry plus
            who delivered it, a training gets the programme. Showing all four
            regardless of type was the exact complaint. */}
        {(showField('workshopId') || showField('deliveryMode')
          || showField('partnerId') || showField('trainingProgrammeId')
          || showField('linkedTrialId')) && (
          <section className="pform-sec pform-sec--detail">
            <h2 className="pform-legend">Delivery</h2>
            <p className="pform-sub">What this {kind === 'generic' ? 'activity' : kind} was, and who ran it.</p>

            {showField('workshopId') && (
              <div className="pform-field">
                <label htmlFor="a-workshop">Workshop</label>
                <CSRCombobox
                  id="a-workshop"
                  value={form.workshopId}
                  options={workshopChoices}
                  onChange={setValue('workshopId')}
                  placeholder="Search workshops"
                  emptyText="No workshop matches."
                  disabled={workshopList.status !== 'ready' || workshopOptions.length === 0}
                  aria-describedby="a-workshop-help"
                />
                <ConfigListHelp id="a-workshop-help" list={workshopList} noun="workshops">
                  {workshops.length === 0
                    ? 'No workshops yet. They are added in CSR > Programmes & Workshops.'
                    : 'For a workshop activity. Leave blank otherwise.'}
                </ConfigListHelp>
              </div>
            )}

            {showField('trainingProgrammeId') && (
              <div className="pform-field">
                <label htmlFor="a-programme">Training Programme</label>
                <CSRCombobox
                  id="a-programme"
                  value={form.trainingProgrammeId}
                  options={programmeChoices}
                  onChange={setValue('trainingProgrammeId')}
                  placeholder="Search training programmes"
                  emptyText="No training programme matches."
                  disabled={programmeList.status !== 'ready' || programmeOptions.length === 0}
                  aria-describedby="a-programme-help"
                />
                <ConfigListHelp id="a-programme-help" list={programmeList} noun="training programmes">
                  {programmes.length === 0
                    ? 'No training programmes yet. They are added in CSR > Programmes & Workshops.'
                    : 'For a multi-month training. Pair it with the start and end dates above.'}
                </ConfigListHelp>
              </div>
            )}

            {showField('linkedTrialId') && (
              <div className="pform-field">
                <label htmlFor="a-trial">Linked Trial (optional)</label>
                <CSRCombobox
                  id="a-trial"
                  value={form.linkedTrialId}
                  options={trialChoices}
                  onChange={setValue('linkedTrialId')}
                  placeholder="Search this grant's trials"
                  emptyText="No trial matches."
                  aria-describedby="a-trial-help"
                />
                <p id="a-trial-help" className="pform-help">
                  Link an existing trial, if this activity is one.
                </p>
              </div>
            )}

            {(showField('deliveryMode') || showField('partnerId')) && (
              <div className="pform-row">
                {showField('deliveryMode') && (
                  <div className="pform-field">
                    <label htmlFor="a-delivery">Delivered By</label>
                    <select
                      id="a-delivery" className="sel" value={form.deliveryMode}
                      onChange={handleDeliveryModeChange} aria-describedby="a-delivery-help"
                    >
                      <option value="">—</option>
                      {DELIVERY_MODES.map((m) => (
                        <option key={m.value} value={m.value}>{m.label}</option>
                      ))}
                    </select>
                    <p id="a-delivery-help" className="pform-help">
                      Whether TTA ran this itself or a partner did.
                    </p>
                  </div>
                )}

                {showField('partnerId') && (
                  <div className="pform-field">
                    <label htmlFor="a-partner">Partner</label>
                    <CSRCombobox
                      id="a-partner"
                      value={form.partnerId}
                      options={partnerChoices}
                      onChange={setValue('partnerId')}
                      placeholder="Search partners"
                      emptyText="No partner matches."
                      disabled={form.deliveryMode === 'Self'}
                      aria-invalid={Boolean(errors.partnerId)}
                      aria-describedby="a-partner-help"
                    />
                    <p id="a-partner-help" className={`pform-help${errors.partnerId ? ' bad' : ''}`}>
                      {errors.partnerId || (form.deliveryMode === 'Self'
                        ? 'Not needed — this one was delivered by TTA.'
                        : partnerOptions.length === 0
                          ? 'No partners yet. Add one on the CSR Partners page.'
                          : 'Partners added on the CSR Partners page.')}
                    </p>
                  </div>
                )}
              </div>
            )}
          </section>
        )}

        <section className="pform-sec pform-sec--photos" aria-labelledby="a-photos">
          <h2 className="pform-legend" id="a-photos">Photos</h2>
          <p className="pform-sub">The funder's Overview leads with the latest activity photo.</p>
          {isEdit ? <ActivityPhotos activityId={id} /> : (
            <p className="pform-help">Save the activity first, then open it again to add photos.</p>
          )}
        </section>

        {saveError ? <p className="pform-error" role="alert">{saveError}</p> : null}

        <div className="pform-actions">
          <button type="button" className="ghostbtn" onClick={() => leave()} disabled={saving}>
            Cancel
          </button>
          <button type="submit" className="newbtn" disabled={saving || noTypes || listPending}>
            {saving ? 'Saving…' : 'Save'}
          </button>
          <p className="pform-help" aria-live="polite">{activityFormFunderLine(form, localToday(), grant?.showHeldBackToFunder)}</p>
        </div>
      </form>
    </div>
  );
}
