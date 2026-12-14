// D-037 (16 Nov 2026): CSR activity types are added, renamed and deleted only
// in TTA Admin > CSR. They live in a CSR table, so the panel saves through the
// CSR activity-type API, not the config bulk endpoint.
// 2 Dec 2026, owner: "dont add retire but do add delete button". Delete asks
// first, waits for the server, and a type activities use is refused by it.
import React from 'react';
import { render, screen, waitFor, fireEvent, within } from '@testing-library/react';

jest.mock('react-router-dom', () => ({ __esModule: true, useNavigate: () => jest.fn() }), {
  virtual: true,
});

jest.mock('../../services/api', () => ({
  configAPI: {
    getByCategory: jest.fn(),
    bulk: jest.fn(),
    delete: jest.fn(),
    rename: jest.fn(),
  },
  csrAPI: {
    activityTypes: {
      getAll: jest.fn(),
      create: jest.fn(),
      update: jest.fn(),
      delete: jest.fn(),
    },
    people: { getAll: jest.fn() },
  },
}));

const { configAPI, csrAPI } = require('../../services/api');
const AdminPage = require('./AdminPage').default;

let types;

beforeEach(() => {
  types = [{ id: 3, name: 'Trial', isMaster: false }, { id: 5, name: 'Camp', isMaster: false }];
  configAPI.getByCategory.mockResolvedValue([]);
  configAPI.bulk.mockResolvedValue(undefined);
  csrAPI.activityTypes.getAll.mockImplementation(() => Promise.resolve(types));
  csrAPI.activityTypes.create.mockResolvedValue({ id: 4, name: 'Workshop' });
  csrAPI.activityTypes.update.mockResolvedValue({ id: 3, name: 'Girls Trial' });
  csrAPI.activityTypes.delete.mockImplementation((id) => {
    types = types.filter((t) => t.id !== id);
    return Promise.resolve(null);
  });
  csrAPI.people.getAll.mockResolvedValue([]);
  localStorage.clear();
  jest.spyOn(console, 'error').mockImplementation(() => {});
});

afterEach(() => {
  console.error.mockRestore();
});

// MUI renders the panel and its rows without roles, so they are found by class.
// eslint-disable-next-line testing-library/no-node-access
const typesPanel = () => screen.getByText('Activity Types').closest('.MuiPaper-root');
// eslint-disable-next-line testing-library/no-node-access
const rowOf = (text) => within(typesPanel()).getByText(text).closest('.MuiStack-root');

async function openCsrSection() {
  render(<AdminPage />);
  fireEvent.click(screen.getByText('CSR'));
  await within(typesPanel()).findByText('Trial');
}

const activityTypeField = () => within(typesPanel()).getByPlaceholderText('Option name');
const clickDelete = (name) => fireEvent.click(within(rowOf(name)).getByLabelText('Delete'));
const confirmDelete = async () => fireEvent.click(
  within(await screen.findByRole('dialog')).getByRole('button', { name: 'Delete' }),
);

test('the CSR section lists the activity types from the CSR API', async () => {
  await openCsrSection();
  expect(screen.getByText('Activity Types')).toBeInTheDocument();
  expect(csrAPI.activityTypes.getAll).toHaveBeenCalled();
  expect(screen.queryByText('Manage Activity Types')).not.toBeInTheDocument();
});

test('adding a type creates it through the CSR API, never the config list', async () => {
  await openCsrSection();
  fireEvent.change(activityTypeField(), { target: { value: 'Workshop' } });
  fireEvent.keyDown(activityTypeField(), { key: 'Enter' });

  await waitFor(() => expect(csrAPI.activityTypes.create).toHaveBeenCalledWith({ name: 'Workshop' }));
  expect(configAPI.bulk).not.toHaveBeenCalled();
});

test('Delete asks first, naming the type and saying it cannot be undone', async () => {
  await openCsrSection();
  clickDelete('Camp');

  const dialog = await screen.findByRole('dialog');
  expect(within(dialog).getByText('Delete the activity type "Camp"? This cannot be undone.'))
    .toBeInTheDocument();
  expect(csrAPI.activityTypes.delete).not.toHaveBeenCalled();
  expect(within(typesPanel()).getByText('Camp')).toBeInTheDocument();
});

test('Cancel deletes nothing and keeps the type', async () => {
  await openCsrSection();
  clickDelete('Camp');
  fireEvent.click(within(await screen.findByRole('dialog')).getByRole('button', { name: 'Cancel' }));

  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
  expect(csrAPI.activityTypes.delete).not.toHaveBeenCalled();
  expect(within(typesPanel()).getByText('Camp')).toBeInTheDocument();
});

test('confirming deletes by id, then the list is read again from the server', async () => {
  await openCsrSection();
  expect(csrAPI.activityTypes.getAll).toHaveBeenCalledTimes(1);
  clickDelete('Camp');
  await confirmDelete();

  await waitFor(() => expect(csrAPI.activityTypes.delete).toHaveBeenCalledWith(5));
  await waitFor(() => expect(csrAPI.activityTypes.getAll).toHaveBeenCalledTimes(2));
  await waitFor(() => expect(within(typesPanel()).queryByText('Camp')).not.toBeInTheDocument());
  expect(within(typesPanel()).getByText('Trial')).toBeInTheDocument();
  expect(configAPI.delete).not.toHaveBeenCalled();
});

test('a type in use is refused by the server, the reason shows in the panel and the type stays', async () => {
  const reason = "This activity type is used by 2 activities, so it can't be deleted.";
  csrAPI.activityTypes.delete.mockRejectedValue(
    Object.assign(new Error(reason), { response: { status: 409, data: { detail: reason } } }),
  );
  await openCsrSection();
  clickDelete('Trial');
  await confirmDelete();

  expect(await within(typesPanel()).findByText(reason)).toBeInTheDocument();
  await waitFor(() => expect(csrAPI.activityTypes.getAll).toHaveBeenCalledTimes(2));
  expect(within(typesPanel()).getByText('Trial')).toBeInTheDocument();
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
});

// D-048 (12 Dec 2026): only a type live grants use is refused; one used only
// by deleted grants is deleted.
test('the help says a type on a live grant cannot be deleted and one on deleted grants only can', async () => {
  await openCsrSection();
  expect(within(typesPanel()).getByText(
    /a type used on a live grant cannot be deleted, one used only by deleted grants can\.$/,
  )).toBeInTheDocument();
  expect(within(typesPanel()).queryByText(/an activity type in use cannot be deleted/)).toBeNull();
});

test('a type on live grants is refused with the server reason, and the type stays', async () => {
  const reason = "This activity type is used by 3 activities on live grants, so it can't be deleted.";
  csrAPI.activityTypes.delete.mockRejectedValue(
    Object.assign(new Error(reason), { response: { status: 409, data: { detail: reason } } }),
  );
  await openCsrSection();
  clickDelete('Camp');
  await confirmDelete();

  expect(await within(typesPanel()).findByText(reason)).toBeInTheDocument();
  await waitFor(() => expect(csrAPI.activityTypes.getAll).toHaveBeenCalledTimes(2));
  expect(within(typesPanel()).getByText('Camp')).toBeInTheDocument();
});

test('the row is not removed before the server has answered', async () => {
  let finish;
  csrAPI.activityTypes.delete.mockImplementation(() => new Promise((resolve) => { finish = resolve; }));
  await openCsrSection();
  clickDelete('Camp');
  await confirmDelete();

  await waitFor(() => expect(csrAPI.activityTypes.delete).toHaveBeenCalledWith(5));
  expect(within(typesPanel()).getByText('Camp')).toBeInTheDocument();
  types = types.filter((t) => t.id !== 5);
  finish(null);
  await waitFor(() => expect(within(typesPanel()).queryByText('Camp')).not.toBeInTheDocument());
});
