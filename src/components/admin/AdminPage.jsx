// src/components/admin/AdminPage.jsx

import React, { useState, useEffect, useRef } from 'react';
import {
  Box, Container, Typography, Paper, Stack, TextField,
  Button, IconButton, Divider, Tooltip, Alert,
  Chip, FormControlLabel, Switch, CircularProgress,
} from '@mui/material';
import {
  Add as AddIcon,
  Delete as DeleteIcon,
  Edit as EditIcon,
  Check as CheckIcon,
  Close as CloseIcon,
  ExpandMore as ExpandIcon,
  ChevronRight as CollapseIcon,
  Folder as ProjectIcon,
  Store as VendorIcon,
  AccountBalance as BankingIcon,
  LocalShipping as CourierIcon,
  VolunteerActivism as CSRIcon,
} from '@mui/icons-material';
import {
  refreshAllFromAPI,
  addConfigOption,
  editConfigOption,
  deleteConfigOption,
} from '../../utils/adminStorage';
import { configAPI, csrAPI } from '../../services/api';
import ConfirmDialog from '../common/ConfirmDialog';

const fieldSx = {
  '& .MuiOutlinedInput-root': { borderRadius: '12px', fontSize: '0.95rem' },
};

// A row shown before the server has answered. A string, so it can never be
// mistaken for a server id and sent to the delete endpoint.
let localSeq = 0;
const localId = () => {
  localSeq += 1;
  return `local-${Date.now()}-${localSeq}`;
};

const CONFIG_CATEGORIES = {
  projectNames: 'project_name',
  seasons: 'season',
  vendorTypes: 'service_type',
  entityTypes: 'entity_type',
  vendorNames: 'vendor_name',
  bankNames: 'bank_name',
  accountTypes: 'account_type',
  courierItems: 'courier_item',
  partnerCategories: 'partner_category',
  workshopNames: 'workshop_name',
  trainingProgrammes: 'training_programme',
  funderOrganisations: 'csr_funder',
};

const rowsOf = (data) => (Array.isArray(data) ? data : (data?.results || []));

// Every list on this page is read from the server for this view. The shared
// config cache is not used to fill it: before its load lands it holds seeds or
// an empty list, which rendered as made-up options or "No options added yet."
const LIST_FETCHERS = {
  ...Object.fromEntries(Object.entries(CONFIG_CATEGORIES).map(([key, category]) => [
    key,
    () => configAPI.getByCategory(category).then((rows) => (rows || []).map((r) => ({
      id: r.id, name: r.value, comment: r.comment || '',
    }))),
  ])),
  activityTypes: () => csrAPI.activityTypes.getAll()
    .then((data) => rowsOf(data).map((t) => ({ id: t.id, name: t.name }))),
  people: () => csrAPI.people.getAll({ limit: 1000 }).then(rowsOf),
};

const LIST_LOADING = { status: 'loading', items: [] };
const LIST_FAILED = { status: 'error', items: [] };

const initialLists = () => Object.fromEntries(
  Object.keys(LIST_FETCHERS).map((key) => [key, LIST_LOADING]),
);

function ListLoadState({ status, label, onRetry }) {
  if (status === 'loading') {
    return (
      <Stack direction="row" spacing={1} alignItems="center" role="status" sx={{ py: 1.5 }}>
        <CircularProgress size={16} sx={{ color: '#5A6B82' }} />
        <Typography sx={{ fontSize: '0.85rem', color: '#5A6B82' }}>Loading…</Typography>
      </Stack>
    );
  }
  return (
    <Alert
      severity="error"
      sx={{ borderRadius: '12px', alignItems: 'center' }}
      action={(
        <Button color="inherit" size="small" onClick={onRetry} sx={{ textTransform: 'none', fontWeight: 700 }}>
          Retry
        </Button>
      )}
    >
      Could not load {label}. Check your connection and try again.
    </Alert>
  );
}

function OptionPanel({
  title, subtitle, items, onSave, onRename = null, autoCode = false,
  status = 'loaded', onRetry, onDeleteRequest = null, notice = '', onNoticeClose,
}) {
  const list = items;
  const ready = status === 'loaded';
  const [newName, setNewName] = useState('');
  const [editingId, setEditingId] = useState(null);
  const [editName, setEditName] = useState('');
  const [dupeError, setDupeError] = useState('');

  const [query, setQuery] = useState('');

  const needle = query.trim().toLowerCase();
  const shown = needle ? list.filter(item => item.name.toLowerCase().includes(needle)) : list;

  const persist = (action, updated) => {
    onSave(action, updated);
  };

  const isDuplicate = (name, excludeId = null) => {
    const lower = name.toLowerCase().trim();
    return list.some(item => item.name.toLowerCase().trim() === lower && item.id !== excludeId);
  };

  const handleAdd = () => {
    const name = newName.trim();
    if (!name || !ready) return;
    if (isDuplicate(name)) {
      setDupeError(`"${name}" already exists.`);
      return;
    }
    setDupeError('');
    // For project names, set a default code abbreviation (comment) at creation time
    // so it's never blank — this is the same fallback trialCodeGenerator.js already
    // uses today, just persisted up front instead of recomputed every time. Without
    // this, a future rename of this project would have nothing to preserve and the
    // trial-code prefix would drift the moment the name changes.
    const newItem = autoCode
      ? { id: localId(), name, comment: name.substring(0, 3).toUpperCase() }
      : { id: localId(), name };
    persist({ type: 'add', item: newItem }, [...list, newItem]);
    setNewName('');
  };

  const handleDelete = (target) => {
    if (onDeleteRequest) {
      onDeleteRequest(target);
      return;
    }
    persist({ type: 'delete', item: target }, list.filter(item => item.id !== target.id));
  };

  const startEdit = (item) => {
    setEditingId(item.id);
    setEditName(item.name);
    setDupeError('');
  };

  const handleSaveEdit = () => {
    const name = editName.trim();
    if (!name) return;
    if (isDuplicate(name, editingId)) {
      setDupeError(`"${name}" already exists.`);
      return;
    }
    setDupeError('');
    const original = list.find(i => i.id === editingId);
    // For categories with a cascade (project names), route the rename through the
    // backend so every record that copied the old string is updated too.
    if (onRename && original && original.name !== name) {
      onRename(original.name, name);
      setEditingId(null);
      return;
    }
    if (!original || original.name === name) {
      setEditingId(null);
      return;
    }
    const edited = { ...original, name };
    persist({ type: 'edit', item: edited }, list.map(item => (item.id === editingId ? edited : item)));
    setEditingId(null);
  };

  const handleCancelEdit = () => { setEditingId(null); setDupeError(''); };

  return (
    <Paper elevation={0} sx={{ border: '1.5px solid #e8e8e8', borderRadius: '20px', overflow: 'hidden' }}>
      {/* Header */}
      <Box sx={{ px: 3.5, py: 2.5, bgcolor: '#fafafa', borderBottom: '1px solid #e8e8e8' }}>
        <Typography sx={{ fontSize: '1rem', fontWeight: 700, color: '#1d1d1f' }}>{title}</Typography>
        <Typography sx={{ fontSize: '0.82rem', color: '#6e6e73', mt: 0.25 }}>{subtitle}</Typography>
      </Box>

      {/* Current items */}
      <Box sx={{ px: 3.5, pt: 2.5, pb: 1 }}>
        {notice && (
          <Alert severity="error" onClose={onNoticeClose} sx={{ mb: 1.5, borderRadius: '12px' }}>
            {notice}
          </Alert>
        )}
        {ready && list.length > 0 && (
          <TextField
            size="small" fullWidth
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Filter by name"
            sx={{ ...fieldSx, mb: 1.5 }}
            slotProps={{ htmlInput: { 'aria-label': `Filter ${title}` } }}
          />
        )}
        {!ready ? (
          <ListLoadState status={status} label={title} onRetry={onRetry} />
        ) : list.length === 0 ? (
          <Typography sx={{ fontSize: '0.85rem', color: '#5A6B82', py: 1.5 }}>
            No options added yet.
          </Typography>
        ) : shown.length === 0 ? (
          <Typography sx={{ fontSize: '0.85rem', color: '#5A6B82', py: 1.5 }}>
            Nothing matches this filter.
          </Typography>
        ) : (
          <Stack spacing={1.5}>
            {shown.map((item) => (
              <Box key={item.id}>
                {editingId === item.id ? (
                  /* Edit mode */
                  <Box sx={{ display: 'grid', gridTemplateColumns: '1fr auto', gap: 1.5, alignItems: 'flex-start' }}>
                    <TextField
                      size="small" fullWidth
                      value={editName}
                      onChange={(e) => { setEditName(e.target.value); setDupeError(''); }}
                      placeholder="Option name"
                      sx={fieldSx}
                      autoFocus
                      onKeyDown={(e) => { if (e.key === 'Enter') handleSaveEdit(); if (e.key === 'Escape') handleCancelEdit(); }}
                    />
                    <Stack direction="row" spacing={0.5}>
                      <Tooltip title="Save">
                        <IconButton size="small" onClick={handleSaveEdit}
                          sx={{ color: '#22c55e', '&:hover': { bgcolor: '#f0fdf4' } }}>
                          <CheckIcon sx={{ fontSize: 18 }} />
                        </IconButton>
                      </Tooltip>
                      <Tooltip title="Cancel">
                        <IconButton size="small" onClick={handleCancelEdit}
                          sx={{ color: '#5A6B82', '&:hover': { bgcolor: '#f5f5f7' } }}>
                          <CloseIcon sx={{ fontSize: 18 }} />
                        </IconButton>
                      </Tooltip>
                    </Stack>
                  </Box>
                ) : (
                  /* Display mode */
                  <Stack direction="row" alignItems="center" justifyContent="space-between"
                    sx={{ p: 1.5, borderRadius: '12px', border: '1px solid #f0f0f0', bgcolor: '#fff',
                      '&:hover': { borderColor: '#e0e0e0', bgcolor: '#fafafa' }, transition: 'all 0.15s' }}>
                    <Box sx={{ minWidth: 0 }}>
                      <Typography sx={{ fontSize: '0.95rem', fontWeight: 600, color: '#1d1d1f' }}>
                        {item.name}
                      </Typography>
                    </Box>
                    <Stack direction="row" spacing={0.5} sx={{ flexShrink: 0, ml: 1.5 }}>
                      <Tooltip title="Edit">
                        <IconButton size="small" onClick={() => startEdit(item)}
                          sx={{ color: '#64748b', '&:hover': { bgcolor: '#f1f5f9', color: '#4f46e5' } }}>
                          <EditIcon sx={{ fontSize: 16 }} />
                        </IconButton>
                      </Tooltip>
                      <Tooltip title="Delete">
                        <IconButton size="small" onClick={() => handleDelete(item)}
                          sx={{ color: '#5A6B82', '&:hover': { bgcolor: '#fef2f2', color: '#ef4444' } }}>
                          <DeleteIcon sx={{ fontSize: 16 }} />
                        </IconButton>
                      </Tooltip>
                    </Stack>
                  </Stack>
                )}
              </Box>
            ))}
          </Stack>
        )}
      </Box>

      <Divider sx={{ mx: 3.5, my: 2, borderColor: '#f0f0f0' }} />

      {/* Add new */}
      <Box sx={{ px: 3.5, pb: 3 }}>
        <Typography sx={{ fontSize: '0.78rem', fontWeight: 700, color: '#5A6B82', textTransform: 'uppercase', letterSpacing: '0.06em', mb: 1.5 }}>
          Add New
        </Typography>
        {dupeError && (
          <Alert severity="warning" sx={{ mb: 1.5, borderRadius: '12px', py: 0 }}>
            {dupeError}
          </Alert>
        )}
        <Box sx={{ display: 'grid', gridTemplateColumns: '1fr auto', gap: 1.5, alignItems: 'flex-start' }}>
          <TextField
            size="small" fullWidth
            value={newName}
            onChange={(e) => { setNewName(e.target.value); setDupeError(''); }}
            placeholder="Option name"
            sx={fieldSx}
            onKeyDown={(e) => { if (e.key === 'Enter') handleAdd(); }}
          />
          <Button
            variant="contained"
            onClick={handleAdd}
            disabled={!newName.trim() || !ready}
            startIcon={<AddIcon sx={{ fontSize: '0.95rem' }} />}
            sx={{
              bgcolor: '#6366f1', color: '#fff', borderRadius: '12px',
              textTransform: 'none', fontWeight: 700, boxShadow: 'none', whiteSpace: 'nowrap',
              '&:hover': { bgcolor: '#4f46e5', boxShadow: 'none' },
              '&.Mui-disabled': { bgcolor: '#e0e0e0', color: '#9e9e9e' },
            }}
          >
            Add
          </Button>
        </Box>
      </Box>
    </Paper>
  );
}

/* ── Vendor Name Panel (pure decoupled name list) ── */
function VendorNamePanel({ items, onSave, onUpdate, status = 'loaded', onRetry }) {
  const list = items;
  const ready = status === 'loaded';
  const [newName, setNewName] = useState('');
  const [editingId, setEditingId] = useState(null);
  const [editName, setEditName] = useState('');
  const [dupeError, setDupeError] = useState('');
  const [query, setQuery] = useState('');

  const needle = query.trim().toLowerCase();
  const shown = needle
    ? list.filter(item => item.name.toLowerCase().includes(needle))
    : list;

  const persist = (action, updated) => { onSave(action, updated); };

  const isDuplicate = (name, excludeId = null) => {
    const lower = name.toLowerCase().trim();
    return list.some(item =>
      item.name.toLowerCase().trim() === lower &&
      item.id !== excludeId
    );
  };

  const handleAdd = () => {
    const name = newName.trim();
    if (!name || !ready) return;
    if (isDuplicate(name)) {
      setDupeError(`"${name}" already exists.`);
      return;
    }
    setDupeError('');
    const newItem = { id: localId(), name };
    persist({ type: 'add', item: newItem }, [...list, newItem]);
    setNewName('');
  };

  const handleDelete = (target) => persist(
    { type: 'delete', item: target },
    list.filter(item => item.id !== target.id),
  );

  const startEdit = (item) => {
    setEditingId(item.id); setEditName(item.name);
    setDupeError('');
  };

  const handleSaveEdit = () => {
    const name = editName.trim();
    if (!name) return;
    if (isDuplicate(name, editingId)) {
      setDupeError(`"${name}" already exists.`);
      return;
    }
    setDupeError('');
    // A saved row is updated in place by its id so FK references (e.g. CSR partners)
    // follow the rename instead of creating a duplicate row.
    const original = list.find(item => item.id === editingId);
    if (onUpdate && original && typeof original.id === 'number') {
      onUpdate(original, { name });
      setEditingId(null);
      return;
    }
    if (!original) {
      setEditingId(null);
      return;
    }
    const edited = { ...original, name };
    persist({ type: 'edit', item: edited }, list.map(item => (item.id === editingId ? edited : item)));
    setEditingId(null);
  };

  const handleCancelEdit = () => { setEditingId(null); setDupeError(''); };

  return (
    <Paper elevation={0} sx={{ border: '1.5px solid #e8e8e8', borderRadius: '20px', overflow: 'hidden' }}>
      {/* Header */}
      <Box sx={{ px: 3.5, py: 2.5, bgcolor: '#fafafa', borderBottom: '1px solid #e8e8e8' }}>
        <Typography sx={{ fontSize: '1rem', fontWeight: 700, color: '#1d1d1f' }}>Vendor Names</Typography>
        <Typography sx={{ fontSize: '0.82rem', color: '#6e6e73', mt: 0.25 }}>
          Pre-approved vendor names. Service types and entity type are chosen on each vendor record.
          To use a vendor as a CSR partner, add it on the CSR Partners page.
        </Typography>
      </Box>

      {/* Current items */}
      <Box sx={{ px: 3.5, pt: 2.5, pb: 1 }}>
        {ready && list.length > 0 && (
          <TextField
            size="small" fullWidth
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Filter by name"
            sx={{ ...fieldSx, mb: 1.5 }}
            slotProps={{ htmlInput: { 'aria-label': 'Filter vendor names' } }}
          />
        )}
        {!ready ? (
          <ListLoadState status={status} label="Vendor Names" onRetry={onRetry} />
        ) : list.length === 0 ? (
          <Typography sx={{ fontSize: '0.85rem', color: '#5A6B82', py: 1.5 }}>No vendor names added yet.</Typography>
        ) : shown.length === 0 ? (
          <Typography sx={{ fontSize: '0.85rem', color: '#5A6B82', py: 1.5 }}>Nothing matches this filter.</Typography>
        ) : (
          <Stack spacing={1.5}>
            {shown.map((item) => (
              <Box key={item.id}>
                {editingId === item.id ? (
                  /* Edit mode */
                  <Box sx={{ display: 'grid', gridTemplateColumns: '1fr auto', gap: 1.5, alignItems: 'flex-start' }}>
                    <TextField size="small" fullWidth value={editName}
                      onChange={(e) => { setEditName(e.target.value); setDupeError(''); }}
                      placeholder="Vendor name" sx={fieldSx} autoFocus
                      onKeyDown={(e) => { if (e.key === 'Enter') handleSaveEdit(); if (e.key === 'Escape') handleCancelEdit(); }} />
                    <Stack direction="row" spacing={0.5}>
                      <Tooltip title="Save">
                        <IconButton size="small" onClick={handleSaveEdit}
                          sx={{ color: '#22c55e', '&:hover': { bgcolor: '#f0fdf4' } }}>
                          <CheckIcon sx={{ fontSize: 18 }} />
                        </IconButton>
                      </Tooltip>
                      <Tooltip title="Cancel">
                        <IconButton size="small" onClick={handleCancelEdit}
                          sx={{ color: '#5A6B82', '&:hover': { bgcolor: '#f5f5f7' } }}>
                          <CloseIcon sx={{ fontSize: 18 }} />
                        </IconButton>
                      </Tooltip>
                    </Stack>
                  </Box>
                ) : (
                  /* Display mode */
                  <Stack direction="row" alignItems="center" justifyContent="space-between"
                    sx={{ p: 1.5, borderRadius: '12px', border: '1px solid #f0f0f0', bgcolor: '#fff',
                      '&:hover': { borderColor: '#e0e0e0', bgcolor: '#fafafa' }, transition: 'all 0.15s' }}>
                    <Box sx={{ minWidth: 0 }}>
                      <Typography sx={{ fontSize: '0.95rem', fontWeight: 600, color: '#1d1d1f' }}>
                        {item.name}
                      </Typography>
                    </Box>
                    <Stack direction="row" spacing={0.5} sx={{ flexShrink: 0, ml: 1.5 }}>
                      <Tooltip title="Edit">
                        <IconButton size="small" onClick={() => startEdit(item)}
                          sx={{ color: '#64748b', '&:hover': { bgcolor: '#f1f5f9', color: '#4f46e5' } }}>
                          <EditIcon sx={{ fontSize: 16 }} />
                        </IconButton>
                      </Tooltip>
                      <Tooltip title="Delete">
                        <IconButton size="small" onClick={() => handleDelete(item)}
                          sx={{ color: '#5A6B82', '&:hover': { bgcolor: '#fef2f2', color: '#ef4444' } }}>
                          <DeleteIcon sx={{ fontSize: 16 }} />
                        </IconButton>
                      </Tooltip>
                    </Stack>
                  </Stack>
                )}
              </Box>
            ))}
          </Stack>
        )}
      </Box>

      <Divider sx={{ mx: 3.5, my: 2, borderColor: '#f0f0f0' }} />

      {/* Add new */}
      <Box sx={{ px: 3.5, pb: 3 }}>
        <Typography sx={{ fontSize: '0.78rem', fontWeight: 700, color: '#5A6B82', textTransform: 'uppercase', letterSpacing: '0.06em', mb: 1.5 }}>
          Add New Vendor Name
        </Typography>
        {dupeError && (
          <Alert severity="warning" sx={{ mb: 1.5, borderRadius: '12px', py: 0 }}>{dupeError}</Alert>
        )}
        <Box sx={{ display: 'grid', gridTemplateColumns: '1fr auto', gap: 1.5, alignItems: 'flex-start' }}>
          <TextField size="small" fullWidth value={newName}
            onChange={(e) => { setNewName(e.target.value); setDupeError(''); }}
            placeholder="Vendor name" sx={fieldSx}
            onKeyDown={(e) => { if (e.key === 'Enter') handleAdd(); }} />
          <Button variant="contained" onClick={handleAdd} disabled={!newName.trim() || !ready}
            startIcon={<AddIcon sx={{ fontSize: '0.95rem' }} />}
            sx={{
              bgcolor: '#6366f1', color: '#fff', borderRadius: '12px',
              textTransform: 'none', fontWeight: 700, boxShadow: 'none', whiteSpace: 'nowrap',
              '&:hover': { bgcolor: '#4f46e5', boxShadow: 'none' },
              '&.Mui-disabled': { bgcolor: '#e0e0e0', color: '#9e9e9e' },
            }}>
            Add
          </Button>
        </Box>
      </Box>
    </Paper>
  );
}

/* ── CSR Contacts Panel (people named as contacts on CSR grants) ── */
const PERSON_FIELDS = [
  { key: 'name', label: 'Name', required: true },
  { key: 'designation', label: 'Designation' },
  { key: 'email', label: 'Email' },
  { key: 'phone', label: 'Phone' },
];
const EMPTY_PERSON = { name: '', designation: '', email: '', phone: '' };

const trimPerson = (p) => ({
  name: (p.name || '').trim(),
  designation: (p.designation || '').trim(),
  email: (p.email || '').trim(),
  phone: (p.phone || '').trim(),
});

function PersonFields({ value, onChange, idPrefix, autoFocus = false, onEnter }) {
  return (
    <Box sx={{ display: 'grid', gridTemplateColumns: { xs: '1fr', sm: '1fr 1fr' }, gap: 1.5 }}>
      {PERSON_FIELDS.map((f, i) => (
        <TextField
          key={f.key}
          size="small" fullWidth
          value={value[f.key]}
          onChange={(e) => onChange({ ...value, [f.key]: e.target.value })}
          placeholder={f.required ? `${f.label} (required)` : f.label}
          sx={fieldSx}
          autoFocus={autoFocus && i === 0}
          onKeyDown={(e) => { if (e.key === 'Enter' && onEnter) onEnter(); }}
          slotProps={{ htmlInput: { 'aria-label': `${idPrefix} ${f.label.toLowerCase()}` } }}
        />
      ))}
    </Box>
  );
}

function ContactsPanel({ items, onAdd, onUpdate, onDelete, status = 'loaded', onRetry }) {
  const ready = status === 'loaded';
  const [draft, setDraft] = useState(EMPTY_PERSON);
  const [editingId, setEditingId] = useState(null);
  const [edit, setEdit] = useState({ ...EMPTY_PERSON, isActive: true });
  const [dupeError, setDupeError] = useState('');
  const [busy, setBusy] = useState(false);
  const [query, setQuery] = useState('');

  const needle = query.trim().toLowerCase();
  const shown = needle
    ? items.filter((p) => [p.name, p.designation, p.email, p.phone]
      .some((v) => (v || '').toLowerCase().includes(needle)))
    : items;

  // Stored once: a second person with the same email is the same person typed
  // twice. The server refuses it too; this says so before the round trip.
  const emailTaken = (email, excludeId = null) => {
    const lower = email.toLowerCase();
    return Boolean(lower) && items.some(
      (p) => (p.email || '').trim().toLowerCase() === lower && p.id !== excludeId,
    );
  };

  const handleAdd = async () => {
    const person = trimPerson(draft);
    if (!person.name || busy || !ready) return;
    if (emailTaken(person.email)) {
      setDupeError(`A person with the email "${person.email}" is already on the list.`);
      return;
    }
    setDupeError('');
    setBusy(true);
    try {
      await onAdd(person);
      setDraft(EMPTY_PERSON);
    } catch (err) {
      // Kept as typed, so a refused add can be corrected rather than retyped.
    } finally {
      setBusy(false);
    }
  };

  const startEdit = (item) => {
    setEditingId(item.id);
    setEdit({ ...EMPTY_PERSON, ...trimPerson(item), isActive: item.isActive !== false });
    setDupeError('');
  };

  const handleCancelEdit = () => { setEditingId(null); setDupeError(''); };

  const handleSaveEdit = async () => {
    const person = trimPerson(edit);
    if (!person.name || busy) return;
    if (emailTaken(person.email, editingId)) {
      setDupeError(`A person with the email "${person.email}" is already on the list.`);
      return;
    }
    setDupeError('');
    setBusy(true);
    try {
      await onUpdate(editingId, { ...person, isActive: edit.isActive });
      setEditingId(null);
    } catch (err) {
      // Stays open with the edit as typed.
    } finally {
      setBusy(false);
    }
  };

  const details = (p) => [p.designation, p.email, p.phone].filter(Boolean).join(' · ');

  return (
    <Paper elevation={0} sx={{ border: '1.5px solid #e8e8e8', borderRadius: '20px', overflow: 'hidden' }}>
      <Box sx={{ px: 3.5, py: 2.5, bgcolor: '#fafafa', borderBottom: '1px solid #e8e8e8' }}>
        <Typography sx={{ fontSize: '1rem', fontWeight: 700, color: '#1d1d1f' }}>Contacts</Typography>
        <Typography sx={{ fontSize: '0.82rem', color: '#6e6e73', mt: 0.25 }}>
          People CSR grants name as contacts (IKF, funder and partner representatives). Picked on each grant&apos;s Contacts tab. Editing a person here updates every grant.
        </Typography>
      </Box>

      <Box sx={{ px: 3.5, pt: 2.5, pb: 1 }}>
        {ready && items.length > 0 && (
          <TextField
            size="small" fullWidth
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Filter by name, designation, email or phone"
            sx={{ ...fieldSx, mb: 1.5 }}
            slotProps={{ htmlInput: { 'aria-label': 'Filter contacts' } }}
          />
        )}
        {dupeError && editingId !== null && (
          <Alert severity="warning" sx={{ mb: 1.5, borderRadius: '12px', py: 0 }}>{dupeError}</Alert>
        )}
        {!ready ? (
          <ListLoadState status={status} label="Contacts" onRetry={onRetry} />
        ) : items.length === 0 ? (
          <Typography sx={{ fontSize: '0.85rem', color: '#5A6B82', py: 1.5 }}>No people added yet.</Typography>
        ) : shown.length === 0 ? (
          <Typography sx={{ fontSize: '0.85rem', color: '#5A6B82', py: 1.5 }}>Nothing matches this filter.</Typography>
        ) : (
          <Stack spacing={1.5}>
            {shown.map((item) => (
              <Box key={item.id}>
                {editingId === item.id ? (
                  <Box sx={{ display: 'flex', flexDirection: 'column', gap: 1.5, p: 2, border: '1px solid #e0e0e0', borderRadius: '12px', bgcolor: '#fafafa' }}>
                    <PersonFields
                      value={edit}
                      onChange={(v) => { setEdit(v); setDupeError(''); }}
                      idPrefix="Edit"
                      autoFocus
                      onEnter={handleSaveEdit}
                    />
                    <Stack direction="row" alignItems="center" justifyContent="space-between" sx={{ flexWrap: 'wrap', gap: 1 }}>
                      <FormControlLabel
                        control={(
                          <Switch
                            size="small"
                            checked={edit.isActive}
                            onChange={(e) => setEdit({ ...edit, isActive: e.target.checked })}
                          />
                        )}
                        label="Active (offered on grants)"
                        slotProps={{ typography: { sx: { fontSize: '0.85rem', color: '#475569' } } }}
                      />
                      <Stack direction="row" spacing={0.5}>
                        <Tooltip title="Save">
                          <IconButton size="small" onClick={handleSaveEdit} aria-label="Save" disabled={busy}
                            sx={{ color: '#22c55e', '&:hover': { bgcolor: '#f0fdf4' } }}>
                            <CheckIcon sx={{ fontSize: 18 }} />
                          </IconButton>
                        </Tooltip>
                        <Tooltip title="Cancel">
                          <IconButton size="small" onClick={handleCancelEdit} aria-label="Cancel"
                            sx={{ color: '#5A6B82', '&:hover': { bgcolor: '#f5f5f7' } }}>
                            <CloseIcon sx={{ fontSize: 18 }} />
                          </IconButton>
                        </Tooltip>
                      </Stack>
                    </Stack>
                  </Box>
                ) : (
                  <Stack direction="row" alignItems="center" justifyContent="space-between"
                    sx={{ p: 1.5, borderRadius: '12px', border: '1px solid #f0f0f0', bgcolor: '#fff',
                      '&:hover': { borderColor: '#e0e0e0', bgcolor: '#fafafa' }, transition: 'all 0.15s' }}>
                    <Box sx={{ minWidth: 0 }}>
                      <Stack direction="row" spacing={0.75} alignItems="center" sx={{ flexWrap: 'wrap' }}>
                        <Typography sx={{ fontSize: '0.95rem', fontWeight: 600, color: '#1d1d1f' }}>
                          {item.name}
                        </Typography>
                        {item.isActive === false && (
                          <Chip label="Inactive" size="small"
                            sx={{ fontSize: '0.68rem', height: 22, bgcolor: '#f1f5f9', color: '#5A6B82' }} />
                        )}
                      </Stack>
                      {details(item) && (
                        <Typography sx={{ fontSize: '0.82rem', color: '#5A6B82', mt: 0.25, overflowWrap: 'anywhere' }}>
                          {details(item)}
                        </Typography>
                      )}
                    </Box>
                    <Stack direction="row" spacing={0.5} sx={{ flexShrink: 0, ml: 1.5 }}>
                      <Tooltip title="Edit">
                        <IconButton size="small" onClick={() => startEdit(item)} aria-label={`Edit ${item.name}`}
                          sx={{ color: '#64748b', '&:hover': { bgcolor: '#f1f5f9', color: '#4f46e5' } }}>
                          <EditIcon sx={{ fontSize: 16 }} />
                        </IconButton>
                      </Tooltip>
                      <Tooltip title="Delete">
                        <IconButton size="small" onClick={() => onDelete(item)} aria-label={`Delete ${item.name}`}
                          sx={{ color: '#5A6B82', '&:hover': { bgcolor: '#fef2f2', color: '#ef4444' } }}>
                          <DeleteIcon sx={{ fontSize: 16 }} />
                        </IconButton>
                      </Tooltip>
                    </Stack>
                  </Stack>
                )}
              </Box>
            ))}
          </Stack>
        )}
      </Box>

      <Divider sx={{ mx: 3.5, my: 2, borderColor: '#f0f0f0' }} />

      <Box sx={{ px: 3.5, pb: 3 }}>
        <Typography sx={{ fontSize: '0.78rem', fontWeight: 700, color: '#5A6B82', textTransform: 'uppercase', letterSpacing: '0.06em', mb: 1.5 }}>
          Add New Person
        </Typography>
        {dupeError && editingId === null && (
          <Alert severity="warning" sx={{ mb: 1.5, borderRadius: '12px', py: 0 }}>{dupeError}</Alert>
        )}
        <PersonFields
          value={draft}
          onChange={(v) => { setDraft(v); setDupeError(''); }}
          idPrefix="New person"
          onEnter={handleAdd}
        />
        <Box sx={{ display: 'flex', justifyContent: 'flex-end', mt: 1.5 }}>
          <Button variant="contained" onClick={handleAdd} disabled={!draft.name.trim() || busy || !ready}
            startIcon={<AddIcon sx={{ fontSize: '0.95rem' }} />}
            sx={{
              bgcolor: '#6366f1', color: '#fff', borderRadius: '12px',
              textTransform: 'none', fontWeight: 700, boxShadow: 'none', whiteSpace: 'nowrap',
              '&:hover': { bgcolor: '#4f46e5', boxShadow: 'none' },
              '&.Mui-disabled': { bgcolor: '#e0e0e0', color: '#9e9e9e' },
            }}>
            Add
          </Button>
        </Box>
      </Box>
    </Paper>
  );
}

/* ── Collapsible section group ── */
function SectionGroup({ icon, label, color, defaultOpen, children }) {
  const [open, setOpen] = useState(defaultOpen ?? true);

  return (
    <Box>
      <Box
        onClick={() => setOpen(!open)}
        sx={{
          display: 'flex', alignItems: 'center', gap: 1.5,
          cursor: 'pointer', userSelect: 'none',
          px: 2, py: 1.5, mb: open ? 2 : 0,
          borderRadius: '14px',
          bgcolor: open ? `${color}08` : 'transparent',
          border: open ? `1.5px solid ${color}30` : '1.5px solid transparent',
          '&:hover': { bgcolor: `${color}10` },
          transition: 'all 0.2s',
        }}
      >
        {open
          ? <ExpandIcon sx={{ fontSize: 22, color }} />
          : <CollapseIcon sx={{ fontSize: 22, color }} />
        }
        <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
          {icon}
          <Typography sx={{ fontSize: '1.1rem', fontWeight: 700, color: '#1d1d1f' }}>
            {label}
          </Typography>
        </Box>
      </Box>
      {open && (
        <Stack spacing={2.5} sx={{ pl: { xs: 0, sm: 2 }, mb: 3 }}>
          {children}
        </Stack>
      )}
    </Box>
  );
}

export default function AdminPage() {
  const [lists, setLists] = useState(initialLists);
  const [saveError, setSaveError] = useState('');
  const [renameInfo, setRenameInfo] = useState('');
  const [typeToDelete, setTypeToDelete] = useState(null);
  const [deletingType, setDeletingType] = useState(false);
  const [typeNotice, setTypeNotice] = useState('');

  // Only the latest load or action on a list may set it, so an earlier
  // answer cannot briefly undo a later one still in flight.
  const actionSeq = useRef({});
  const claim = (key) => {
    const seq = (actionSeq.current[key] || 0) + 1;
    actionSeq.current[key] = seq;
    return () => actionSeq.current[key] === seq;
  };

  const showRows = (key, items) => setLists((prev) => ({ ...prev, [key]: { status: 'loaded', items } }));

  // quiet keeps the rows on screen while a reload after a write is in flight;
  // a first load and a Retry show the loading state instead.
  const loadList = (key, { quiet = false } = {}) => {
    const isLatest = claim(key);
    if (!quiet) setLists((prev) => ({ ...prev, [key]: LIST_LOADING }));
    return Promise.resolve()
      .then(LIST_FETCHERS[key])
      .then(
        (items) => { if (isLatest()) showRows(key, items); },
        () => { if (isLatest()) setLists((prev) => ({ ...prev, [key]: LIST_FAILED })); },
      );
  };

  const listProps = (key) => ({
    items: lists[key].items,
    status: lists[key].status,
    onRetry: () => { loadList(key); },
  });

  // Sends just the row the admin added, edited or deleted, then shows the
  // server's rows for that category. On failure the page goes back to the
  // server's list and says what happened.
  const handleSave = (cacheKey) => (action, optimistic) => {
    showRows(cacheKey, optimistic);
    setSaveError('');
    const isLatest = claim(cacheKey);
    const write = {
      add: addConfigOption,
      edit: editConfigOption,
      delete: deleteConfigOption,
    }[action.type];
    write(cacheKey, action.item)
      .then((serverRows) => { if (isLatest()) showRows(cacheKey, serverRows); })
      .catch((err) => {
        setSaveError(err && err.stage === 'reload'
          ? 'Saved, but the updated list could not be loaded. Reload the page to see it.'
          : 'Failed to save — the change was not saved. Check your connection and try again.');
        if (isLatest()) loadList(cacheKey, { quiet: true });
      });
  };

  // Rename a project name through the backend so it cascades to every record that
  // copied the old string (trials, trial cities, work orders).
  const handleProjectRename = async (oldName, newName) => {
    setSaveError(''); setRenameInfo('');
    try {
      const res = await configAPI.rename('project_name', oldName, newName);
      const c = (res && res.cascade) || {};
      // Lead with what actually matters (trials) and only mention city/WO records
      // when something was really touched — most renames legitimately update 0 of
      // those, and reporting "0 city records, 0 work orders" every time read as if
      // the rename had partially failed.
      const parts = [`${c.trials || 0} trial(s)`];
      if (c.trialCities) parts.push(`${c.trialCities} city record(s)`);
      if (c.workOrders) parts.push(`${c.workOrders} work order(s)`);
      setRenameInfo(`Renamed "${oldName}" to "${newName}". Updated ${parts.join(', ')}.`);
      await refreshAllFromAPI();
      loadList('projectNames', { quiet: true });
    } catch (err) {
      setSaveError(err?.message || `Could not rename "${oldName}". It may already exist.`);
      loadList('projectNames', { quiet: true });   // discard the optimistic edit
    }
  };

  // Rename a service type / entity type through the backend so existing vendors
  // that stored the old string follow the rename (fixes 'volunteer -> scout not
  // reflecting in vendors'). category: 'service_type' | 'entity_type'; refresh
  // rebuilds the local caches from the API afterward.
  const handleVendorTagRename = (category, key) => async (oldName, newName) => {
    setSaveError(''); setRenameInfo('');
    try {
      const res = await configAPI.rename(category, oldName, newName);
      const c = (res && res.cascade) || {};
      const noun = {
        service_type: 'service type',
        entity_type: 'entity type',
        partner_category: 'partner category',
      }[category] || category;
      const parts = [`${c.vendors || 0} vendor(s)`];
      if (c.workOrders) parts.push(`${c.workOrders} work order(s)`);
      setRenameInfo(`Renamed ${noun} "${oldName}" to "${newName}". Updated ${parts.join(', ')}.`);
      await refreshAllFromAPI();
      loadList(key, { quiet: true });
    } catch (err) {
      setSaveError(err?.message || `Could not rename "${oldName}". It may already exist.`);
      loadList(key, { quiet: true });   // discard the optimistic edit
    }
  };

  // Rename a catalog that CSR references by ForeignKey. Nothing copied the old
  // string, so there is no cascade to report — but the rename still has to go
  // through the backend rather than the ordinary save path, which would remove
  // the old row and add a new one and leave every CSRActivity pointing at the
  // row it just replaced.
  const handleCatalogRename = (
    category, noun, key, holder = 'CSR activity',
  ) => async (oldName, newName) => {
    setSaveError(''); setRenameInfo('');
    try {
      await configAPI.rename(category, oldName, newName);
      setRenameInfo(`Renamed ${noun} "${oldName}" to "${newName}". Every ${holder} using it follows automatically.`);
      await refreshAllFromAPI();
      loadList(key, { quiet: true });
    } catch (err) {
      setSaveError(err?.message || `Could not rename "${oldName}". It may already exist.`);
      loadList(key, { quiet: true });   // discard the optimistic edit
    }
  };

  // A saved vendor name is edited in place by id so FK references (e.g. CSR partners)
  // follow the rename instead of creating a second row.
  const handleVendorNameUpdate = async (item, { name }) => {
    setSaveError(''); setRenameInfo('');
    try {
      await configAPI.update(item.id, {
        category: 'vendor_name', value: name, isActive: true,
      });
      await refreshAllFromAPI();
      loadList('vendorNames', { quiet: true });
    } catch (err) {
      setSaveError(err?.message || `Could not save "${name}".`);
      loadList('vendorNames', { quiet: true });
    }
  };

  // Activity types are a CSR table, not a config category, so they load and save
  // through the CSR API. D-037: they are added, edited and deleted here only.
  const handleActivityTypeSave = (action, optimistic) => {
    showRows('activityTypes', optimistic);
    setSaveError('');
    const { item } = action;
    const write = {
      add: () => csrAPI.activityTypes.create({ name: item.name }),
      edit: () => csrAPI.activityTypes.update(item.id, { name: item.name }),
    }[action.type];
    write()
      .catch((err) => {
        const detail = err?.response?.data?.detail || err?.message;
        setSaveError(detail || 'Failed to save the activity type. Try again.');
      })
      .finally(() => { loadList('activityTypes', { quiet: true }); });
  };

  // Deleting is never optimistic: the row stays until the server has removed
  // it, and a type activities still use is refused by the server with a count.
  const handleActivityTypeDelete = async () => {
    const target = typeToDelete;
    setDeletingType(true);
    setTypeNotice('');
    try {
      await csrAPI.activityTypes.delete(target.id);
    } catch (err) {
      setTypeNotice(err?.response?.data?.detail || err?.message
        || `Could not delete "${target.name}". Try again.`);
    } finally {
      setDeletingType(false);
      setTypeToDelete(null);
      loadList('activityTypes', { quiet: true });
    }
  };

  // D-037: CSR contact people, stored once and picked on each grant. A CSR
  // table, written through the CSR people API. Every write reloads the list
  // from the server, and a refusal (a person still named on a grant) is shown.
  const writePerson = (write, fallback) => {
    setSaveError('');
    return Promise.resolve()
      .then(write)
      .catch((err) => {
        setSaveError(err?.response?.data?.detail || err?.message || fallback);
        throw err;
      })
      .finally(() => { loadList('people', { quiet: true }); });
  };

  const handlePersonAdd = (person) => writePerson(
    () => csrAPI.people.create(person), 'Failed to add the person. Try again.',
  );
  const handlePersonUpdate = (id, person) => writePerson(
    () => csrAPI.people.update(id, person), 'Failed to save the person. Try again.',
  );
  const handlePersonDelete = (item) => writePerson(
    () => csrAPI.people.delete(item.id), `Failed to delete ${item.name}. Try again.`,
  ).catch(() => {});

  useEffect(() => {
    Object.keys(LIST_FETCHERS).forEach((key) => { loadList(key); });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <Box sx={{ py: 4, minHeight: '100vh', bgcolor: '#f5f5f7' }}>
      <Container maxWidth="lg">

        {/* Page header */}
        <Box sx={{ mb: 4 }}>
          <Typography sx={{ fontSize: '1.6rem', fontWeight: 800, color: '#1d1d1f', letterSpacing: '-0.02em', mb: 0.5 }}>
            Admin Settings
          </Typography>
          <Typography sx={{ fontSize: '0.95rem', color: '#6e6e73' }}>
            Manage the dropdown options available across the application.
          </Typography>
        </Box>

        {saveError && (
          <Alert severity="error" onClose={() => setSaveError('')} sx={{ mb: 2, borderRadius: '12px' }}>
            {saveError}
          </Alert>
        )}
        {renameInfo && (
          <Alert severity="success" onClose={() => setRenameInfo('')} sx={{ mb: 2, borderRadius: '12px' }}>
            {renameInfo}
          </Alert>
        )}

        <Stack spacing={1}>
          {/* ── PROJECT section ── */}
          <SectionGroup
            icon={<ProjectIcon sx={{ fontSize: 20, color: '#6366f1' }} />}
            label="Project"
            color="#6366f1"
            defaultOpen={false}
          >
            <OptionPanel
              title="Project Names"
              subtitle="These appear in the Project Name dropdown. Renaming a project updates it everywhere it's used — trials, trial cities and work orders."
              {...listProps('projectNames')}
              onSave={handleSave('projectNames')}
              onRename={handleProjectRename}
              autoCode
            />
            <OptionPanel
              title="Seasons"
              subtitle="These appear in the Season dropdown when creating a new project."
              {...listProps('seasons')}
              onSave={handleSave('seasons')}
            />
          </SectionGroup>

          {/* ── VENDORS section ── */}
          <SectionGroup
            icon={<VendorIcon sx={{ fontSize: 20, color: '#f59e0b' }} />}
            label="Vendors"
            color="#f59e0b"
            defaultOpen={true}
          >
            <OptionPanel
              title="Service Types"
              subtitle="What TTA pays a vendor for (e.g. Photography, Videography, Printing), offered when adding a vendor. Not used by CSR: a CSR partner's type is under CSR > CSR Partner Types. Renaming one updates every vendor already using it."
              {...listProps('vendorTypes')}
              onSave={handleSave('vendorTypes')}
              onRename={handleVendorTagRename('service_type', 'vendorTypes')}
            />
            <OptionPanel
              title="Entity Types"
              subtitle="Company/entity types available when adding a vendor (e.g. Individual, Private Limited, LLP). Renaming one updates every vendor already using it."
              {...listProps('entityTypes')}
              onSave={handleSave('entityTypes')}
              onRename={handleVendorTagRename('entity_type', 'entityTypes')}
            />
            <VendorNamePanel
              {...listProps('vendorNames')}
              onSave={handleSave('vendorNames')}
              onUpdate={handleVendorNameUpdate}
            />
          </SectionGroup>

          {/* ── BANKING section ── */}
          <SectionGroup
            icon={<BankingIcon sx={{ fontSize: 20, color: '#0ea5e9' }} />}
            label="Banking"
            color="#0ea5e9"
            defaultOpen={false}
          >
            <OptionPanel
              title="Bank Names"
              subtitle="Banks available in the Bank Name dropdown when adding vendor bank details."
              {...listProps('bankNames')}
              onSave={handleSave('bankNames')}
            />
            <OptionPanel
              title="Account Types"
              subtitle="Account types available in the Account Type dropdown (e.g. Savings, Current, Overdraft)."
              {...listProps('accountTypes')}
              onSave={handleSave('accountTypes')}
            />
          </SectionGroup>

          {/* ── COURIER section ── */}
          <SectionGroup
            icon={<CourierIcon sx={{ fontSize: 20, color: '#10b981' }} />}
            label="Courier"
            color="#10b981"
            defaultOpen={false}
          >
            <OptionPanel
              title="Courier Items"
              subtitle='Items selectable in the "+ Add Item" dropdown when creating a courier shipment. Only items added here can be picked.'
              {...listProps('courierItems')}
              onSave={handleSave('courierItems')}
            />
          </SectionGroup>

          {/* ── CSR section ── */}
          <SectionGroup
            icon={<CSRIcon sx={{ fontSize: 20, color: '#ec4899' }} />}
            label="CSR"
            color="#ec4899"
            defaultOpen={false}
          >
            <OptionPanel
              title="Funder Organisations"
              subtitle="The organisations that fund CSR grants. Picked on each grant; the funder portal shows this name. Renaming one updates every grant and the funder's portal."
              {...listProps('funderOrganisations')}
              onSave={handleSave('funderOrganisations')}
              onRename={handleCatalogRename('csr_funder', 'funder', 'funderOrganisations', 'CSR grant')}
            />
            <OptionPanel
              title="CSR Partner Types"
              subtitle="The kinds of CSR partner (e.g. Education, Life skills). Picked on CSR > Partners for each partner. Used by CSR only; a vendor's Service Type is a separate TTA list. Renaming one updates every partner already using it."
              {...listProps('partnerCategories')}
              onSave={handleSave('partnerCategories')}
              onRename={handleVendorTagRename('partner_category', 'partnerCategories')}
            />
            <OptionPanel
              title="Workshop Names"
              subtitle="The workshops CSR staff can pick from when logging a workshop activity. CSR reads this list and cannot edit it, so a workshop only exists once it is added here. Renaming one updates every activity that references it."
              {...listProps('workshopNames')}
              onSave={handleSave('workshopNames')}
              onRename={handleCatalogRename('workshop_name', 'workshop', 'workshopNames')}
            />
            <OptionPanel
              title="Training Programmes"
              subtitle="The training programmes CSR staff can pick from when logging a training activity. Same rule: CSR reads this list and cannot edit it. Renaming one updates every activity that references it."
              {...listProps('trainingProgrammes')}
              onSave={handleSave('trainingProgrammes')}
              onRename={handleCatalogRename('training_programme', 'training programme', 'trainingProgrammes')}
            />
            <OptionPanel
              title="Activity Types"
              subtitle="The kinds of CSR activity (e.g. Trial, Workshop, Training Programme). Picked when adding an activity inside a CSR project. A name containing trial, workshop or training shows that kind's fields on the activity form. Added and edited only here; an activity type in use cannot be deleted."
              {...listProps('activityTypes')}
              onSave={handleActivityTypeSave}
              onDeleteRequest={(item) => { setTypeNotice(''); setTypeToDelete(item); }}
              notice={typeNotice}
              onNoticeClose={() => setTypeNotice('')}
            />
            <ContactsPanel
              {...listProps('people')}
              onAdd={handlePersonAdd}
              onUpdate={handlePersonUpdate}
              onDelete={handlePersonDelete}
            />
          </SectionGroup>
        </Stack>

        <ConfirmDialog
          open={Boolean(typeToDelete)}
          title="Delete activity type?"
          message={typeToDelete
            ? `Delete the activity type "${typeToDelete.name}"? This cannot be undone.`
            : ''}
          busy={deletingType}
          onConfirm={handleActivityTypeDelete}
          onClose={() => setTypeToDelete(null)}
        />

      </Container>
    </Box>
  );
}
