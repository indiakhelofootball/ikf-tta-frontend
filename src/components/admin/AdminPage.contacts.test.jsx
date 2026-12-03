// D-044 (owner, 3 Dec 2026): contacts moved from Admin > CSR to CSR >
// Contacts. Admin no longer shows the panel or reads the people list.
import React from 'react';
import { render, screen, fireEvent } from '@testing-library/react';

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
    activityTypes: { getAll: jest.fn() },
    people: { getAll: jest.fn() },
  },
}));

const { configAPI, csrAPI } = require('../../services/api');
const AdminPage = require('./AdminPage').default;

beforeEach(() => {
  configAPI.getByCategory.mockResolvedValue([]);
  csrAPI.activityTypes.getAll.mockResolvedValue([]);
  csrAPI.people.getAll.mockResolvedValue({ results: [{ id: 5, name: 'Asha Rao', isActive: true }] });
  localStorage.clear();
});

test('Admin > CSR has no Contacts panel and never reads the people list', async () => {
  render(<AdminPage />);
  fireEvent.click(screen.getByText('CSR'));
  expect(await screen.findByText('Activity Types')).toBeInTheDocument();

  expect(screen.queryByText('Contacts')).not.toBeInTheDocument();
  expect(screen.queryByText('Add New Person')).not.toBeInTheDocument();
  expect(screen.queryByLabelText('Filter contacts')).not.toBeInTheDocument();
  expect(screen.queryByText('Asha Rao')).not.toBeInTheDocument();
  expect(csrAPI.people.getAll).not.toHaveBeenCalled();
});
