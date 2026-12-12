import React from 'react';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import '@testing-library/jest-dom';
import ClientChangePasswordDialog from './ClientChangePasswordDialog';

jest.mock('../../services/api', () => ({
  __esModule: true,
  default: { changePassword: jest.fn(() => Promise.resolve({})) },
}));
import apiService from '../../services/api';

beforeEach(() => apiService.changePassword.mockClear());

const fill = (oldp, np, np2) => {
  fireEvent.change(screen.getByLabelText('Current password'), { target: { value: oldp } });
  fireEvent.change(screen.getByLabelText('New password'), { target: { value: np } });
  fireEvent.change(screen.getByLabelText('Confirm new password'), { target: { value: np2 } });
};

describe('ClientChangePasswordDialog', () => {
  test('blocks mismatched passwords', () => {
    render(<ClientChangePasswordDialog open onClose={() => {}} />);
    fill('oldpass12', 'newpass12', 'nope12345');
    fireEvent.click(screen.getByRole('button', { name: /change/i }));
    expect(apiService.changePassword).not.toHaveBeenCalled();
    expect(screen.getByText(/do not match/i)).toBeInTheDocument();
  });

  test('submits when valid', async () => {
    render(<ClientChangePasswordDialog open onClose={() => {}} />);
    fill('oldpass12', 'newpass12', 'newpass12');
    fireEvent.click(screen.getByRole('button', { name: /change/i }));
    await waitFor(() =>
      expect(apiService.changePassword).toHaveBeenCalledWith(
        expect.objectContaining({ oldPassword: 'oldpass12', newPassword: 'newpass12' })
      )
    );
  });

  // D-08: api.js puts the field key ahead of a DRF field error.
  const fieldError = (key, text) => {
    const err = new Error(`${key}: ${text}`);
    err.response = { status: 400, data: { [key]: [text] } };
    return err;
  };

  test("shows a server password rule without the field key", async () => {
    apiService.changePassword.mockRejectedValueOnce(fieldError('new_password', 'This password is too common.'));
    render(<ClientChangePasswordDialog open onClose={() => {}} />);
    fill('oldpass12', 'password1', 'password1');
    fireEvent.click(screen.getByRole('button', { name: /change/i }));
    expect(await screen.findByText('This password is too common.')).toBeInTheDocument();
    expect(screen.queryByText(/new_password/)).not.toBeInTheDocument();
  });

  test('shows a non-field server message as it came', async () => {
    const err = new Error('Old password is incorrect: try again');
    err.response = { status: 400, data: { detail: 'Old password is incorrect: try again' } };
    apiService.changePassword.mockRejectedValueOnce(err);
    render(<ClientChangePasswordDialog open onClose={() => {}} />);
    fill('oldpass12', 'newpass12', 'newpass12');
    fireEvent.click(screen.getByRole('button', { name: /change/i }));
    expect(await screen.findByText('Old password is incorrect: try again')).toBeInTheDocument();
  });
});
