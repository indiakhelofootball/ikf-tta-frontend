// The first onboarding on a grant creates its branding server-side. The Portal
// branding section below has to reload to show it, or it keeps offering "New"
// for a grant that already has a branding row.
import React from 'react';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import '@testing-library/jest-dom';

import CSRGrantFunderTab from './CSRGrantFunderTab';

jest.mock('react-router-dom', () => ({
  __esModule: true,
  useNavigate: () => jest.fn(),
}), { virtual: true });

jest.mock('../../services/api', () => ({
  csrAPI: {
    clients: { list: jest.fn(), onboard: jest.fn(), setAccess: jest.fn(), resetPassword: jest.fn(), setYears: jest.fn() },
    branding: {
      getAll: jest.fn(), create: jest.fn(), update: jest.fn(), delete: jest.fn(), saveWithImages: jest.fn(),
    },
    projects: { getAll: jest.fn() },
  },
  brandImageUrl: () => '',
}));

const { csrAPI } = require('../../services/api');

const GRANT = { id: 1, name: 'Football for All', clientName: 'Vardhman Steel' };
const BRANDING = {
  id: 4, projectId: 1, slug: 'vardhman-steel', displayName: 'Vardhman Steel',
  logoUrl: '', loginImageUrl: '', primaryColor: '', secondaryColor: '', isActive: true,
};

beforeEach(() => {
  jest.clearAllMocks();
  csrAPI.clients.list.mockResolvedValue([]);
  csrAPI.projects.getAll.mockResolvedValue([GRANT]);
  csrAPI.branding.getAll.mockResolvedValue([]);
});

test('onboarding the first funder reloads Portal branding, which then shows the new row', async () => {
  csrAPI.clients.onboard.mockImplementation(async () => {
    csrAPI.branding.getAll.mockResolvedValue([BRANDING]);
    return { success: true, clientUser: { id: 7, projectId: 1, portalPath: '/client/vardhman-steel/login' } };
  });
  render(<CSRGrantFunderTab projectId={1} />);
  expect(await screen.findByText('No branding for this grant yet')).toBeInTheDocument();

  fireEvent.click(screen.getByRole('button', { name: /Onboard Funder/ }));
  fireEvent.change(screen.getByLabelText('First Name'), { target: { value: 'Asha' } });
  fireEvent.change(screen.getByLabelText('Email'), { target: { value: 'sanskriti@vs.com' } });
  fireEvent.change(screen.getByLabelText('Initial Password'), { target: { value: 'Start-Pass-2026' } });
  fireEvent.click(screen.getByRole('button', { name: 'Create Funder' }));

  expect(await screen.findByText('/client/vardhman-steel/login', { selector: '.setrow-s' })).toBeInTheDocument();
  expect(screen.queryByText('No branding for this grant yet')).not.toBeInTheDocument();
  expect(screen.queryByRole('button', { name: /^new$/i })).not.toBeInTheDocument();
  expect(screen.getByText('Send these to the funder')).toBeInTheDocument();
});

test('a refused onboarding does not reload the branding', async () => {
  const err = new Error('Bad request');
  err.response = { status: 400, data: { errors: { email: ['Already in use.'] } } };
  csrAPI.clients.onboard.mockRejectedValue(err);
  render(<CSRGrantFunderTab projectId={1} />);
  await screen.findByText('No branding for this grant yet');
  const loadsBefore = csrAPI.branding.getAll.mock.calls.length;

  fireEvent.click(screen.getByRole('button', { name: /Onboard Funder/ }));
  fireEvent.change(screen.getByLabelText('First Name'), { target: { value: 'Asha' } });
  fireEvent.change(screen.getByLabelText('Email'), { target: { value: 'sanskriti@vs.com' } });
  fireEvent.change(screen.getByLabelText('Initial Password'), { target: { value: 'Start-Pass-2026' } });
  fireEvent.click(screen.getByRole('button', { name: 'Create Funder' }));

  expect(await screen.findByText('Already in use.')).toBeInTheDocument();
  await waitFor(() => expect(csrAPI.branding.getAll.mock.calls.length).toBe(loadsBefore));
});
