// The expense-tag form is a page now, not a dialog. It is create-only — no
// :id route exists because the server keeps a tag audit-bound and write-once,
// which the modal it replaces already respected (it never loaded an existing
// tag either). Coverage focuses on the ?project= guard, validation, and the
// one fact that must never regress: paymentId is always null from this
// surface, because this form records typed figures only.
import React from 'react';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import CSRExpenseTagFormPage from './CSRExpenseTagFormPage';

const mockNavigate = jest.fn();
let mockSearch = new URLSearchParams();

jest.mock('react-router-dom', () => ({
  __esModule: true,
  useNavigate: () => mockNavigate,
  useSearchParams: () => [mockSearch],
}), { virtual: true });

jest.mock('../../services/api', () => ({
  csrAPI: {
    expenseTags: { create: jest.fn() },
    // The page reads the grant's own period so it can refuse, before the save,
    // a date that falls outside it.
    projects: { getById: jest.fn() },
  },
}));

const { csrAPI } = require('../../services/api');

const GRANT = { id: 11, name: 'Grassroots Football', startDate: '2025-04-01', endDate: '2026-03-31' };

const SPENT_ON = '2025-09-10';

const setDate = async (value) => {
  await userEvent.clear(screen.getByLabelText(/expense date/i));
  await userEvent.type(screen.getByLabelText(/expense date/i), value);
};

beforeEach(() => {
  jest.clearAllMocks();
  mockSearch = new URLSearchParams();
  // Open-ended by default, so a test never depends on the clock falling
  // inside a fixed period.
  csrAPI.projects.getById.mockResolvedValue({ ...GRANT, endDate: null });
});

test('without ?project= it stops rather than posting an orphan tag', async () => {
  render(<CSRExpenseTagFormPage />);
  expect(await screen.findByText(/no grant selected/i)).toBeInTheDocument();
  expect(screen.queryByLabelText(/amount/i)).toBeNull();
});

describe('with a grant in the query param', () => {
  beforeEach(() => { mockSearch = new URLSearchParams({ project: '11' }); });

  test('will not save without an amount', async () => {
    render(<CSRExpenseTagFormPage />);
    await userEvent.click(screen.getByRole('button', { name: /tag/i }));
    expect(csrAPI.expenseTags.create).not.toHaveBeenCalled();
  });

  test('a non-numeric amount is rejected the same as a blank one', async () => {
    render(<CSRExpenseTagFormPage />);
    await userEvent.type(screen.getByLabelText(/amount/i), 'abc');
    await userEvent.click(screen.getByRole('button', { name: /tag/i }));
    expect(csrAPI.expenseTags.create).not.toHaveBeenCalled();
    expect(await screen.findByText(/enter an amount/i)).toBeInTheDocument();
  });

  test('paymentId is always null, never taken from anywhere on this page', async () => {
    csrAPI.expenseTags.create.mockResolvedValue({});
    render(<CSRExpenseTagFormPage />);

    await userEvent.type(screen.getByLabelText(/amount/i), '180000');
    await userEvent.type(screen.getByLabelText(/note/i), 'Pending clearance');
    await setDate(SPENT_ON);
    await userEvent.click(screen.getByRole('button', { name: /tag/i }));

    await waitFor(() => expect(csrAPI.expenseTags.create).toHaveBeenCalled());
    const payload = csrAPI.expenseTags.create.mock.calls[0][0];
    expect(payload.paymentId).toBeNull();
    expect(payload.manualAmount).toBe('180000');
    expect(payload.note).toBe('Pending clearance');
    expect(payload.projectId).toBe(11);
    expect(mockNavigate).toHaveBeenCalledWith(
      '/csr/11', { state: { saved: 'Expense tagged.', tab: 6 } },
    );
  });

  test('the expense date starts blank and a blank date is refused on submit', async () => {
    render(<CSRExpenseTagFormPage />);
    await waitFor(() => expect(csrAPI.projects.getById).toHaveBeenCalledWith(11));

    expect(screen.getByLabelText(/expense date/i)).toHaveValue('');
    await userEvent.type(screen.getByLabelText(/amount/i), '5000');
    await userEvent.click(screen.getByRole('button', { name: /^tag$/i }));

    expect(await screen.findByText('Enter the date this expense was incurred')).toBeInTheDocument();
    expect(csrAPI.expenseTags.create).not.toHaveBeenCalled();
  });

  test('a grant that has ended opens without a period error', async () => {
    csrAPI.projects.getById.mockResolvedValue(GRANT);
    render(<CSRExpenseTagFormPage />);
    await waitFor(() => expect(csrAPI.projects.getById).toHaveBeenCalled());
    await screen.findByText(/when the money was spent/i);

    expect(screen.queryByText(/must fall within the grant period/i)).toBeNull();
    expect(screen.getByLabelText(/expense date/i)).toHaveAttribute('aria-invalid', 'false');
  });

  test('a date the operator sets is what gets sent, not the day they typed it', async () => {
    csrAPI.expenseTags.create.mockResolvedValue({});
    render(<CSRExpenseTagFormPage />);
    await waitFor(() => expect(csrAPI.projects.getById).toHaveBeenCalled());

    await userEvent.type(screen.getByLabelText(/amount/i), '5000');
    await setDate(SPENT_ON);
    await userEvent.click(screen.getByRole('button', { name: /^tag$/i }));

    await waitFor(() => expect(csrAPI.expenseTags.create).toHaveBeenCalled());
    expect(csrAPI.expenseTags.create.mock.calls[0][0].expenseDate).toBe(SPENT_ON);
  });

  test('a date outside the grant period is refused inline and not saved', async () => {
    // Owner, 8 Oct 2026: "do not let them take past dates".
    csrAPI.projects.getById.mockResolvedValue(GRANT);
    csrAPI.expenseTags.create.mockResolvedValue({});
    render(<CSRExpenseTagFormPage />);
    await waitFor(() => expect(csrAPI.projects.getById).toHaveBeenCalled());

    await userEvent.type(screen.getByLabelText(/amount/i), '5000');
    await userEvent.clear(screen.getByLabelText(/expense date/i));
    await userEvent.type(screen.getByLabelText(/expense date/i), '2024-01-01');

    expect(await screen.findByText(
      'The expense date must fall within the grant period (2025-04-01 to 2026-03-31).',
    )).toBeInTheDocument();
    expect(screen.getByLabelText(/expense date/i)).toHaveAttribute('aria-invalid', 'true');
    await userEvent.click(screen.getByRole('button', { name: /^tag$/i }));
    expect(csrAPI.expenseTags.create).not.toHaveBeenCalled();

    // The last day of the grant is inside it.
    await userEvent.clear(screen.getByLabelText(/expense date/i));
    await userEvent.type(screen.getByLabelText(/expense date/i), '2026-03-31');
    expect(screen.queryByText(/must fall within the grant period/i)).toBeNull();
    await userEvent.click(screen.getByRole('button', { name: /^tag$/i }));
    await waitFor(() => expect(csrAPI.expenseTags.create).toHaveBeenCalled());
  });

  test('a grant whose period will not load does not block tagging', async () => {
    csrAPI.projects.getById.mockRejectedValue(new Error('403'));
    csrAPI.expenseTags.create.mockResolvedValue({});
    render(<CSRExpenseTagFormPage />);

    await userEvent.type(screen.getByLabelText(/amount/i), '5000');
    await setDate(SPENT_ON);
    await userEvent.click(screen.getByRole('button', { name: /^tag$/i }));
    await waitFor(() => expect(csrAPI.expenseTags.create).toHaveBeenCalled());
    expect(screen.queryByText(/must fall within the grant period/i)).toBeNull();
  });

  test('a Closed grant refuses up front with the server\'s own message and offers no Tag', async () => {
    csrAPI.projects.getById.mockResolvedValue({ ...GRANT, status: 'Closed' });
    render(<CSRExpenseTagFormPage />);

    expect(await screen.findByText(
      'This grant is Closed and its certificate is frozen. Reopen the grant to change its expenses.',
    )).toBeInTheDocument();
    expect(screen.queryByLabelText(/amount/i)).toBeNull();
    expect(screen.queryByRole('button', { name: /^tag$/i })).toBeNull();
    await userEvent.click(screen.getByRole('button', { name: 'Back to grant' }));
    expect(mockNavigate).toHaveBeenCalledWith('/csr/11', { state: { tab: 6 } });
    expect(csrAPI.expenseTags.create).not.toHaveBeenCalled();
  });

  test('unchanged: an Active grant still offers the form', async () => {
    csrAPI.projects.getById.mockResolvedValue({ ...GRANT, status: 'Active' });
    render(<CSRExpenseTagFormPage />);
    await waitFor(() => expect(csrAPI.projects.getById).toHaveBeenCalled());
    expect(screen.getByLabelText(/amount/i)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /^tag$/i })).toBeInTheDocument();
    expect(screen.queryByText(/This grant is Closed/)).toBeNull();
  });

  test('cancel leaves for the grant without saving', async () => {
    render(<CSRExpenseTagFormPage />);
    await userEvent.click(screen.getByRole('button', { name: /cancel/i }));
    expect(csrAPI.expenseTags.create).not.toHaveBeenCalled();
    expect(mockNavigate).toHaveBeenCalledWith('/csr/11', { state: { tab: 6 } });
  });
});

describe('the expense amount', () => {
  beforeEach(() => { mockSearch = new URLSearchParams({ project: '11' }); });

  test.each(['0', '-100'])('%s is refused before anything is sent', async (amount) => {
    render(<CSRExpenseTagFormPage />);
    await userEvent.type(screen.getByLabelText(/amount/i), amount);
    await userEvent.click(screen.getByRole('button', { name: /tag/i }));
    expect(await screen.findByText('The expense amount must be more than ₹0.')).toBeInTheDocument();
    expect(csrAPI.expenseTags.create).not.toHaveBeenCalled();
  });

  test('a small positive amount still saves', async () => {
    csrAPI.expenseTags.create.mockResolvedValue({});
    render(<CSRExpenseTagFormPage />);
    await userEvent.type(screen.getByLabelText(/amount/i), '0.5');
    await setDate(SPENT_ON);
    await userEvent.click(screen.getByRole('button', { name: /tag/i }));
    await waitFor(() => expect(csrAPI.expenseTags.create).toHaveBeenCalled());
  });
});
