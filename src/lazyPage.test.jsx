import fs from 'fs';
import path from 'path';
import { Component } from 'react';
import { render, screen, waitFor } from '@testing-library/react';
import '@testing-library/jest-dom';
import { lazyPage, prefetchPages } from './lazyPage';

const reload = jest.fn();
const realLocation = window.location;

beforeAll(() => {
  delete window.location;
  window.location = { ...realLocation, reload };
});
afterAll(() => {
  window.location = realLocation;
});
beforeEach(() => {
  reload.mockClear();
  window.sessionStorage.clear();
});

const chunkError = () => Object.assign(new Error('Loading chunk 42 failed.'), { name: 'ChunkLoadError' });

class Boundary extends Component {
  constructor(props) {
    super(props);
    this.state = { error: null };
  }
  static getDerivedStateFromError(error) {
    return { error };
  }
  render() {
    return this.state.error ? <p>boundary: {this.state.error.message}</p> : this.props.children;
  }
}

test('renders the named export once its file has loaded, with a spinner meanwhile', async () => {
  const Page = lazyPage(() => Promise.resolve({ Thing: () => <p>the page</p> }), 'Thing');
  render(<Page />);
  expect(screen.getByRole('progressbar')).toBeInTheDocument();
  expect(await screen.findByText('the page')).toBeInTheDocument();
});

test('props reach the page', async () => {
  const Page = lazyPage(() => Promise.resolve({ default: ({ label }) => <p>{label}</p> }));
  render(<Page label="passed through" />);
  expect(await screen.findByText('passed through')).toBeInTheDocument();
});

test('a missing page file after a deploy reloads the tab once', async () => {
  const Page = lazyPage(() => Promise.reject(chunkError()));
  render(<Boundary><Page /></Boundary>);
  await waitFor(() => expect(reload).toHaveBeenCalledTimes(1));
  expect(screen.getByRole('progressbar')).toBeInTheDocument();
  expect(screen.queryByText(/boundary:/)).toBeNull();
});

test('a second failure right after a reload shows the error instead of looping', async () => {
  window.sessionStorage.setItem('tta_chunk_reload_at', String(Date.now()));
  const Page = lazyPage(() => Promise.reject(chunkError()));
  render(<Boundary><Page /></Boundary>);
  expect(await screen.findByText('boundary: Loading chunk 42 failed.')).toBeInTheDocument();
  expect(reload).not.toHaveBeenCalled();
});

test('an error that is not a missing file never reloads', async () => {
  const Page = lazyPage(() => Promise.reject(new Error('boom in the page')));
  render(<Boundary><Page /></Boundary>);
  expect(await screen.findByText('boundary: boom in the page')).toBeInTheDocument();
  expect(reload).not.toHaveBeenCalled();
});

test('every page App.js loads lazily exists under the name it asks for', () => {
  const src = fs.readFileSync(path.join(__dirname, 'App.js'), 'utf8');
  const wanted = [];
  for (const m of src.matchAll(/lazyPage\(\(\) => import\("([^"]+)"\)(?:, "(\w+)")?\)/g)) {
    wanted.push([m[1], m[2] || 'default']);
  }
  for (const m of src.matchAll(/csrPage\("(\w+)"\)/g)) wanted.push(['./components/csr', m[1]]);
  expect(wanted.length).toBe(40);
  const resolve = (spec) => {
    const base = path.join(__dirname, spec);
    const candidates = ['.js', '.jsx', '/index.js', '/index.jsx'].map((ext) => base + ext);
    return candidates.find((f) => fs.existsSync(f));
  };
  const missing = wanted.filter(([spec, name]) => {
    const file = resolve(spec);
    if (!file) return true;
    const text = fs.readFileSync(file, 'utf8');
    if (name === 'default') return !/export default /.test(text);
    return !new RegExp(`export \\{ default as ${name} \\}`).test(text);
  });
  expect(missing).toEqual([]);
});

test('the background download waits while a page someone opened is still loading', async () => {
  let finishPage;
  const pageFile = new Promise((resolve) => { finishPage = resolve; });
  const pageLoad = jest.fn(() => pageFile);
  const otherLoad = jest.fn(() => Promise.resolve({ default: () => null }));
  lazyPage(otherLoad);
  const Page = lazyPage(pageLoad);
  render(<Page />);
  expect(pageLoad).toHaveBeenCalledTimes(1);

  const cancel = prefetchPages(0, true);
  await new Promise((r) => setTimeout(r, 50));
  expect(otherLoad).not.toHaveBeenCalled();

  finishPage({ default: () => <p>opened page</p> });
  expect(await screen.findByText('opened page')).toBeInTheDocument();
  await waitFor(() => expect(otherLoad).toHaveBeenCalledTimes(1));
  cancel();
});

test('a page the background download already fetched shows with no spinner', async () => {
  const file = Promise.resolve({ default: () => <p>prefetched page</p> });
  const load = jest.fn(() => file);
  const Page = lazyPage(load);
  const cancel = prefetchPages(0, true);
  await waitFor(() => expect(load).toHaveBeenCalled());
  await file;
  await new Promise((r) => setTimeout(r, 0));
  render(<Page />);
  expect(screen.getByText('prefetched page')).toBeInTheDocument();
  expect(screen.queryByRole('progressbar')).toBeNull();
  cancel();
});
