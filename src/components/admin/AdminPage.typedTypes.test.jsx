// D-040: the report type and the certificate type are typed on the CSR screens,
// so Admin > CSR no longer holds a list for either.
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
}));

const { configAPI } = require('../../services/api');
const AdminPage = require('./AdminPage').default;

beforeEach(() => {
  configAPI.getByCategory.mockImplementation((category) =>
    Promise.resolve(
      category === 'csr_funder' ? [{ id: 7, value: 'Acme Foundation', comment: '' }] : []
    )
  );
  localStorage.clear();
  jest.spyOn(console, 'error').mockImplementation(() => {});
});

afterEach(() => {
  console.error.mockRestore();
});

test('the CSR section has no Report Types or Utilisation Certificate Types list', async () => {
  render(<AdminPage />);
  fireEvent.click(screen.getByText('CSR'));
  await screen.findByText('Acme Foundation');

  expect(screen.getByText('Funder Organisations')).toBeInTheDocument();
  expect(screen.queryByText('Report Types')).not.toBeInTheDocument();
  expect(screen.queryByText('Utilisation Certificate Types')).not.toBeInTheDocument();
});

test('Admin no longer loads either list', async () => {
  render(<AdminPage />);
  fireEvent.click(screen.getByText('CSR'));
  await screen.findByText('Acme Foundation');

  const asked = configAPI.getByCategory.mock.calls.map(([c]) => c);
  expect(asked).toContain('csr_funder');
  expect(asked).not.toContain('report_type');
  expect(asked).not.toContain('utilisation_type');
});
