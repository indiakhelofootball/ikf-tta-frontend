// The help line under a picker fed by useFreshConfigList. Until the list has
// arrived it says so, and a failed fetch offers Retry; once it is in, the
// field's own help renders exactly as it did before.
import React from 'react';

export default function ConfigListHelp({ id, list, noun, bad = false, children }) {
  if (list.status === 'loading') {
    return <p id={id} className="pform-help" role="status">Loading {noun}…</p>;
  }
  if (list.status === 'error') {
    return (
      <p id={id} className="pform-help bad" role="alert">
        Could not load the {noun}.{' '}
        <button type="button" className="ghostbtn tight" onClick={list.retry}>Retry</button>
      </p>
    );
  }
  return <p id={id} className={`pform-help${bad ? ' bad' : ''}`}>{children}</p>;
}
