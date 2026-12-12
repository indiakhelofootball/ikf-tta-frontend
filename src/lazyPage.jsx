import { lazy, Suspense, useState } from 'react';
import Box from '@mui/material/Box';
import CircularProgress from '@mui/material/CircularProgress';

const loaders = [];
const opening = new Set();
const loaded = new Map();

const track = (load) =>
  load().then((module) => {
    loaded.set(load, module);
    return module;
  });
const RELOAD_KEY = 'tta_chunk_reload_at';
const RELOAD_GAP_MS = 10000;

// A tab left open across a deploy still points at the previous build, whose
// page files are gone from the server. Reloading fetches the current build.
// The gap stops a reload loop when the file is missing for another reason.
const isChunkError = (err) =>
  err?.name === 'ChunkLoadError' || /Loading (CSS )?chunk \S+ failed/.test(String(err?.message));

const reloadOnce = () => {
  try {
    const last = Number(window.sessionStorage.getItem(RELOAD_KEY) || 0);
    if (Date.now() - last < RELOAD_GAP_MS) return false;
    window.sessionStorage.setItem(RELOAD_KEY, String(Date.now()));
  } catch {
    return false;
  }
  window.location.reload();
  return true;
};

function PageLoading() {
  return (
    <Box sx={{ display: 'flex', justifyContent: 'center', alignItems: 'center', py: 10 }}>
      <CircularProgress size={36} />
    </Box>
  );
}

export function lazyPage(load, exportName = 'default') {
  loaders.push(load);
  const Lazy = lazy(() => {
    const pending = track(load);
    opening.add(pending);
    const settle = () => opening.delete(pending);
    pending.then(settle, settle);
    return pending
      .catch((err) => {
        if (isChunkError(err) && reloadOnce()) return new Promise(() => {});
        throw err;
      })
      .then((module) => ({ default: module[exportName] }));
  });
  function Page(props) {
    // A file the background download already fetched renders straight away;
    // React.lazy would still show the spinner once. Decided once per mount, so
    // the tree never switches shape under a mounted page.
    const [Ready] = useState(() => loaded.get(load)?.[exportName]);
    if (Ready) return <Ready {...props} />;
    return (
      <Suspense fallback={<PageLoading />}>
        <Lazy {...props} />
      </Suspense>
    );
  }
  Page.displayName = `LazyPage(${exportName})`;
  return Page;
}

// One file at a time, and never while a page someone opened is still
// loading, so the background download does not share the line with what the
// user is waiting for. Returns a cancel for useEffect cleanup.
export function prefetchPages(delayMs = 3000, enabled = process.env.NODE_ENV !== 'test') {
  if (!enabled) return undefined;
  let cancelled = false;
  const unique = [...new Set(loaders)];
  const timer = setTimeout(async () => {
    for (const load of unique) {
      while (opening.size && !cancelled) {
        await Promise.allSettled([...opening]);
      }
      if (cancelled) return;
      try {
        await track(load);
      } catch {
        // a page that fails here loads (or reloads) when it is opened
      }
    }
  }, delayMs);
  return () => {
    cancelled = true;
    clearTimeout(timer);
  };
}
