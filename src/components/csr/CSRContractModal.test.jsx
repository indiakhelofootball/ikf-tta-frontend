// A grant contract refuses a negative amount, the same rule the server applies
// and the same rule a grant's sanctioned amount has (D-013). Zero still saves.
import React from 'react';
import { fireEvent, render, screen } from '@testing-library/react';
import '@testing-library/jest-dom';
import CSRContractModal from './CSRContractModal';

const renderModal = (onSave = jest.fn()) => {
  render(<CSRContractModal open contract={null} onClose={() => {}} onSave={onSave} saving={false} serverErrors={{}} />);
  fireEvent.change(screen.getByLabelText(/reference/i), { target: { value: 'WO-1' } });
  return onSave;
};

const setAmount = (value) => fireEvent.change(screen.getByLabelText(/contract amount/i), { target: { value } });
const save = () => fireEvent.click(screen.getByRole('button', { name: 'Save' }));

test('a negative amount is named and not saved', () => {
  const onSave = renderModal();
  setAmount('-100');
  save();
  expect(screen.getByText("The amount can't be negative.")).toBeInTheDocument();
  expect(onSave).not.toHaveBeenCalled();
});

test('zero and a positive amount save as before', () => {
  const onSave = renderModal();
  setAmount('0');
  save();
  expect(onSave).toHaveBeenCalledTimes(1);
  setAmount('500000');
  save();
  expect(onSave).toHaveBeenCalledTimes(2);
  expect(onSave.mock.calls[1][0].amount).toBe('500000');
});

test('a blank amount still asks for one', () => {
  const onSave = renderModal();
  save();
  expect(screen.getByText('Enter an amount')).toBeInTheDocument();
  expect(onSave).not.toHaveBeenCalled();
});

// Owner, 15 Dec 2026: contracts adding up to more than the grant's sanctioned
// amount are warned about on the form, never refused.
describe('contracts past the sanctioned amount', () => {
  const WARNING = /more than the .* sanctioned\. You can still save\./;
  const renderWith = (props, onSave = jest.fn()) => {
    render(<CSRContractModal open contract={null} onClose={() => {}} onSave={onSave} saving={false} serverErrors={{}} {...props} />);
    fireEvent.change(screen.getByLabelText(/reference/i), { target: { value: 'WO-1' } });
    return onSave;
  };

  test('a contract past the sanctioned amount is warned about and still saves', () => {
    const onSave = renderWith({ sanctionedAmount: '1000000', otherContractsTotal: 0 });
    setAmount('5000000');
    expect(screen.getByRole('alert')).toHaveTextContent(
      'With this amount the contracts on this grant total ₹50,00,000, more than the ₹10,00,000 sanctioned. You can still save.',
    );
    save();
    expect(onSave).toHaveBeenCalledTimes(1);
  });

  test('the other contracts on the grant count toward the total', () => {
    renderWith({ sanctionedAmount: '1000000', otherContractsTotal: 800000 });
    setAmount('200000');
    expect(screen.queryByText(WARNING)).toBeNull();
    setAmount('200001');
    expect(screen.getByText(WARNING)).toBeInTheDocument();
  });

  test('no warning when the grant has no sanctioned amount', () => {
    renderWith({});
    setAmount('5000000');
    expect(screen.queryByText(WARNING)).toBeNull();
  });

  test('a negative amount shows its own message, not the warning', () => {
    renderWith({ sanctionedAmount: '10', otherContractsTotal: 100 });
    setAmount('-1');
    save();
    expect(screen.getByText("The amount can't be negative.")).toBeInTheDocument();
    expect(screen.queryByText(WARNING)).toBeNull();
  });
});
