// 2 Dec 2026, owner: Admin showed "No options added yet." for a list that had
// not finished loading. The page filled every list from the shared config
// cache at mount, which holds seeds or [] until its load lands, and swallowed a
// failed load, leaving the seeds or the empty line on screen for good. Each
// list now shows Loading until the server answers for this view, the empty
// line only when the server sent an empty list, and an error with Retry.
import React from 'react';
import { render, screen, waitFor, fireEvent, within, act } from '@testing-library/react';

jest.mock('react-router-dom', () => ({ __esModule: true, useNavigate: () => jest.fn() }), {
  virtual: true,
});

jest.mock('../../services/api', () => ({
  configAPI: {
    getByCategory: jest.fn(),
    bulk: jest.fn(),
    delete: jest.fn(),
    rename: jest.fn(),
    update: jest.fn(),
  },
  csrAPI: {
    activityTypes: { getAll: jest.fn(), delete: jest.fn() },
  },
}));

const { configAPI, csrAPI } = require('../../services/api');
const AdminPage = require('./AdminPage').default;

function deferred() {
  let resolve;
  let reject;
  const promise = new Promise((res, rej) => { resolve = res; reject = rej; });
  return { promise, resolve, reject, settled: false };
}

let pending;

// The page asks for a list a tick after it mounts (and again on Retry), so
// wait for an unanswered request for this category before answering it.
async function answer(category, how, value) {
  await waitFor(() => expect(pending[category] && !pending[category].settled).toBe(true));
  const request = pending[category];
  request.settled = true;
  await act(async () => { request[how](value); });
}

beforeEach(() => {
  pending = {};
  configAPI.getByCategory.mockImplementation((category) => {
    pending[category] = deferred();
    return pending[category].promise;
  });
  csrAPI.activityTypes.getAll.mockResolvedValue([]);
  localStorage.clear();
  jest.spyOn(console, 'error').mockImplementation(() => {});
});

afterEach(() => {
  console.error.mockRestore();
});

// MUI renders the panel without a role, so it is found by class.
// eslint-disable-next-line testing-library/no-node-access
const panelTitled = (title) => screen.getByText(title).closest('.MuiPaper-root');

test('a list still loading shows Loading, never "No options added yet."', async () => {
  render(<AdminPage />);
  const panel = panelTitled('Service Types');

  expect(within(panel).getByText('Loading…')).toBeInTheDocument();
  expect(within(panel).queryByText('No options added yet.')).not.toBeInTheDocument();
  expect(within(panelTitled('Vendor Names')).queryByText('No vendor names added yet.')).not.toBeInTheDocument();
  expect(within(panel).getByRole('button', { name: 'Add' })).toBeDisabled();

  await answer('service_type', 'resolve', [{ id: 1, value: 'Printing' }]);
  expect(within(panel).getByText('Printing')).toBeInTheDocument();
  expect(within(panel).queryByText('Loading…')).not.toBeInTheDocument();
});

test('"No options added yet." appears only once the server has said the list is empty', async () => {
  render(<AdminPage />);
  const panel = panelTitled('Entity Types');
  expect(within(panel).queryByText('No options added yet.')).not.toBeInTheDocument();

  await answer('entity_type', 'resolve', []);
  expect(within(panel).getByText('No options added yet.')).toBeInTheDocument();
  expect(within(panel).queryByText('Loading…')).not.toBeInTheDocument();
});

test('seed values are never shown while the real list loads', async () => {
  render(<AdminPage />);
  fireEvent.click(screen.getByText('Banking'));
  const panel = panelTitled('Bank Names');

  expect(within(panel).queryByText('IDFC First Bank')).not.toBeInTheDocument();
  expect(within(panel).getByText('Loading…')).toBeInTheDocument();

  await answer('bank_name', 'resolve', [{ id: 9, value: 'Axis Bank' }]);
  expect(within(panel).getByText('Axis Bank')).toBeInTheDocument();
  expect(within(panel).queryByText('IDFC First Bank')).not.toBeInTheDocument();
});

test('a failed load says so with Retry, and Retry reads the list again', async () => {
  render(<AdminPage />);
  const panel = panelTitled('Service Types');

  await answer('service_type', 'reject', new Error('network down'));
  expect(within(panel).getByText(/Could not load Service Types/)).toBeInTheDocument();
  expect(within(panel).queryByText('No options added yet.')).not.toBeInTheDocument();

  fireEvent.click(within(panel).getByRole('button', { name: 'Retry' }));
  expect(within(panel).getByText('Loading…')).toBeInTheDocument();
  await answer('service_type', 'resolve', [{ id: 2, value: 'Videography' }]);
  expect(within(panel).getByText('Videography')).toBeInTheDocument();
  expect(within(panel).queryByText(/Could not load/)).not.toBeInTheDocument();
});

test('the CSR lists and Activity Types load the same way', async () => {
  const types = deferred();
  csrAPI.activityTypes.getAll.mockReturnValue(types.promise);
  render(<AdminPage />);
  fireEvent.click(screen.getByText('CSR'));

  ['Funder Organisations', 'Activity Types'].forEach((title) => {
    expect(within(panelTitled(title)).getByText('Loading…')).toBeInTheDocument();
  });
  expect(screen.queryByText('No options added yet.')).not.toBeInTheDocument();

  await act(async () => {
    types.reject(new Error('500'));
  });
  expect(within(panelTitled('Activity Types')).getByText(/Could not load Activity Types/)).toBeInTheDocument();

  csrAPI.activityTypes.getAll.mockResolvedValue([{ id: 3, name: 'Trial' }]);
  fireEvent.click(within(panelTitled('Activity Types')).getByRole('button', { name: 'Retry' }));
  await waitFor(() => expect(within(panelTitled('Activity Types')).getByText('Trial')).toBeInTheDocument());
});

// D-041 (owner, 3 and 14 Dec 2026): a CSR partner's type is its TTA vendor's
// service types, so Admin > CSR no longer offers a CSR Partner Types list.
test('Admin > CSR has no CSR Partner Types list and never reads it', async () => {
  render(<AdminPage />);
  fireEvent.click(screen.getByText('CSR'));
  expect(panelTitled('Funder Organisations')).toBeInTheDocument();
  expect(screen.queryByText('CSR Partner Types')).not.toBeInTheDocument();
  await waitFor(() => expect(configAPI.getByCategory).toHaveBeenCalledWith('service_type'));
  expect(configAPI.getByCategory).not.toHaveBeenCalledWith('partner_category');
});

test('the Service Types help says a CSR partner shows its vendor\'s service types', () => {
  render(<AdminPage />);
  const panel = panelTitled('Service Types');
  expect(within(panel).getByText(/A CSR partner shows its vendor's service types as its partner type\./)).toBeInTheDocument();
  expect(within(panel).queryByText(/Not used by CSR/)).not.toBeInTheDocument();
});
