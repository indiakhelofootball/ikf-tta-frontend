import React, { useState, useEffect, useCallback } from 'react';
import {
  Typography, Button, Stack, Snackbar, Alert,
  Dialog, DialogTitle, DialogContent, DialogActions,
  TextField, MenuItem, FormControlLabel, Checkbox,
} from '@mui/material';

import { csrAPI } from '../../services/api';
import { getAllPages } from '../../services/allPages';
import '../../styles/csrDesign.css';
import ConfirmDialog from '../common/ConfirmDialog';

const EMPTY = { projectId: '', firstName: '', lastName: '', email: '', password: '' };

const fmtDay = (value) => {
  if (!value) return '—';
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return String(value);
  return d.toLocaleDateString('en-IN', { day: '2-digit', month: 'short', year: 'numeric' });
};

function OnboardModal({ open, projects, defaultProjectId = '', onClose, onSave, saving }) {
  const [form, setForm] = useState(EMPTY);
  const [errors, setErrors] = useState({});

  useEffect(() => {
    if (open) { setForm({ ...EMPTY, projectId: defaultProjectId }); setErrors({}); }
  }, [open, defaultProjectId]);

  const setField = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }));

  const validate = () => {
    const next = {};
    if (!form.projectId) next.projectId = 'Pick a project';
    if (!form.firstName.trim()) next.firstName = 'Required';
    if (!form.email.trim()) next.email = 'Required';
    else if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(form.email.trim())) next.email = 'Enter a valid email';
    if (!form.password || form.password.length < 8) next.password = 'At least 8 characters';
    setErrors(next);
    return Object.keys(next).length === 0;
  };

  const handleSave = () => {
    if (!validate()) return;
    onSave({
      projectId: Number(form.projectId),
      firstName: form.firstName.trim(),
      lastName: form.lastName.trim(),
      email: form.email.trim(),
      password: form.password,
    });
  };

  const noProjects = !projects || projects.length === 0;

  return (
    <Dialog open={open} onClose={onClose} fullWidth maxWidth="sm">
      <DialogTitle>Onboard a Funder</DialogTitle>
      <DialogContent>
        <Stack spacing={2} sx={{ mt: 1 }}>
          <Typography variant="body2" color="text.secondary">
            Creates a read-only client login linked to one project. The funder signs in with
            the password you set here, and can change it with Change password on their portal.
          </Typography>
          <TextField
            label="Project" value={form.projectId} onChange={setField('projectId')}
            select fullWidth error={!!errors.projectId}
            helperText={noProjects ? 'No CSR projects yet — create one first.' : errors.projectId}
            disabled={noProjects}
          >
            {/* 26 Aug review, 04:35: funder prime, project name secondary. */}
            {(projects || []).map((p) => (
              <MenuItem key={p.id} value={p.id}>{p.clientName} — {p.name}</MenuItem>
            ))}
          </TextField>
          <Stack direction={{ xs: 'column', sm: 'row' }} spacing={2}>
            <TextField
              label="First Name" value={form.firstName} onChange={setField('firstName')} fullWidth
              error={!!errors.firstName} helperText={errors.firstName}
            />
            <TextField label="Last Name" value={form.lastName} onChange={setField('lastName')} fullWidth />
          </Stack>
          <TextField
            label="Email" value={form.email} onChange={setField('email')} type="email"
            error={!!errors.email} helperText={errors.email} fullWidth
          />
          <TextField
            label="Initial Password" value={form.password} onChange={setField('password')}
            type="text"
            error={!!errors.password}
            helperText={errors.password || 'Share this with the funder; they can change it with Change password on their portal.'}
            fullWidth
          />
        </Stack>
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose} disabled={saving}>Cancel</Button>
        <Button onClick={handleSave} variant="contained" disabled={saving || noProjects}>
          {saving ? 'Creating…' : 'Create Funder'}
        </Button>
      </DialogActions>
    </Dialog>
  );
}

function ResetPasswordModal({ client, onClose, onSave, saving }) {
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');

  useEffect(() => { if (client) { setPassword(''); setError(''); } }, [client]);

  const handleSave = () => {
    if (password.length < 8) { setError('At least 8 characters'); return; }
    onSave(password);
  };

  return (
    <Dialog open={!!client} onClose={onClose} fullWidth maxWidth="sm">
      <DialogTitle>Reset password</DialogTitle>
      <DialogContent>
        <Stack spacing={2} sx={{ mt: 1 }}>
          <Typography variant="body2" color="text.secondary">
            Sets a new password for {client?.email}. They sign in with this one from now on.
          </Typography>
          <TextField
            label="New Password" value={password} type="text" fullWidth
            onChange={(e) => { setPassword(e.target.value); setError(''); }}
            error={!!error}
            helperText={error || 'Share this with the funder; they can change it with Change password on their portal.'}
          />
        </Stack>
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose} disabled={saving}>Cancel</Button>
        <Button onClick={handleSave} variant="contained" disabled={saving}>
          {saving ? 'Saving…' : 'Reset Password'}
        </Button>
      </DialogActions>
    </Dialog>
  );
}

const fyLabel = (fy) => (fy ? `FY ${fy}` : 'No financial year');

// D-025: staff tick each other year a login may open; nothing is inferred from a
// matching name. Only grants of the login's own funder are offered, as the
// server requires. A grant of another funder linked before that rule stays
// listed, labelled, so it can be seen and unticked.
function YearsModal({ client, projects, onClose, onSave, saving }) {
  const [picked, setPicked] = useState([]);

  useEffect(() => {
    if (client) setPicked((client.extraProjects || []).map((p) => p.id));
  }, [client]);

  const all = projects || [];
  const own = all.find((p) => p.id === client?.projectId);
  const sameFunder = (p) => own?.funderId != null && p.funderId === own.funderId;
  const linkedIds = (client?.extraProjects || []).map((p) => p.id);
  const others = all
    .filter((p) => p.id !== client?.projectId && (sameFunder(p) || linkedIds.includes(p.id)))
    .sort((a, b) => (sameFunder(b) - sameFunder(a))
      || (b.financialYear || '').localeCompare(a.financialYear || '')
      || a.name.localeCompare(b.name));
  const toggle = (id) => setPicked((ids) => (ids.includes(id) ? ids.filter((x) => x !== id) : [...ids, id]));

  return (
    <Dialog open={!!client} onClose={onClose} fullWidth maxWidth="sm">
      <DialogTitle>Other years</DialogTitle>
      <DialogContent>
        <Stack spacing={1.5} sx={{ mt: 1 }}>
          <Typography variant="body2" color="text.secondary">
            {client?.email} signs in to {client?.projectName}. Tick any other grant
            they should also be able to open from the year switcher on their portal.
          </Typography>
          {others.length === 0 ? (
            <Typography variant="body2">There are no other grants of this funder.</Typography>
          ) : others.map((p) => (
            <FormControlLabel
              key={p.id}
              control={<Checkbox checked={picked.includes(p.id)} onChange={() => toggle(p.id)} disabled={saving} />}
              label={(
                <span>
                  {p.clientName} — {p.name} · {fyLabel(p.financialYear)}
                  {!sameFunder(p) && ' (another funder)'}
                  {!sameFunder(p) && (
                    <Typography component="span" variant="body2" color="error" display="block">
                      Linked before only the same funder&rsquo;s grants were allowed. Once unticked
                      and saved, it cannot be ticked again.
                    </Typography>
                  )}
                </span>
              )}
            />
          ))}
        </Stack>
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose} disabled={saving}>Cancel</Button>
        <Button onClick={() => onSave(picked)} variant="contained" disabled={saving}>
          {saving ? 'Saving…' : 'Save'}
        </Button>
      </DialogActions>
    </Dialog>
  );
}

// The full address a funder signs in at. The server sends the path; the site's
// own origin makes it the link to send them.
const portalUrl = (path) => (path ? `${window.location.origin}${path}` : '');

async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    return false;
  }
}

// Shown once, right after onboarding: everything the funder needs, ready to
// paste into a message. The password is not stored anywhere to show later.
function SendDetailsDialog({ details, onClose, notify }) {
  const url = portalUrl(details?.portalPath);
  const text = details
    ? [
      'Your CSR programme portal',
      `Link: ${url}`,
      `Email: ${details.email}`,
      `Password: ${details.password}`,
      'After signing in, you can change the password with Change password at the top of the portal.',
    ].join('\n')
    : '';
  return (
    <Dialog open={!!details} onClose={onClose} fullWidth maxWidth="sm">
      <DialogTitle>Send these to the funder</DialogTitle>
      <DialogContent>
        <Stack spacing={1.5} sx={{ mt: 1 }}>
          <Typography variant="body2" color="text.secondary">
            The password is shown only now. Copy the details and send them to the funder.
          </Typography>
          <TextField label="Portal link" value={url} fullWidth slotProps={{ htmlInput: { readOnly: true } }} />
          <TextField label="Email" value={details?.email || ''} fullWidth slotProps={{ htmlInput: { readOnly: true } }} />
          <TextField label="Password" value={details?.password || ''} fullWidth slotProps={{ htmlInput: { readOnly: true } }} />
        </Stack>
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose}>Done</Button>
        <Button
          variant="contained"
          onClick={async () => {
            const ok = await copyText(text);
            notify(ok ? 'Details copied.' : 'Copy failed. Select the text and copy it.', ok ? 'success' : 'error');
          }}
        >
          Copy all
        </Button>
      </DialogActions>
    </Dialog>
  );
}

// The Funders page lists every login; a grant's Funder tab passes its id and
// gets only the logins that sign in to it, plus a read-only line for each login
// of another grant that has this one ticked as another year.
export function FunderLogins({ projectId = null, onOnboarded }) {
  const scoped = projectId != null;
  const [clients, setClients] = useState([]);
  const [projects, setProjects] = useState([]);
  const [loading, setLoading] = useState(true);
  const [modalOpen, setModalOpen] = useState(false);
  const [saving, setSaving] = useState(false);
  const [toast, setToast] = useState({ open: false, message: '', severity: 'success' });
  const [confirmState, setConfirmState] = useState(null);
  const [resetFor, setResetFor] = useState(null);
  const [yearsFor, setYearsFor] = useState(null);
  const [sendDetails, setSendDetails] = useState(null);

  const notify = (message, severity = 'success') => setToast({ open: true, message, severity });
  const asList = (data) => (Array.isArray(data) ? data : data?.results || []);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [cs, ps] = await Promise.all([csrAPI.clients.list(), getAllPages(csrAPI.projects.getAll)]);
      setClients(asList(cs));
      setProjects(asList(ps));
    } catch (e) {
      notify(e.message || 'Failed to load clients.', 'error');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  const toggleAccess = (c) => {
    const revoking = c.isActive;
    const message = revoking
      ? `Revoke portal access for ${c.email}? They are signed out immediately. Their reports and certificate are kept, and you can restore access later.`
      : `Restore portal access for ${c.email}?`;
    setConfirmState({
      title: revoking ? 'Revoke portal access' : 'Restore portal access',
      message,
      confirmLabel: revoking ? 'Revoke' : 'Restore',
      destructive: revoking,
      onConfirm: async () => {
        setSaving(true);
        try {
          await csrAPI.clients.setAccess(c.id, !c.isActive);
          notify(revoking ? 'Access revoked.' : 'Access restored.');
          load();
        } catch (e) {
          notify(e.message || 'Could not update access.', 'error');
        } finally {
          setSaving(false);
          setConfirmState(null);
        }
      },
    });
  };

  const handleReset = async (password) => {
    setSaving(true);
    try {
      await csrAPI.clients.resetPassword(resetFor.id, password);
      notify(`Password reset for ${resetFor.email}.`);
      setResetFor(null);
    } catch (e) {
      const fieldErr = e?.response?.data?.errors;
      const msg = fieldErr
        ? Object.values(fieldErr).flat().join(' ')
        : (e.message || 'Could not reset the password.');
      notify(msg, 'error');
    } finally {
      setSaving(false);
    }
  };

  const handleYears = async (ids) => {
    setSaving(true);
    try {
      await csrAPI.clients.setYears(yearsFor.id, ids);
      notify(`Years updated for ${yearsFor.email}.`);
      setYearsFor(null);
      load();
    } catch (e) {
      const fieldErr = e?.response?.data?.errors;
      const msg = fieldErr
        ? Object.values(fieldErr).flat().join(' ')
        : (e.message || 'Could not update the years.');
      notify(msg, 'error');
    } finally {
      setSaving(false);
    }
  };

  const handleSave = async (payload) => {
    setSaving(true);
    try {
      const res = await csrAPI.clients.onboard(payload);
      setModalOpen(false);
      setSendDetails({
        email: payload.email, password: payload.password, portalPath: res?.clientUser?.portalPath || '',
      });
      load();
      if (onOnboarded) onOnboarded();
    } catch (e) {
      // Surface field errors from the backend when present.
      const fieldErr = e?.response?.data?.errors;
      const msg = fieldErr
        ? Object.values(fieldErr).flat().join(' ')
        : (e.message || 'Onboarding failed.');
      notify(msg, 'error');
    } finally {
      setSaving(false);
    }
  };

  const shown = scoped ? clients.filter((c) => c.projectId === projectId) : clients;
  const alsoOpen = scoped
    ? clients.filter((c) => c.projectId !== projectId && (c.extraProjects || []).some((p) => p.id === projectId))
    : [];
  const onboardButton = (
    <button type="button" className="newbtn" onClick={() => setModalOpen(true)}>
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5"><path d="M12 5v14M5 12h14" /></svg>
      Onboard Funder
    </button>
  );

  const content = (
    <>
      {scoped ? (
        <Stack
          direction={{ xs: 'column', sm: 'row' }} spacing={1}
          sx={{ mb: 1.5, justifyContent: 'space-between', alignItems: { sm: 'flex-end' } }}
        >
          <div>
            <Typography variant="h6" component="h3">Funder logins</Typography>
            <Typography variant="body2" color="text.secondary">
              The read-only logins that sign in to this grant.
            </Typography>
          </div>
          {onboardButton}
        </Stack>
      ) : (
        <div className="ph">
          <div>
            <h2>Funders</h2>
            <p>
              Each funder gets a read-only login onto one grant. They sign in with the
              password you set, and can change it from their portal.
            </p>
          </div>
          {onboardButton}
        </div>
      )}

      {loading ? (
        <div className="loading"><div className="spin" /></div>
      ) : (
        <div className="twrap">
          {/* Grant sits fourth on purpose: the fourth cell carries the tinted
              identity band, and which grant a funder is tied to IS the record's
              identity here — a funder login exists only against one grant.
              The funder's own name stays prime in .t1, the grant secondary. */}
          <div className="lgrid lgrid--funders lgrid-head">
            {['Onboarded', 'Funder', 'Email', 'Grant', 'Access'].map((h) => <span key={h}>{h}</span>)}
          </div>

          {shown.length === 0 ? (
            scoped ? (
              <div className="empty">
                <h3>No funder login on this grant yet</h3>
                Onboarding a funder creates their portal login and ties it to this grant.
              </div>
            ) : (
              <div className="empty">
                <h3>No funders onboarded yet</h3>
                Onboarding a funder creates their portal login and ties it to one
                grant — they see that grant and nothing else.
              </div>
            )
          ) : shown.map((c) => (
            <div className="lwrap" key={c.id}>
              <div className="lgrid lgrid--funders lrow">
                <span className="fig nowrap">{fmtDay(c.createdAt)}</span>
                <span className="t1">{c.name}</span>
                <span className="t2">{c.email}</span>
                <span className="t2">
                  {c.projectName}
                  {c.portalPath ? (
                    <span className="portal-link">
                      <span className="portal-path">{c.portalPath}</span>
                      <button
                        type="button" className="ghostbtn tight"
                        aria-label={`Copy portal link for ${c.email}`}
                        onClick={async () => {
                          const ok = await copyText(portalUrl(c.portalPath));
                          notify(ok ? 'Link copied.' : 'Copy failed. Select the link and copy it.', ok ? 'success' : 'error');
                        }}
                      >
                        Copy link
                      </button>
                    </span>
                  ) : (
                    <span className="portal-path">
                      {scoped ? 'No portal link. Set it up under Portal branding below.' : 'No portal link. Set it up on the Branding page.'}
                    </span>
                  )}
                  {(c.extraProjects || []).length > 0 && (
                    <span className="portal-path">
                      Also sees: {c.extraProjects.map((p) => `${p.name} (${fyLabel(p.financialYear)})`).join(', ')}
                    </span>
                  )}
                </span>
                <span className="lend">
                  {!c.isActive && <span className="pill wait">Revoked</span>}
                  <button type="button" className="ghostbtn tight" onClick={() => setYearsFor(c)}>
                    Other years
                  </button>
                  <button type="button" className="ghostbtn tight" onClick={() => setResetFor(c)}>
                    Reset password
                  </button>
                  <button type="button" className="ghostbtn tight" onClick={() => toggleAccess(c)}>
                    {c.isActive ? 'Revoke' : 'Restore'}
                  </button>
                </span>
              </div>
            </div>
          ))}

          {!scoped && clients.length > 0 && (
            <div className="tfoot">
              <span className="cnt">
                Showing {clients.length} of {clients.length}
                {' '}{clients.length === 1 ? 'funder' : 'funders'} onboarded in total
              </span>
            </div>
          )}
        </div>
      )}

      {!loading && alsoOpen.length > 0 && (
        <section aria-label="Logins of other grants that also open this one">
          <Typography variant="subtitle2" component="h4" sx={{ mt: 3 }}>
            Also open this grant as another year
          </Typography>
          <Typography variant="body2" color="text.secondary" sx={{ mb: 1 }}>
            These logins sign in to another grant and have this one ticked as another year.
            They are managed on their own grant&rsquo;s Funder tab or on the Funders page.
          </Typography>
          <div className="twrap">
            {alsoOpen.map((c) => (
              <div className="lwrap" key={c.id}>
                <div className="lgrid lgrid--funders lrow">
                  <span className="fig nowrap">{fmtDay(c.createdAt)}</span>
                  <span className="t1">{c.name}</span>
                  <span className="t2">{c.email}</span>
                  <span className="t2">Signs in to {c.projectName}</span>
                  <span className="lend">
                    {!c.isActive && <span className="pill wait">Revoked</span>}
                  </span>
                </div>
              </div>
            ))}
          </div>
        </section>
      )}

      <OnboardModal
        open={modalOpen}
        projects={scoped ? projects.filter((p) => p.id === projectId) : projects}
        defaultProjectId={scoped ? projectId : ''}
        onClose={() => setModalOpen(false)}
        onSave={handleSave}
        saving={saving}
      />

      <SendDetailsDialog details={sendDetails} onClose={() => setSendDetails(null)} notify={notify} />

      <YearsModal
        client={yearsFor}
        projects={projects}
        onClose={() => setYearsFor(null)}
        onSave={handleYears}
        saving={saving}
      />

      <ResetPasswordModal
        client={resetFor}
        onClose={() => setResetFor(null)}
        onSave={handleReset}
        saving={saving}
      />

      <ConfirmDialog
        open={!!confirmState}
        title={confirmState?.title}
        message={confirmState?.message}
        confirmLabel={confirmState?.confirmLabel}
        destructive={confirmState?.destructive !== false}
        busy={saving}
        onConfirm={() => confirmState?.onConfirm()}
        onClose={() => setConfirmState(null)}
      />

      <Snackbar
        open={toast.open}
        autoHideDuration={5000}
        onClose={() => setToast((t) => ({ ...t, open: false }))}
        anchorOrigin={{ vertical: 'bottom', horizontal: 'center' }}
      >
        <Alert severity={toast.severity} onClose={() => setToast((t) => ({ ...t, open: false }))}>
          {toast.message}
        </Alert>
      </Snackbar>
    </>
  );

  return scoped ? content : <div className="csrx csrx-page">{content}</div>;
}

export default function CSRClientsPage() {
  return <FunderLogins />;
}
