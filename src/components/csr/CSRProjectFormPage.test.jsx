// The grant form is a page now, not a dialog. These replace the four tests that
// lived on CSRProjectModal — the validation and payload assertions still matter
// and were the only coverage the save path had — plus the parts that only exist
// because it became a page: it loads its own record from the :id in the URL, it
// has to refuse to render a blank form when that load fails, and it leaves by
// navigating rather than by calling a prop.
import React from 'react';
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import CSRProjectFormPage from './CSRProjectFormPage';

const mockNavigate = jest.fn();
let mockParams = {};
let mockLocation = { state: null };

jest.mock('react-router-dom', () => ({
  __esModule: true,
  useNavigate: () => mockNavigate,
  useParams: () => mockParams,
  useLocation: () => mockLocation,
}), { virtual: true });

jest.mock('../../services/api', () => ({
  csrAPI: {
    projects: {
      getById: jest.fn(),
      create: jest.fn(),
      update: jest.fn(),
    },
    grantCityOptions: jest.fn(),
  },
  configAPI: { getByCategory: jest.fn() },
}));

// The shared cache as it stood at login: stale on purpose. Each list still
// holds an entry Admin has retired and lacks one added since, so a form that
// read it instead of the server would show the wrong choices.
jest.mock('../../utils/adminStorage', () => ({
  getProjectNames: () => [{ id: 7, name: 'Khelo Girls — Chhattisgarh' }, { id: 8, name: 'Retired Project' }],
  getSeasons: () => [{ id: 10, name: 'Season 1' }, { id: 11, name: 'Season 5' }, { id: 12, name: 'Retired Season' }],
  getFunderOrganisations: () => [
    { id: 21, name: 'Tata Trusts' }, { id: 22, name: 'Vardhman' }, { id: 23, name: 'Retired Funder' },
  ],
}));

jest.mock('../../hooks/useConfigVersion', () => ({ __esModule: true, default: () => 0 }));

const { csrAPI, configAPI } = require('../../services/api');

const SERVER_LISTS = {
  project_name: [{ id: 7, value: 'Khelo Girls — Chhattisgarh' }],
  season: [{ id: 10, value: 'Season 1' }, { id: 11, value: 'Season 5' }],
  csr_funder: [{ id: 21, value: 'Tata Trusts' }, { id: 22, value: 'Vardhman' }],
};
const serverLists = (category) => Promise.resolve(SERVER_LISTS[category] || []);

// Save opens only once every Admin list on the form has arrived.
const listsLoaded = () => waitFor(() => expect(screen.getByRole('button', { name: /^save$/i })).toBeEnabled());

// The funder is picked from Admin's list (D-037), never typed.
const pickFunder = async (name) => {
  await waitFor(() => expect(screen.getByLabelText(/client \/ funder/i)).toBeEnabled());
  await userEvent.click(screen.getByLabelText(/client \/ funder/i));
  await userEvent.click(screen.getByRole('option', { name }));
};

const GRANT = {
  id: 11,
  name: 'Grassroots Football — Maharashtra',
  funderId: 21,
  clientName: 'Tata Trusts',
  sanctionedAmount: '2500000.00',
  startDate: '2026-04-05',
  endDate: '2027-04-05',
  status: 'Active',
  description: 'Under-16 talent identification across six districts.',
  projectRefId: 7,
  season: 'Season 6',
};

beforeEach(() => {
  jest.clearAllMocks();
  mockParams = {};
  mockLocation = { state: null };
  csrAPI.grantCityOptions.mockResolvedValue([]);
  configAPI.getByCategory.mockImplementation(serverLists);
});

describe('creating a grant', () => {
  test('will not save without the three fields the record cannot exist without', async () => {
    render(<CSRProjectFormPage />);
    await listsLoaded();

    await userEvent.click(screen.getByRole('button', { name: /save/i }));

    expect(csrAPI.projects.create).not.toHaveBeenCalled();
    expect(await screen.findAllByText(/required|enter an amount/i)).not.toHaveLength(0);
  });

test('the season is asked beside the project, because together they are one identity', async () => {
    render(<CSRProjectFormPage />);
    await listsLoaded();

    // In TTA a project IS the pair (name, season) — TrialWizard refuses to
    // submit without both, and rejects a duplicate on the pair. A CSR grant
    // naming only "IKF Trials" names two different projects, so the pair is
    // collected together here too.
    const season = screen.getByLabelText(/season/i);
    const options = within(season).getAllByRole('option').map((o) => o.textContent);
    expect(options).toEqual(['None', 'Season 1', 'Season 5']);
  });

  test('sends the trimmed payload and leaves for the list', async () => {

    csrAPI.projects.create.mockResolvedValue({});
    render(<CSRProjectFormPage />);

    await userEvent.type(screen.getByLabelText(/project name/i), '  Khelo Girls  ');
    await pickFunder('Tata Trusts');
    await userEvent.type(screen.getByLabelText(/sanctioned amount/i), '1200000');
    await userEvent.click(screen.getByRole('button', { name: /save/i }));

    await waitFor(() => expect(csrAPI.projects.create).toHaveBeenCalled());
    const payload = csrAPI.projects.create.mock.calls[0][0];
    expect(payload.name).toBe('Khelo Girls');
    expect(payload.funderId).toBe(21);
    expect(payload).not.toHaveProperty('clientName');
    // Never asked for, always sent. A grant recorded before the field was
    // dropped must not be blanked by an unrelated edit.
    expect(payload).toHaveProperty('season');
    // The confirmation rides in navigation state: the page that reports the
    // save is not the page that performed it.
    expect(mockNavigate).toHaveBeenCalledWith(
      '/csr/projects', { state: { saved: 'Project created.' } },
    );
  });

  test('will not save without a funder, and says where funders come from', async () => {
    render(<CSRProjectFormPage />);
    await listsLoaded();
    expect(screen.getByText('Added in Admin > CSR > Funder Organisations, by an admin.')).toBeInTheDocument();

    await userEvent.type(screen.getByLabelText(/project name/i), 'Khelo Girls');
    await userEvent.type(screen.getByLabelText(/sanctioned amount/i), '1200000');
    await userEvent.click(screen.getByRole('button', { name: /save/i }));

    expect(await screen.findByText('Pick the funder.')).toBeInTheDocument();
    expect(screen.getByLabelText(/client \/ funder/i)).toHaveAttribute('aria-invalid', 'true');
    expect(csrAPI.projects.create).not.toHaveBeenCalled();

    await pickFunder('Vardhman');
    expect(screen.queryByText('Pick the funder.')).toBeNull();
    await userEvent.click(screen.getByRole('button', { name: /save/i }));
    await waitFor(() => expect(csrAPI.projects.create).toHaveBeenCalled());
    expect(csrAPI.projects.create.mock.calls[0][0].funderId).toBe(22);
  });

  test('a funder cannot be typed in as a new one', async () => {
    render(<CSRProjectFormPage />);
    await listsLoaded();
    await userEvent.type(screen.getByLabelText(/client \/ funder/i), 'Brand New Corp');
    expect(screen.getByText('No funder matches.')).toBeInTheDocument();
    expect(screen.queryByRole('option', { name: /add/i })).toBeNull();
  });

  test('an end date before the start date is named inline and blocks the save', async () => {
    csrAPI.projects.create.mockResolvedValue({});
    render(<CSRProjectFormPage />);

    await userEvent.type(screen.getByLabelText(/project name/i), 'Khelo Girls');
    await pickFunder('Tata Trusts');
    await userEvent.type(screen.getByLabelText(/sanctioned amount/i), '1200000');
    fireEvent.change(screen.getByLabelText(/start date/i), { target: { value: '2026-04-05' } });
    fireEvent.change(screen.getByLabelText(/end date/i), { target: { value: '2026-04-01' } });

    expect(screen.getByText('End date must be on or after the start date.')).toBeInTheDocument();
    expect(screen.getByLabelText(/end date/i)).toHaveAttribute('aria-invalid', 'true');
    await userEvent.click(screen.getByRole('button', { name: /save/i }));
    expect(csrAPI.projects.create).not.toHaveBeenCalled();

    fireEvent.change(screen.getByLabelText(/end date/i), { target: { value: '2026-04-05' } });
    expect(screen.queryByText('End date must be on or after the start date.')).toBeNull();
    await userEvent.click(screen.getByRole('button', { name: /save/i }));
    await waitFor(() => expect(csrAPI.projects.create).toHaveBeenCalled());
  });
});

describe('editing a grant', () => {
  beforeEach(() => { mockParams = { id: '11' }; });

  test('loads the record named in the URL and fills the form from it', async () => {
    csrAPI.projects.getById.mockResolvedValue(GRANT);
    render(<CSRProjectFormPage />);

    await waitFor(() => expect(csrAPI.projects.getById).toHaveBeenCalledWith('11'));
    expect(await screen.findByDisplayValue('Grassroots Football — Maharashtra')).toBeInTheDocument();
    expect(screen.getByDisplayValue('Tata Trusts')).toBeInTheDocument();
  });

  test('a funder since removed in Admin still shows on its grant and is sent back', async () => {
    csrAPI.projects.getById.mockResolvedValue({ ...GRANT, funderId: 99, clientName: 'Old Funder Ltd' });
    csrAPI.projects.update.mockResolvedValue({});
    render(<CSRProjectFormPage />);

    expect(await screen.findByDisplayValue('Old Funder Ltd')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: /save/i }));
    await waitFor(() => expect(csrAPI.projects.update).toHaveBeenCalled());
    expect(csrAPI.projects.update.mock.calls[0][1].funderId).toBe(99);
  });

  test('carries season through an edit that never showed it', async () => {
    csrAPI.projects.getById.mockResolvedValue(GRANT);
    csrAPI.projects.update.mockResolvedValue({});
    render(<CSRProjectFormPage />);

    await screen.findByDisplayValue('Tata Trusts');
    await userEvent.click(screen.getByRole('button', { name: /save/i }));

    await waitFor(() => expect(csrAPI.projects.update).toHaveBeenCalled());
    const [id, payload] = csrAPI.projects.update.mock.calls[0];
    expect(id).toBe('11');
    expect(payload.season).toBe('Season 6');
    expect(mockNavigate).toHaveBeenCalledWith(
      '/csr/projects', { state: { saved: 'Project updated.' } },
    );
  });

  test('a stored season absent from the catalogue still renders as itself', async () => {
    csrAPI.projects.getById.mockResolvedValue(GRANT);
    render(<CSRProjectFormPage />);

    // GRANT carries 'Season 6'; the mocked catalogue offers only Season 1 and 5.
    // Without the fallback the select falls through to '' and an unrelated edit
    // silently blanks a real value.
    await waitFor(() => expect(screen.getByLabelText(/season/i)).toHaveValue('Season 6'));
  });


  test('a record that will not load stops, rather than offering an empty form', async () => {
    csrAPI.projects.getById.mockRejectedValue(new Error('404'));
    render(<CSRProjectFormPage />);

    await waitFor(() => expect(csrAPI.projects.getById).toHaveBeenCalled());
    // An empty form here would look like "new grant" and a save would silently
    // create a duplicate instead of editing the one that was asked for.
    expect(screen.queryByLabelText(/project name/i)).toBeNull();
    expect(csrAPI.projects.create).not.toHaveBeenCalled();
  });

  test('a failed save keeps the operator on the page with the reason', async () => {
    csrAPI.projects.getById.mockResolvedValue(GRANT);
    csrAPI.projects.update.mockRejectedValue(new Error('Sanctioned amount is not a number'));
    render(<CSRProjectFormPage />);

    await screen.findByDisplayValue('Tata Trusts');
    await userEvent.click(screen.getByRole('button', { name: /save/i }));

    expect(await screen.findByRole('alert')).toHaveTextContent(/not a number/i);
    expect(mockNavigate).not.toHaveBeenCalled();
  });
});

describe('the completion bar', () => {
  test('counts the required fields as they are filled, and only those', async () => {
    render(<CSRProjectFormPage />);

    const bar = screen.getByRole('progressbar');
    expect(bar).toHaveAttribute('aria-valuemax', '5');
    expect(bar).toHaveAttribute('aria-valuenow', '0');

    await userEvent.type(screen.getByLabelText(/project name/i), 'Khelo Girls');
    await waitFor(() => expect(screen.getByRole('progressbar')).toHaveAttribute('aria-valuenow', '1'));

    // Description is not tracked — it is not a field a funder queries a grant
    // over, and counting it would make the bar unreachable on a real record.
    await userEvent.type(screen.getByLabelText(/description/i), 'Six districts.');
    expect(screen.getByRole('progressbar')).toHaveAttribute('aria-valuenow', '1');
  });

  test('a non-numeric amount does not count as filled', async () => {
    render(<CSRProjectFormPage />);

    await userEvent.type(screen.getByLabelText(/sanctioned amount/i), 'abc');
    expect(screen.getByRole('progressbar')).toHaveAttribute('aria-valuenow', '0');
  });
});

test('cancel leaves without writing anything', async () => {
  render(<CSRProjectFormPage />);

  await userEvent.click(screen.getByRole('button', { name: /cancel/i }));

  expect(csrAPI.projects.create).not.toHaveBeenCalled();
  expect(csrAPI.projects.update).not.toHaveBeenCalled();
  // Leaving without saving must carry no message — and must not hand the click
  // event through as one, which is what a bare onClick={leave} would do.
  expect(mockNavigate).toHaveBeenCalledWith('/csr/projects', undefined);
});

describe('the sanctioned amount', () => {
  const create = async (amount) => {
    render(<CSRProjectFormPage />);
    await userEvent.type(screen.getByLabelText(/project name/i), 'Khelo Girls');
    await pickFunder('Tata Trusts');
    await userEvent.type(screen.getByLabelText(/sanctioned amount/i), amount);
    await userEvent.click(screen.getByRole('button', { name: /^save$/i }));
  };

  test('a negative amount is refused before anything is sent', async () => {
    await create('-100');
    expect(await screen.findByText("The sanctioned amount can't be negative.")).toBeInTheDocument();
    expect(csrAPI.projects.create).not.toHaveBeenCalled();
  });

  test('₹0 asks first, and Change amount sends nothing', async () => {
    await create('0');
    expect(await screen.findByText('The sanctioned amount is ₹0. Is that right?')).toBeInTheDocument();
    expect(csrAPI.projects.create).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole('button', { name: 'Change amount' }));
    await waitFor(() => expect(screen.queryByText('The sanctioned amount is ₹0. Is that right?')).toBeNull());
    expect(csrAPI.projects.create).not.toHaveBeenCalled();
  });

  test('₹0 saves once confirmed', async () => {
    csrAPI.projects.create.mockResolvedValue({});
    await create('0');
    await userEvent.click(await screen.findByRole('button', { name: 'Yes, save' }));
    await waitFor(() => expect(csrAPI.projects.create).toHaveBeenCalled());
    expect(csrAPI.projects.create.mock.calls[0][0].sanctionedAmount).toBe('0');
  });

  test('a positive amount saves without asking', async () => {
    csrAPI.projects.create.mockResolvedValue({});
    await create('1200000');
    await waitFor(() => expect(csrAPI.projects.create).toHaveBeenCalled());
    expect(screen.queryByText(/Is that right\?/)).toBeNull();
  });

  test('an already-saved ₹0 grant is not asked about again', async () => {
    mockParams = { id: '11' };
    csrAPI.projects.getById.mockResolvedValue({ ...GRANT, sanctionedAmount: '0.00' });
    csrAPI.projects.update.mockResolvedValue({});
    render(<CSRProjectFormPage />);
    await screen.findByDisplayValue('Grassroots Football — Maharashtra');
    await userEvent.click(screen.getByRole('button', { name: /^save$/i }));
    await waitFor(() => expect(csrAPI.projects.update).toHaveBeenCalled());
    expect(screen.queryByText(/Is that right\?/)).toBeNull();
  });
});

// D-018 owner answer: one switch per grant shows the funder its Cancelled and
// date-passed Planned activities. Off unless someone turns it on.
describe('show cancelled and overdue activities to the funder', () => {
  const SWITCH = /show cancelled and overdue activities to the funder/i;

  test('a new grant starts with it off and sends false', async () => {
    csrAPI.projects.create.mockResolvedValue({});
    render(<CSRProjectFormPage />);

    expect(screen.getByRole('switch', { name: SWITCH })).not.toBeChecked();
    await userEvent.type(screen.getByLabelText(/project name/i), 'Khelo Girls');
    await pickFunder('Tata Trusts');
    await userEvent.type(screen.getByLabelText(/sanctioned amount/i), '1200000');
    await userEvent.click(screen.getByRole('button', { name: /save/i }));
    await waitFor(() => expect(csrAPI.projects.create).toHaveBeenCalled());
    expect(csrAPI.projects.create.mock.calls[0][0].showHeldBackToFunder).toBe(false);
  });

  test('an edit shows the stored value and sends what the user set', async () => {
    mockParams = { id: '11' };
    csrAPI.projects.getById.mockResolvedValue({ ...GRANT, showHeldBackToFunder: true });
    csrAPI.projects.update.mockResolvedValue({});
    render(<CSRProjectFormPage />);

    const sw = await screen.findByRole('switch', { name: SWITCH });
    await waitFor(() => expect(sw).toBeChecked());
    await userEvent.click(sw);
    await userEvent.click(screen.getByRole('button', { name: /save/i }));
    await waitFor(() => expect(csrAPI.projects.update).toHaveBeenCalled());
    expect(csrAPI.projects.update.mock.calls[0][1].showHeldBackToFunder).toBe(false);
  });

  test('a grant saved before the switch existed reads as off', async () => {
    mockParams = { id: '11' };
    csrAPI.projects.getById.mockResolvedValue(GRANT);
    render(<CSRProjectFormPage />);

    await screen.findByDisplayValue('Tata Trusts');
    expect(screen.getByRole('switch', { name: SWITCH })).not.toBeChecked();
  });
});

describe('D-019: the grant picks the cities it funds', () => {
  const CITIES = [
    { id: 1, cityName: 'Pune', state: 'MH', trialId: 3, trialCode: 'S6' },
    { id: 2, cityName: 'Wardha', state: 'MH', trialId: 3, trialCode: 'S6' },
  ];

  const fillRequired = async () => {
    await userEvent.type(screen.getByLabelText(/project name/i), 'Vardhman');
    await pickFunder('Vardhman');
    await userEvent.type(screen.getByLabelText(/sanctioned amount/i), '500000');
  };

  test('no picker until a TTA project is chosen', () => {
    render(<CSRProjectFormPage />);
    expect(screen.queryByText(/cities this grant funds/i)).toBeNull();
    expect(csrAPI.grantCityOptions).not.toHaveBeenCalled();
  });

  test('a linked grant must pick at least one city, and sends the ones picked', async () => {
    csrAPI.grantCityOptions.mockResolvedValue(CITIES);
    csrAPI.projects.create.mockResolvedValue({ id: 1 });
    render(<CSRProjectFormPage />);
    await fillRequired();
    await userEvent.selectOptions(screen.getByLabelText(/tta project/i), '7');
    await userEvent.selectOptions(screen.getByLabelText(/season/i), 'Season 5');
    const pune = await screen.findByRole('checkbox', { name: 'Pune, MH' });
    expect(csrAPI.grantCityOptions).toHaveBeenLastCalledWith('7', 'Season 5');

    await userEvent.click(screen.getByRole('button', { name: /save/i }));
    expect(await screen.findByText('Pick the cities this grant funds.')).toBeInTheDocument();
    expect(csrAPI.projects.create).not.toHaveBeenCalled();

    await userEvent.click(pune);
    expect(screen.getByText('1 of 2 selected')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: /save/i }));
    await waitFor(() => expect(csrAPI.projects.create).toHaveBeenCalled());
    expect(csrAPI.projects.create.mock.calls[0][0].cityIds).toEqual([1]);
  });

  test('changing the season clears the cities picked', async () => {
    csrAPI.grantCityOptions.mockResolvedValue(CITIES);
    render(<CSRProjectFormPage />);
    await listsLoaded();
    await userEvent.selectOptions(screen.getByLabelText(/tta project/i), '7');
    await userEvent.click(await screen.findByRole('checkbox', { name: 'Pune, MH' }));
    expect(screen.getByText('1 of 2 selected')).toBeInTheDocument();
    await userEvent.selectOptions(screen.getByLabelText(/season/i), 'Season 1');
    expect(await screen.findByText('0 of 2 selected')).toBeInTheDocument();
  });

  test('a project and season with no trial cities says so, and does not block the save', async () => {
    csrAPI.projects.create.mockResolvedValue({ id: 1 });
    render(<CSRProjectFormPage />);
    await fillRequired();
    await userEvent.selectOptions(screen.getByLabelText(/tta project/i), '7');
    expect(await screen.findByText(/has no trial cities yet/i)).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: /save/i }));
    await waitFor(() => expect(csrAPI.projects.create).toHaveBeenCalled());
  });

  describe('a saved linked grant that holds no cities', () => {
    const NO_CITIES_LEFT = 'This grant has no cities left. Pick the cities it funds before saving.';

    beforeEach(() => {
      mockParams = { id: '11' };
      csrAPI.projects.getById.mockResolvedValue({ ...GRANT, cities: [] });
      csrAPI.grantCityOptions.mockResolvedValue(CITIES);
    });

    test('says so as the form opens, before any Save', async () => {
      render(<CSRProjectFormPage />);
      const warning = await screen.findByText(NO_CITIES_LEFT);
      expect(warning).toHaveClass('pform-help', 'bad');
      expect(csrAPI.projects.update).not.toHaveBeenCalled();
    });

    test('the warning goes once a city is ticked, and the save carries it', async () => {
      csrAPI.projects.update.mockResolvedValue({ id: 11 });
      render(<CSRProjectFormPage />);
      await screen.findByText(NO_CITIES_LEFT);
      await userEvent.click(screen.getByRole('checkbox', { name: 'Pune, MH' }));
      expect(screen.queryByText(NO_CITIES_LEFT)).toBeNull();

      await listsLoaded();
      await userEvent.click(screen.getByRole('button', { name: /^save$/i }));
      await waitFor(() => expect(csrAPI.projects.update).toHaveBeenCalled());
      expect(csrAPI.projects.update.mock.calls[0][1].cityIds).toEqual([1]);
    });

    test('Save is still refused until a city is picked', async () => {
      render(<CSRProjectFormPage />);
      await screen.findByText(NO_CITIES_LEFT);
      await listsLoaded();
      await userEvent.click(screen.getByRole('button', { name: /^save$/i }));
      expect(await screen.findByText('Pick the cities this grant funds.')).toBeInTheDocument();
      expect(csrAPI.projects.update).not.toHaveBeenCalled();
    });
  });

  test('a new grant linked to a project does not open with the no-cities warning', async () => {
    csrAPI.grantCityOptions.mockResolvedValue(CITIES);
    render(<CSRProjectFormPage />);
    await listsLoaded();
    await userEvent.selectOptions(screen.getByLabelText(/tta project/i), '7');
    await screen.findByRole('checkbox', { name: 'Pune, MH' });
    expect(screen.queryByText(/no cities left/i)).toBeNull();
    expect(
      screen.getByText('Only these cities are shown to the funder, and an activity picks its city from them.'),
    ).not.toHaveClass('bad');
  });

  test('a saved grant that holds cities opens with no warning', async () => {
    mockParams = { id: '11' };
    csrAPI.projects.getById.mockResolvedValue({ ...GRANT, cities: [CITIES[1]] });
    csrAPI.grantCityOptions.mockResolvedValue(CITIES);
    render(<CSRProjectFormPage />);
    await screen.findByRole('checkbox', { name: 'Wardha, MH' });
    expect(screen.queryByText(/no cities left/i)).toBeNull();
  });

  test('editing loads the cities already held as ticked', async () => {
    mockParams = { id: '11' };
    csrAPI.projects.getById.mockResolvedValue({ ...GRANT, cities: [CITIES[1]] });
    csrAPI.grantCityOptions.mockResolvedValue(CITIES);
    render(<CSRProjectFormPage />);
    expect(await screen.findByRole('checkbox', { name: 'Wardha, MH' })).toBeChecked();
    expect(screen.getByRole('checkbox', { name: 'Pune, MH' })).not.toBeChecked();
  });

  describe('a held city whose trial left this project or season in TTA', () => {
    const AKOLA = { id: 9, cityName: 'Akola', state: 'MH', trialId: 3, trialCode: 'S6' };
    const STALE_NAME = 'Akola, MH (no longer in this project/season)';

    beforeEach(() => {
      mockParams = { id: '11' };
      csrAPI.projects.getById.mockResolvedValue({ ...GRANT, cities: [CITIES[1], AKOLA], staleCityIds: [9] });
      csrAPI.grantCityOptions.mockResolvedValue(CITIES);
    });

    test('is still listed, ticked and marked, and goes back on save', async () => {
      csrAPI.projects.update.mockResolvedValue({ id: 11 });
      render(<CSRProjectFormPage />);
      expect(await screen.findByRole('checkbox', { name: STALE_NAME })).toBeChecked();
      expect(screen.getByRole('checkbox', { name: 'Wardha, MH' })).toBeChecked();
      expect(screen.getByText('2 of 3 selected')).toBeInTheDocument();

      await listsLoaded();
      await userEvent.click(screen.getByRole('button', { name: /^save$/i }));
      await waitFor(() => expect(csrAPI.projects.update).toHaveBeenCalled());
      expect(csrAPI.projects.update.mock.calls[0][1].cityIds).toEqual([2, 9]);
    });

    test('only the stale city carries the mark', async () => {
      render(<CSRProjectFormPage />);
      await screen.findByRole('checkbox', { name: STALE_NAME });
      expect(screen.getAllByText(/no longer in this project\/season/)).toHaveLength(1);
    });

    test('is not offered once the season is changed', async () => {
      render(<CSRProjectFormPage />);
      await screen.findByRole('checkbox', { name: STALE_NAME });
      await userEvent.selectOptions(screen.getByLabelText(/season/i, { selector: 'select' }), 'Season 1');
      expect(await screen.findByText('0 of 2 selected')).toBeInTheDocument();
      expect(screen.queryByRole('checkbox', { name: STALE_NAME })).toBeNull();
    });
  });
});

test('D-019: the city error clears once a city is ticked', async () => {
  csrAPI.grantCityOptions.mockResolvedValue([{ id: 1, cityName: 'Pune', state: 'MH', trialId: 3, trialCode: 'S6' }]);
  render(<CSRProjectFormPage />);
  await listsLoaded();
  await userEvent.selectOptions(screen.getByLabelText(/tta project/i), '7');
  const pune = await screen.findByRole('checkbox', { name: 'Pune, MH' });
  await userEvent.click(screen.getByRole('button', { name: /save/i }));
  expect(await screen.findByText('Pick the cities this grant funds.')).toBeInTheDocument();
  await userEvent.click(pune);
  expect(screen.queryByText('Pick the cities this grant funds.')).toBeNull();
});

describe('financial year', () => {
  const FY = /financial year/i;
  const fillRequired = async () => {
    await userEvent.type(screen.getByLabelText(/project name/i), 'Khelo Girls');
    await pickFunder('Tata Trusts');
    await userEvent.type(screen.getByLabelText(/sanctioned amount/i), '1200000');
  };

  test('a new grant fills it from the start date and follows the date until a year is picked', async () => {
    csrAPI.projects.create.mockResolvedValue({});
    render(<CSRProjectFormPage />);
    await fillRequired();

    fireEvent.change(screen.getByLabelText(/start date/i), { target: { value: '2025-12-02' } });
    expect(screen.getByLabelText(FY)).toHaveValue('2025-26');
    expect(within(screen.getByLabelText(FY)).getAllByRole('option').map((o) => o.textContent)).toEqual([
      'Not set', 'FY 2022-23', 'FY 2023-24', 'FY 2024-25', 'FY 2025-26', 'FY 2026-27', 'FY 2027-28',
    ]);

    fireEvent.change(screen.getByLabelText(/start date/i), { target: { value: '2026-04-01' } });
    expect(screen.getByLabelText(FY)).toHaveValue('2026-27');

    await userEvent.selectOptions(screen.getByLabelText(FY), '2025-26');
    fireEvent.change(screen.getByLabelText(/start date/i), { target: { value: '2027-05-01' } });
    expect(screen.getByLabelText(FY)).toHaveValue('2025-26');

    await userEvent.click(screen.getByRole('button', { name: /save/i }));
    await waitFor(() => expect(csrAPI.projects.create).toHaveBeenCalled());
    expect(csrAPI.projects.create.mock.calls[0][0].financialYear).toBe('2025-26');
  });

  test('an edit with no stored year stays blank and says what the funder sees', async () => {
    mockParams = { id: '11' };
    csrAPI.projects.getById.mockResolvedValue({ ...GRANT, financialYear: '' });
    csrAPI.projects.update.mockResolvedValue({});
    render(<CSRProjectFormPage />);

    await screen.findByDisplayValue('Tata Trusts');
    expect(screen.getByLabelText(FY)).toHaveValue('');
    expect(screen.getByText('Funder sees FY 2026-27 (from the start date)')).toBeInTheDocument();

    await userEvent.click(screen.getByRole('button', { name: /save/i }));
    await waitFor(() => expect(csrAPI.projects.update).toHaveBeenCalled());
    expect(csrAPI.projects.update.mock.calls[0][1].financialYear).toBe('');
  });

  test('a stored year written "FY 2025-26" loads as the plain year, with no doubled FY', async () => {
    mockParams = { id: '11' };
    csrAPI.projects.getById.mockResolvedValue({ ...GRANT, financialYear: 'FY 2025-26' });
    csrAPI.projects.update.mockResolvedValue({});
    render(<CSRProjectFormPage />);

    await screen.findByDisplayValue('Tata Trusts');
    expect(screen.getByLabelText(FY)).toHaveValue('2025-26');
    const labels = within(screen.getByLabelText(FY)).getAllByRole('option').map((o) => o.textContent);
    expect(labels.filter((l) => l.includes('2025-26'))).toEqual(['FY 2025-26']);
    await userEvent.click(screen.getByRole('button', { name: /save/i }));
    await waitFor(() => expect(csrAPI.projects.update).toHaveBeenCalled());
    expect(csrAPI.projects.update.mock.calls[0][1].financialYear).toBe('2025-26');
  });

  test('an edit keeps a stored year outside the offered window', async () => {
    mockParams = { id: '11' };
    csrAPI.projects.getById.mockResolvedValue({ ...GRANT, financialYear: '2019-20' });
    csrAPI.projects.update.mockResolvedValue({});
    render(<CSRProjectFormPage />);

    await screen.findByDisplayValue('Tata Trusts');
    expect(screen.getByLabelText(FY)).toHaveValue('2019-20');
    expect(screen.queryByText(/Funder sees/)).toBeNull();
    await userEvent.click(screen.getByRole('button', { name: /save/i }));
    await waitFor(() => expect(csrAPI.projects.update).toHaveBeenCalled());
    expect(csrAPI.projects.update.mock.calls[0][1].financialYear).toBe('2019-20');
  });
});

describe('a new grant cannot start Closed', () => {
  const statusOptions = () => within(screen.getByLabelText(/^status$/i))
    .getAllByRole('option').map((o) => o.textContent);

  test('create offers Active only', () => {
    render(<CSRProjectFormPage />);
    expect(statusOptions()).toEqual(['Active']);
  });

  test('edit still offers Closed, which is how the certificate is frozen', async () => {
    mockParams = { id: '11' };
    csrAPI.projects.getById.mockResolvedValue(GRANT);
    render(<CSRProjectFormPage />);
    await screen.findByDisplayValue('Tata Trusts');
    expect(statusOptions()).toEqual(['Active', 'Closed']);
  });

  test('a server error on status is shown under the Status field', async () => {
    const msg = 'A new grant cannot start Closed. Create it, add its expenses, then close it.';
    const err = new Error(`status: ${msg}`);
    err.response = { status: 400, data: { status: [msg] } };
    csrAPI.projects.create.mockRejectedValue(err);
    render(<CSRProjectFormPage />);
    await userEvent.type(screen.getByLabelText(/project name/i), 'Khelo Girls');
    await pickFunder('Tata Trusts');
    await userEvent.type(screen.getByLabelText(/sanctioned amount/i), '1200000');
    await userEvent.click(screen.getByRole('button', { name: /save/i }));

    expect(await screen.findByText(msg)).toHaveAttribute('id', 'csr-status-help');
    expect(screen.getByLabelText(/^status$/i)).toHaveAttribute('aria-invalid', 'true');
    expect(mockNavigate).not.toHaveBeenCalled();
  });
});

describe('Edit grant from the grant page', () => {
  beforeEach(() => {
    mockParams = { id: '11' };
    mockLocation = { state: { returnTo: '/csr/11' } };
    csrAPI.projects.getById.mockResolvedValue(GRANT);
  });

  test('cancel goes back to the grant page', async () => {
    render(<CSRProjectFormPage />);
    await screen.findByDisplayValue('Tata Trusts');
    await userEvent.click(screen.getByRole('button', { name: /cancel/i }));
    expect(mockNavigate).toHaveBeenCalledWith('/csr/11', undefined);
  });

  test('save goes back to the grant page with the confirmation', async () => {
    csrAPI.projects.update.mockResolvedValue({});
    render(<CSRProjectFormPage />);
    await screen.findByDisplayValue('Tata Trusts');
    await userEvent.click(screen.getByRole('button', { name: /^save$/i }));
    await waitFor(() => expect(csrAPI.projects.update).toHaveBeenCalled());
    expect(mockNavigate).toHaveBeenCalledWith('/csr/11', { state: { saved: 'Project updated.' } });
  });

  test('a return target outside CSR is ignored', async () => {
    mockLocation = { state: { returnTo: '/payments' } };
    render(<CSRProjectFormPage />);
    await screen.findByDisplayValue('Tata Trusts');
    await userEvent.click(screen.getByRole('button', { name: /cancel/i }));
    expect(mockNavigate).toHaveBeenCalledWith('/csr/projects', undefined);
  });
});

// Owner rule (7 Sep): the funder, TTA project and season lists are fetched when
// the form opens, never read from the login-time cache.
describe('Admin lists are fetched when the form opens', () => {
  const deferred = () => {
    let resolve;
    const promise = new Promise((res) => { resolve = res; });
    return { promise, resolve };
  };
  const funderNames = async () => {
    await userEvent.click(screen.getByLabelText(/client \/ funder/i));
    const names = within(screen.getByRole('listbox')).getAllByRole('option').map((o) => o.textContent);
    await userEvent.keyboard('{Escape}');
    return names;
  };
  const selectNames = (label) => within(screen.getByLabelText(label)).getAllByRole('option').map((o) => o.textContent);

  test('the funder picker says it is loading and holds Save, then offers what the server sent', async () => {
    const funders = deferred();
    configAPI.getByCategory.mockImplementation((category) => (
      category === 'csr_funder' ? funders.promise : serverLists(category)
    ));
    render(<CSRProjectFormPage />);

    const picker = screen.getByLabelText(/client \/ funder/i);
    expect(picker).toBeDisabled();
    expect(picker).toHaveAccessibleDescription('Loading funders…');
    expect(screen.getByRole('button', { name: /^save$/i })).toBeDisabled();

    funders.resolve([{ id: 21, value: 'Tata Trusts' }, { id: 24, value: 'Mahindra Foundation' }]);
    await waitFor(() => expect(picker).toBeEnabled());
    expect(picker).toHaveAccessibleDescription('Added in Admin > CSR > Funder Organisations, by an admin.');
    await listsLoaded();
    expect(await funderNames()).toEqual(['Tata Trusts', 'Mahindra Foundation']);
    expect(configAPI.getByCategory).toHaveBeenCalledWith('csr_funder');
  });

  test('entries added in Admin after login are offered, and ones retired since are not', async () => {
    configAPI.getByCategory.mockImplementation((category) => Promise.resolve({
      project_name: [{ id: 7, value: 'Khelo Girls — Chhattisgarh' }, { id: 9, value: 'New Project' }],
      season: [{ id: 10, value: 'Season 1' }, { id: 13, value: 'Season 7' }],
      csr_funder: [{ id: 21, value: 'Tata Trusts' }, { id: 24, value: 'Mahindra Foundation' }],
    }[category] || []));
    render(<CSRProjectFormPage />);
    await listsLoaded();

    expect(await funderNames()).toEqual(['Tata Trusts', 'Mahindra Foundation']);
    expect(selectNames(/tta project/i)).toEqual(['None', 'Khelo Girls — Chhattisgarh', 'New Project']);
    expect(selectNames(/season/i)).toEqual(['None', 'Season 1', 'Season 7']);
  });

  test('a failed season list says so and does not hold up a grant with no TTA link', async () => {
    configAPI.getByCategory.mockImplementation((category) => (
      category === 'season' ? Promise.reject(new Error('Network error')) : serverLists(category)
    ));
    render(<CSRProjectFormPage />);

    expect(await screen.findByRole('alert')).toHaveTextContent('Could not load the seasons.');
    expect(screen.getByLabelText(/season/i)).toBeDisabled();
    await userEvent.type(screen.getByLabelText(/project name/i), 'Khelo Girls');
    await pickFunder('Tata Trusts');
    await userEvent.type(screen.getByLabelText(/sanctioned amount/i), '1200000');
    const save = screen.getByRole('button', { name: /^save$/i });
    expect(save).toBeEnabled();
    await userEvent.click(save);
    await waitFor(() => expect(csrAPI.projects.create).toHaveBeenCalled());
  });

  test('Retry on a failed season list loads it', async () => {
    configAPI.getByCategory.mockImplementation((category) => (
      category === 'season' ? Promise.reject(new Error('Network error')) : serverLists(category)
    ));
    render(<CSRProjectFormPage />);
    expect(await screen.findByRole('alert')).toHaveTextContent('Could not load the seasons.');

    configAPI.getByCategory.mockImplementation(serverLists);
    await userEvent.click(screen.getByRole('button', { name: 'Retry' }));
    await listsLoaded();
    expect(screen.queryByRole('alert')).toBeNull();
    expect(screen.getByLabelText(/season/i)).toBeEnabled();
    expect(selectNames(/season/i)).toEqual(['None', 'Season 1', 'Season 5']);
  });

  test('a failed TTA project list does not hold up Save; a failed funder list does', async () => {
    configAPI.getByCategory.mockImplementation((category) => (
      category === 'project_name' ? Promise.reject(new Error('Network error')) : serverLists(category)
    ));
    const { unmount } = render(<CSRProjectFormPage />);
    expect(await screen.findByRole('alert')).toHaveTextContent('Could not load the TTA projects.');
    await waitFor(() => expect(screen.getByLabelText(/client \/ funder/i)).toBeEnabled());
    expect(screen.getByRole('button', { name: /^save$/i })).toBeEnabled();
    unmount();

    configAPI.getByCategory.mockImplementation((category) => (
      category === 'csr_funder' ? Promise.reject(new Error('Network error')) : serverLists(category)
    ));
    render(<CSRProjectFormPage />);
    expect(await screen.findByRole('alert')).toHaveTextContent('Could not load the funders.');
    expect(screen.getByRole('button', { name: /^save$/i })).toBeDisabled();
  });

  test('an edit shows its retired funder, project and season while the lists load, and after', async () => {
    mockParams = { id: '11' };
    const lists = deferred();
    configAPI.getByCategory.mockImplementation(() => lists.promise);
    csrAPI.projects.getById.mockResolvedValue({
      ...GRANT, funderId: 99, clientName: 'Old Funder Ltd', projectRefId: 40, ttaProjectName: 'Old TTA Project',
    });
    render(<CSRProjectFormPage />);

    expect(await screen.findByDisplayValue('Old Funder Ltd')).toBeDisabled();
    expect(screen.getByLabelText(/tta project/i)).toHaveDisplayValue('Old TTA Project');
    expect(screen.getByLabelText(/season/i)).toHaveValue('Season 6');
    expect(screen.getByRole('button', { name: /^save$/i })).toBeDisabled();

    lists.resolve([]);
    await listsLoaded();
    expect(screen.getByDisplayValue('Old Funder Ltd')).toBeEnabled();
    expect(screen.getByLabelText(/tta project/i)).toHaveDisplayValue('Old TTA Project');
    expect(screen.getByLabelText(/season/i)).toHaveValue('Season 6');
  });
});
