// 26 Aug review, 03:52-05:31: the grant must not say a trial "runs under" it.
// "Following trials will be conducted on this project", read in the order the
// client gave: the funder first, then the description, then the trials. A
// grant that is Closed, or whose end date has passed, says it in past tense.
import React from 'react';
import { render, screen, fireEvent, waitFor, act } from '@testing-library/react';
import '@testing-library/jest-dom';
import CSRProjectDetailPage from './CSRProjectDetailPage';

jest.mock('react-router-dom', () => ({
  __esModule: true,
  useParams: () => ({ id: '42' }),
  useNavigate: () => jest.fn(),
  useLocation: () => ({ pathname: '/csr/42', state: null }),
}), { virtual: true });

jest.mock('../../services/api', () => ({
  csrAPI: {
    workOrders: { getAll: () => Promise.resolve([]) },
    projects: { getById: jest.fn() },
    activities: { getAll: jest.fn() },
    reports: { getAll: jest.fn() },
    contacts: { getAll: jest.fn() },
    activityTypes: { getAll: jest.fn() },
    expenseTags: { getAll: jest.fn() },
    athletes: { getAll: jest.fn() },
    grantTrials: jest.fn(),
  },
}));

let mockCanEdit = false;
jest.mock('../../auth/useGrants', () => ({
  __esModule: true,
  default: () => ({
    isSuper: false, canView: (m) => m === 'csr', canEdit: () => mockCanEdit, permsLoading: false,
  }),
}));

jest.mock('../../utils/certificatePdf', () => ({ downloadCertificatePdf: jest.fn() }));

const { csrAPI } = require('../../services/api');

const HEADING = 'Following trials will be conducted on this project';
const PAST_HEADING = 'Trials conducted on this project';

const GRANT = {
  id: 42,
  name: 'Test project',
  clientName: 'BDSA',
  projectRefId: 5,
  ttaProjectName: 'TTF Trials',
  season: 'Season 6',
  description: 'Football trials for girls in rural Bihar.',
  sanctionedAmount: '500000.00',
  status: 'Active',
};

const TRIAL = {
  id: 9,
  trialName: 'Ranchi Trial',
  trialCode: 'TRL-S6-TTF-001',
  season: 'Season 6',
  status: 'Active',
  cityCount: 79,
  grantCityCount: 2,
  firstCityDate: '2026-11-01',
  lastCityDate: '2026-11-03',
};

beforeEach(() => {
  jest.clearAllMocks();
  mockCanEdit = false;
  csrAPI.projects.getById.mockResolvedValue(GRANT);
  csrAPI.activities.getAll.mockResolvedValue([]);
  csrAPI.reports.getAll.mockResolvedValue([]);
  csrAPI.contacts.getAll.mockResolvedValue([]);
  csrAPI.activityTypes.getAll.mockResolvedValue([]);
  csrAPI.expenseTags.getAll.mockResolvedValue([]);
  csrAPI.athletes.getAll.mockResolvedValue([]);
  csrAPI.grantTrials.mockResolvedValue([TRIAL]);
});

test('the section heading is the client\'s sentence, exactly', async () => {
  render(<CSRProjectDetailPage />);
  const heading = await screen.findByRole('heading', { name: HEADING });
  expect(heading).toHaveTextContent(new RegExp(`^${HEADING}$`));
  expect(screen.queryByText(/runs under/i)).not.toBeInTheDocument();
});

test('the trials are fetched for this grant id', async () => {
  render(<CSRProjectDetailPage />);
  await screen.findByText('Ranchi Trial');
  expect(csrAPI.grantTrials).toHaveBeenCalledTimes(1);
  expect(csrAPI.grantTrials).toHaveBeenCalledWith(42);
});

test('lists each trial with its code, season, status and cities', async () => {
  render(<CSRProjectDetailPage />);
  expect(await screen.findByText('Ranchi Trial')).toBeInTheDocument();
  expect(screen.getByText('TRL-S6-TTF-001')).toBeInTheDocument();
  expect(screen.getByText('2 of 79 cities')).toBeInTheDocument();
  expect(screen.getAllByText('Season 6').length).toBeGreaterThan(0);
  expect(screen.getAllByText('Active').length).toBeGreaterThan(0);
});

test('reads funder, then description, then the trials', async () => {
  render(<CSRProjectDetailPage />);
  const heading = await screen.findByRole('heading', { name: HEADING });
  const funder = screen.getByRole('heading', { name: 'BDSA' });
  const description = screen.getByText(GRANT.description);
  const follows = (a, b) => Boolean(a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING);
  expect(follows(funder, description)).toBe(true);
  expect(follows(description, heading)).toBe(true);
});

test('an unlinked grant says to link it, and does not call the API', async () => {
  csrAPI.projects.getById.mockResolvedValue({ ...GRANT, projectRefId: null, ttaProjectName: '' });
  render(<CSRProjectDetailPage />);
  expect(
    await screen.findByText('Link this grant to a TTA project to list its trials'),
  ).toBeInTheDocument();
  expect(csrAPI.grantTrials).not.toHaveBeenCalled();
});

test('a linked grant with no trials says so, naming the project', async () => {
  csrAPI.grantTrials.mockResolvedValue([]);
  render(<CSRProjectDetailPage />);
  expect(
    await screen.findByText('No trials found for TTF Trials · Season 6'),
  ).toBeInTheDocument();
});

test('a failed load is an error with a retry, never "no trials"', async () => {
  csrAPI.grantTrials.mockRejectedValueOnce(new Error('Server error'));
  render(<CSRProjectDetailPage />);
  const alert = await screen.findByText(/Could not load the trials for this grant/);
  expect(alert).toBeInTheDocument();
  expect(screen.queryByText(/No trials found/)).not.toBeInTheDocument();

  fireEvent.click(screen.getByRole('button', { name: 'Retry' }));
  expect(await screen.findByText('Ranchi Trial')).toBeInTheDocument();
  expect(csrAPI.grantTrials).toHaveBeenCalledTimes(2);
});

test('while loading it says loading, not "no trials"', async () => {
  csrAPI.grantTrials.mockReturnValue(new Promise(() => {}));
  render(<CSRProjectDetailPage />);
  // Settle every update the request triggered, so this is the state the
  // screen holds while the request is outstanding, not a passing frame.
  await waitFor(() => expect(csrAPI.grantTrials).toHaveBeenCalled());
  await act(() => Promise.resolve());
  expect(screen.getByText('Loading trials…')).toBeInTheDocument();
  expect(screen.queryByText(/No trials found/)).not.toBeInTheDocument();
});

test('a grant with no season says every season is listed', async () => {
  csrAPI.projects.getById.mockResolvedValue({ ...GRANT, season: '' });
  render(<CSRProjectDetailPage />);
  await waitFor(() => expect(csrAPI.grantTrials).toHaveBeenCalled());
  expect(await screen.findByText(/no season set, so trials from every season/)).toBeInTheDocument();
});

test('D-019: names the cities this grant funds', async () => {
  csrAPI.projects.getById.mockResolvedValue({
    ...GRANT, cities: [{ id: 1, cityName: 'Pune' }, { id: 2, cityName: 'Wardha' }],
  });
  render(<CSRProjectDetailPage />);
  expect(await screen.findByText('Cities this grant funds: Pune, Wardha')).toBeInTheDocument();
});

test('D-022: a held city that left the project or season in TTA is marked', async () => {
  csrAPI.projects.getById.mockResolvedValue({
    ...GRANT,
    cities: [{ id: 1, cityName: 'Pune' }, { id: 2, cityName: 'Wardha' }],
    staleCityIds: [2],
  });
  render(<CSRProjectDetailPage />);
  expect(await screen.findByText(
    'Cities this grant funds: Pune, Wardha (no longer in this project/season)',
  )).toBeInTheDocument();
});

test('D-019: a linked grant with no cities says None to a viewer, with nothing to do about it', async () => {
  render(<CSRProjectDetailPage />);
  expect(await screen.findByText('No cities recorded for this grant.')).toBeInTheDocument();
  expect(screen.queryByText(/Pick the cities/)).not.toBeInTheDocument();
});

test('D-019: a linked grant with no cities tells an editor where to pick them', async () => {
  mockCanEdit = true;
  csrAPI.projects.getById.mockResolvedValue({ ...GRANT, cities: [] });
  render(<CSRProjectDetailPage />);
  expect(await screen.findByText('No cities recorded for this grant. Pick the cities on Edit grant.'))
    .toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Edit grant' })).toBeInTheDocument();
});

test('D-019: an unlinked grant has no cities line at all', async () => {
  mockCanEdit = true;
  csrAPI.projects.getById.mockResolvedValue({ ...GRANT, projectRefId: null, ttaProjectName: '' });
  render(<CSRProjectDetailPage />);
  await screen.findByText('Link this grant to a TTA project to list its trials');
  expect(screen.queryByText(/Cities this grant funds/)).not.toBeInTheDocument();
});

test.each([
  ['a Closed grant', { status: 'Closed' }],
  ['a grant whose end date has passed', { endDate: '2020-03-31' }],
])('%s says the trials were conducted', async (_label, change) => {
  csrAPI.projects.getById.mockResolvedValue({ ...GRANT, ...change });
  render(<CSRProjectDetailPage />);
  expect(await screen.findByRole('heading', { name: PAST_HEADING })).toBeInTheDocument();
  expect(screen.queryByRole('heading', { name: HEADING })).not.toBeInTheDocument();
});

test('an Active grant ending in the future keeps the future tense', async () => {
  csrAPI.projects.getById.mockResolvedValue({ ...GRANT, endDate: '2999-03-31' });
  render(<CSRProjectDetailPage />);
  expect(await screen.findByRole('heading', { name: HEADING })).toBeInTheDocument();
});
