// An Admin list read from the server when the form opens, never from the
// shared adminStorage cache: that cache is warm-started from localStorage and
// refreshed on focus, so it can offer an option Admin has retired or miss one
// just added. Owner rule (7 Sep): show only data fetched for this view.
import { useCallback, useEffect, useRef, useState } from 'react';

import { configAPI } from '../../services/api';

const toOption = (row) => ({ id: row.id, name: row.value, comment: row.comment || '' });

// `active` is for a form that stays mounted while closed (VendorModal): the
// list is read each time it turns true, so every opening sees the server's list.
export default function useFreshConfigList(category, active = true) {
  const [state, setState] = useState({ status: 'loading', items: [] });
  // A Retry, or a reply arriving after the form has closed, must not let an
  // older response overwrite a newer one.
  const seq = useRef(0);

  const load = useCallback(() => {
    seq.current += 1;
    const mine = seq.current;
    setState({ status: 'loading', items: [] });
    configAPI.getByCategory(category)
      .then((data) => {
        if (mine !== seq.current) return;
        const rows = Array.isArray(data) ? data : data?.results || [];
        setState({ status: 'ready', items: rows.map(toOption) });
      })
      .catch(() => {
        if (mine !== seq.current) return;
        setState({ status: 'error', items: [] });
      });
  }, [category]);

  useEffect(() => {
    if (!active) return undefined;
    load();
    return () => { seq.current += 1; };
  }, [load, active]);

  return { status: state.status, items: state.items, retry: load };
}
