// Each deliverable on a contract says whether the funder sees it, with the
// same Visible / Not visible pill reports and activities carry.
import React from 'react';
import { render, screen, within } from '@testing-library/react';
import '@testing-library/jest-dom';
import CSRContractDetailView from './CSRContractDetailView';

const CONTRACT = {
  id: 7, reference: 'WO-7', amount: '1000',
  deliverables: [
    { id: 1, title: 'Shown one', status: 'Pending', visibleToClient: true },
    { id: 2, title: 'Hidden one', status: 'Pending', visibleToClient: false },
    { id: 3, title: 'Older one', status: 'Completed' },
  ],
};

const rowOf = (title) => screen.getAllByRole('listitem').find((li) => within(li).queryByText(title));

test('the pill follows each deliverable\'s switch', () => {
  render(<CSRContractDetailView contract={CONTRACT} canEdit={false} />);
  const pill = (title) => within(rowOf(title)).getByText(/^(Visible|Not visible)$/);
  expect(pill('Shown one')).toHaveTextContent('Visible');
  expect(pill('Shown one')).toHaveClass('pill', 'act');
  expect(pill('Hidden one')).toHaveTextContent('Not visible');
  expect(pill('Hidden one')).toHaveClass('pill', 'wait');
  expect(pill('Older one')).toHaveTextContent('Visible');
});
