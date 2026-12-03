import React, { useCallback, useEffect, useRef, useState } from 'react';
import { Alert } from '@mui/material';

import { configAPI } from '../../services/api';
import useGrants from '../../auth/useGrants';
import { addConfigOption, deleteConfigOption, editConfigOption } from '../../utils/adminStorage';
import { OptionPanel } from '../admin/AdminPage';
import '../../styles/csrDesign.css';

const CATEGORY = 'training_programme';
const CACHE_KEY = 'trainingProgrammes';

const toItem = (row) => ({ id: row.id, name: row.value, comment: row.comment || '' });

const WRITES = { add: addConfigOption, edit: editConfigOption, delete: deleteConfigOption };

// D-044: one list feeds both the Workshop and the Training Programme picker on
// a CSR activity. It is written the way Admin wrote it: one row per action,
// renames through configAPI.rename so activities holding the row follow.
export default function CSRProgrammesPage() {
  const { canView, canEdit } = useGrants();
  const editable = canEdit('csr');

  const [list, setList] = useState({ status: 'loading', items: [] });
  const [error, setError] = useState('');
  const [info, setInfo] = useState('');

  const seq = useRef(0);
  const claim = () => {
    seq.current += 1;
    const mine = seq.current;
    return () => mine === seq.current;
  };

  const show = (items) => setList({ status: 'loaded', items });

  const load = useCallback(({ quiet = false } = {}) => {
    seq.current += 1;
    const mine = seq.current;
    if (!quiet) setList({ status: 'loading', items: [] });
    return configAPI.getByCategory(CATEGORY)
      .then((rows) => { if (mine === seq.current) show((rows || []).map(toItem)); })
      .catch(() => { if (mine === seq.current) setList({ status: 'error', items: [] }); });
  }, []);

  useEffect(() => { load(); }, [load]);

  const handleSave = (action, optimistic) => {
    show(optimistic);
    setError(''); setInfo('');
    const isLatest = claim();
    WRITES[action.type](CACHE_KEY, action.item)
      .then((rows) => { if (isLatest()) show(rows); })
      .catch((err) => {
        setError(err && err.stage === 'reload'
          ? 'Saved, but the updated list could not be loaded. Reload the page to see it.'
          : 'Failed to save — the change was not saved. Check your connection and try again.');
        if (isLatest()) load({ quiet: true });
      });
  };

  const handleRename = async (oldName, newName) => {
    setError(''); setInfo('');
    try {
      await configAPI.rename(CATEGORY, oldName, newName);
      setInfo(`Renamed "${oldName}" to "${newName}". Every CSR activity using it follows automatically.`);
    } catch (err) {
      setError(err?.message || `Could not rename "${oldName}". It may already exist.`);
    }
    load({ quiet: true });
  };

  if (!canView('csr')) {
    return <Alert severity="warning">You do not have access to CSR.</Alert>;
  }

  return (
    <div className="csrx csrx-page">
      <div className="ph">
        <div>
          <h2>Programmes &amp; Workshops</h2>
          <p>
            The workshops and training programmes picked on a CSR activity. One
            list serves both the Workshop and the Training Programme field.
          </p>
        </div>
      </div>

      {error && <Alert severity="error" onClose={() => setError('')} className="pt-alert">{error}</Alert>}
      {info && <Alert severity="success" onClose={() => setInfo('')} className="pt-alert">{info}</Alert>}

      <OptionPanel
        title="Programmes & Workshops"
        subtitle={editable
          ? 'Renaming one updates every activity that uses it. Removing one keeps it on the activities that already have it.'
          : 'You can view this list. Ask an admin for CSR edit access to change it.'}
        items={list.items}
        status={list.status}
        onRetry={() => { load(); }}
        onSave={handleSave}
        onRename={handleRename}
        readOnly={!editable}
      />
    </div>
  );
}
