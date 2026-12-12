// The colour fields are free text that lands on the funder portal as CSS, so
// a value that is not #RRGGBB must not save.
import React from 'react';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import CSRBrandingPage from './CSRBrandingPage';

jest.mock('react-router-dom', () => ({
  __esModule: true,
  useNavigate: () => jest.fn(),
}), { virtual: true });

jest.mock('../../services/api', () => ({
  csrAPI: {
    branding: {
      getAll: jest.fn(), create: jest.fn(), update: jest.fn(), delete: jest.fn(), saveWithImages: jest.fn(),
    },
    brandingImage: { upload: jest.fn(), remove: jest.fn() },
    projects: { getAll: jest.fn() },
  },
  brandImageUrl: (slug, kind, v) => `/img/${slug}/${kind}?v=${v}`,
}));

// jsdom has no canvas or blob URLs; the trimming itself is covered by
// brandImage.test.js, so here it reports a trimmed, well-sized logo.
jest.mock('./brandImage', () => ({
  ...jest.requireActual('./brandImage'),
  trimLogo: jest.fn(async (f) => ({ file: f, width: 400, height: 120, trimmed: true })),
}));
global.URL.createObjectURL = jest.fn(() => 'blob:preview');

const { csrAPI } = require('../../services/api');

const ROW = {
  id: 4, projectId: 11, slug: 'acme', displayName: 'Acme Foundation',
  logoUrl: '', loginImageUrl: '', primaryColor: '#2C6A4F', secondaryColor: '', isActive: true,
};

beforeEach(() => {
  jest.clearAllMocks();
  csrAPI.branding.getAll.mockResolvedValue([ROW]);
  csrAPI.projects.getAll.mockResolvedValue([{ id: 11, name: 'Grassroots Football', clientName: 'DLF Foundation' }]);
  csrAPI.branding.update.mockResolvedValue({});
});

async function openEdit() {
  render(<CSRBrandingPage />);
  await userEvent.click(await screen.findByRole('button', { name: /edit branding acme foundation/i }));
  return screen.getByLabelText('Primary colour');
}

test('a colour that is not six hex digits shows an error and does not save', async () => {
  const primary = await openEdit();
  await userEvent.clear(primary);
  await userEvent.type(primary, 'blue');
  await userEvent.click(screen.getByRole('button', { name: /^save$/i }));

  expect(await screen.findByText('Use a 6-digit hex colour, e.g. #2C6A4F.')).toBeInTheDocument();
  expect(csrAPI.branding.update).not.toHaveBeenCalled();
});

test('a short hex is refused too', async () => {
  await openEdit();
  const secondary = screen.getByLabelText('Secondary colour');
  await userEvent.type(secondary, '#12');
  await userEvent.click(screen.getByRole('button', { name: /^save$/i }));

  expect(await screen.findByText('Use a 6-digit hex colour, e.g. #2C6A4F.')).toBeInTheDocument();
  expect(csrAPI.branding.update).not.toHaveBeenCalled();
});

test('a colour typed without # in lower case saves as #RRGGBB', async () => {
  const primary = await openEdit();
  await userEvent.clear(primary);
  await userEvent.type(primary, '0b5fff');
  await userEvent.click(screen.getByRole('button', { name: /^save$/i }));

  await waitFor(() => expect(csrAPI.branding.update).toHaveBeenCalled());
  const payload = csrAPI.branding.update.mock.calls[0][1];
  expect(payload.primaryColor).toBe('#0B5FFF');
  expect(payload.secondaryColor).toBe('');
});

test('each colour field carries a swatch bound to its value', async () => {
  await openEdit();
  const swatch = screen.getByLabelText('Primary colour swatch');
  expect(swatch).toHaveAttribute('type', 'color');
  expect(swatch).toHaveValue('#2c6a4f');
  expect(screen.getByLabelText('Secondary colour swatch')).toHaveAttribute('type', 'color');
});

test('a primary colour too light for text says so; a dark one does not', async () => {
  const note = 'Too light for text on white; the portal will use a darker shade of it for text.';
  const primary = await openEdit();
  expect(screen.queryByText(note)).toBeNull();

  await userEvent.clear(primary);
  await userEvent.type(primary, '#486AFF');
  expect(screen.getByText(note)).toBeInTheDocument();
});

test('a new branding suggests its link from the grant funder until the link is edited', async () => {
  csrAPI.branding.getAll.mockResolvedValue([]);
  render(<CSRBrandingPage />);
  await userEvent.click(await screen.findByRole('button', { name: /^new$/i }));
  await userEvent.click(screen.getByRole('combobox', { name: 'Project' }));
  await userEvent.click(await screen.findByRole('option', { name: 'Grassroots Football' }));
  expect(screen.getByLabelText('Funder name')).toHaveValue('DLF Foundation');
  expect(screen.getByLabelText('Slug (URL key)')).toHaveValue('dlf');
  expect(screen.getByText('Invitation link: /client/dlf/login. It locks once the funder signs in.')).toBeInTheDocument();
});

test('New does not offer a grant that already has branding; editing still shows its own grant', async () => {
  csrAPI.projects.getAll.mockResolvedValue([
    { id: 11, name: 'Grassroots Football', clientName: 'DLF Foundation' },
    { id: 12, name: 'Girls League', clientName: 'Acme Foundation' },
  ]);
  render(<CSRBrandingPage />);
  await userEvent.click(await screen.findByRole('button', { name: /^new$/i }));
  await userEvent.click(screen.getByRole('combobox', { name: 'Project' }));
  expect(await screen.findByRole('option', { name: 'Girls League' })).toBeInTheDocument();
  expect(screen.queryByRole('option', { name: 'Grassroots Football' })).toBeNull();
  await userEvent.keyboard('{Escape}');
  await userEvent.click(screen.getByRole('button', { name: /cancel/i }));

  await userEvent.click(await screen.findByRole('button', { name: /edit branding acme foundation/i }));
  expect(screen.getByRole('combobox', { name: 'Project' })).toHaveTextContent('Grassroots Football');
});

test('the link cannot be edited once a funder has signed in', async () => {
  csrAPI.branding.getAll.mockResolvedValue([{ ...ROW, slugLocked: true }]);
  await openEdit();
  expect(screen.getByLabelText('Slug (URL key)')).toBeDisabled();
  expect(screen.getByText(/Locked: a funder has already signed in/)).toBeInTheDocument();
});

test('a picked logo is sent with the branding in one request, and the preview shows it', async () => {
  const { trimLogo } = require('./brandImage');
  trimLogo.mockImplementation(async (f) => ({ file: f, width: 400, height: 120, trimmed: true }));
  URL.createObjectURL = jest.fn(() => 'blob:preview');
  await openEdit();
  const logo = new File([new Uint8Array([137, 80, 78, 71])], 'logo.png', { type: 'image/png' });
  await userEvent.upload(screen.getByLabelText('Logo file'), logo);
  expect(await screen.findByText('Empty edges were trimmed.')).toBeInTheDocument();
  expect(screen.getByText(/logo\.png, 1 KB, uploaded when you save/)).toBeInTheDocument();

  await userEvent.click(screen.getByRole('button', { name: /^save$/i }));
  await waitFor(() => expect(csrAPI.branding.saveWithImages).toHaveBeenCalledTimes(1));
  const [id, payload, parts] = csrAPI.branding.saveWithImages.mock.calls[0];
  expect(id).toBe(4);
  expect(payload.slug).toBe('acme');
  expect(parts).toEqual({ logo, remove: [] });
  expect(csrAPI.branding.update).not.toHaveBeenCalled();
  expect(csrAPI.brandingImage.upload).not.toHaveBeenCalled();
});

test('a refused image saves nothing, says which image and why, and keeps the dialog open', async () => {
  const err = new Error('Upload a PNG, JPG or WEBP image.');
  err.response = { status: 400, data: { 'login-image': ['Upload a PNG, JPG or WEBP image.'] } };
  csrAPI.branding.saveWithImages.mockRejectedValue(err);
  csrAPI.branding.getAll.mockResolvedValue([]);
  render(<CSRBrandingPage />);
  await userEvent.click(await screen.findByRole('button', { name: /^new$/i }));
  await userEvent.click(screen.getByLabelText('Project'));
  await userEvent.click(await screen.findByRole('option', { name: 'Grassroots Football' }));
  const pic = new File([new Uint8Array([255, 216, 255])], 'pitch.jpg', { type: 'image/jpeg' });
  await userEvent.upload(screen.getByLabelText('Login image file'), pic);
  await userEvent.click(screen.getByRole('button', { name: /^save$/i }));

  expect(await screen.findByText('Nothing was saved. Login image: Upload a PNG, JPG or WEBP image.'))
    .toBeInTheDocument();
  expect(csrAPI.branding.saveWithImages).toHaveBeenCalledTimes(1);
  expect(csrAPI.branding.saveWithImages.mock.calls[0][0]).toBeNull();
  expect(csrAPI.branding.saveWithImages.mock.calls[0][2]).toEqual({ 'login-image': pic, remove: [] });
  expect(csrAPI.branding.create).not.toHaveBeenCalled();
  expect(screen.getByRole('dialog')).toBeInTheDocument();
  expect(csrAPI.branding.saveWithImages.mock.calls[0][1]).not.toHaveProperty('displayName');
});

test('an SVG logo is refused before anything is sent', async () => {
  await openEdit();
  const svg = new File(['<svg/>'], 'logo.svg', { type: 'image/svg+xml' });
  await userEvent.upload(screen.getByLabelText('Logo file'), svg, { applyAccept: false });
  expect(await screen.findByRole('alert')).toHaveTextContent('Upload a PNG, JPG or WEBP image.');
  await userEvent.click(screen.getByRole('button', { name: /^save$/i }));
  await waitFor(() => expect(csrAPI.branding.update).toHaveBeenCalled());
  expect(csrAPI.branding.saveWithImages).not.toHaveBeenCalled();
});

test('removing an uploaded logo deletes it in the same request as the save', async () => {
  csrAPI.branding.getAll.mockResolvedValue([{ ...ROW, logoFile: { name: 'old.png', size: 2048, version: 'abc' } }]);
  await openEdit();
  expect(screen.getByText('old.png, 2 KB')).toBeInTheDocument();
  await userEvent.click(screen.getAllByRole('button', { name: 'Remove' })[0]);
  await userEvent.click(screen.getByRole('button', { name: /^save$/i }));
  await waitFor(() => expect(csrAPI.branding.saveWithImages)
    .toHaveBeenCalledWith(4, expect.any(Object), { remove: ['logo'] }));
  expect(csrAPI.brandingImage.remove).not.toHaveBeenCalled();
  expect(csrAPI.branding.update).not.toHaveBeenCalled();
});

// D-037: the portal shows the grant's funder, named once in Admin.
test('the funder name is the grant funder, read-only, and is never sent', async () => {
  await openEdit();
  const name = screen.getByLabelText('Funder name');
  expect(name).toHaveValue('Acme Foundation');
  expect(name).toHaveAttribute('readonly');
  expect(screen.getByText("The grant's funder. Renamed in Admin > CSR > Funder Organisations, by an admin.")).toBeInTheDocument();
  expect(screen.queryByLabelText('Display name')).toBeNull();

  await userEvent.click(screen.getByRole('button', { name: /^save$/i }));
  await waitFor(() => expect(csrAPI.branding.update).toHaveBeenCalled());
  expect(csrAPI.branding.update.mock.calls[0][1]).not.toHaveProperty('displayName');
});
