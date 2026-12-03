// A contract deliverable reaches the funder portal unless staff switch it off,
// so the form says so and carries the switch in what it saves.
import React from 'react';
import { fireEvent, render, screen } from '@testing-library/react';
import '@testing-library/jest-dom';
import CSRDeliverableModal from './CSRDeliverableModal';

const openModal = (deliverable = null) => {
  const onSave = jest.fn();
  render(
    <CSRDeliverableModal
      open deliverable={deliverable} contractLabel="WO-1"
      onClose={() => {}} onSave={onSave} saving={false} serverErrors={{}}
    />,
  );
  return onSave;
};

const toggle = () => screen.getByRole('switch', { name: 'Visible to funder' });
const save = () => fireEvent.click(screen.getByRole('button', { name: 'Save' }));

test('a new deliverable starts visible to the funder and saves so', () => {
  const onSave = openModal();
  expect(toggle()).toBeChecked();
  expect(screen.getByText(/The funder sees this deliverable/)).toBeInTheDocument();
  fireEvent.change(screen.getByLabelText('Title'), { target: { value: '10 trials' } });
  save();
  expect(onSave.mock.calls[0][0].visibleToClient).toBe(true);
});

test('switching it off saves visibleToClient false', () => {
  const onSave = openModal();
  fireEvent.change(screen.getByLabelText('Title'), { target: { value: '10 trials' } });
  fireEvent.click(toggle());
  expect(toggle()).not.toBeChecked();
  save();
  expect(onSave.mock.calls[0][0].visibleToClient).toBe(false);
});

test('editing keeps the stored switch', () => {
  const hidden = openModal({ id: 1, title: 'Kit', status: 'Pending', visibleToClient: false });
  expect(toggle()).not.toBeChecked();
  save();
  expect(hidden.mock.calls[0][0].visibleToClient).toBe(false);
});

test('a record from before the switch existed opens switched on', () => {
  openModal({ id: 2, title: 'Old', status: 'Pending' });
  expect(toggle()).toBeChecked();
});
