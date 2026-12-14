import React, { useState } from 'react';
import { Alert, AlertTitle, Button, Stack } from '@mui/material';
import { Add as AddIcon } from '@mui/icons-material';

// D-052: what this grant does not have yet, each with its own way to add it.
// A reminder, never a block: "Not now" hides it until the page is opened again.
export default function CSRGrantLeftToAdd({ items }) {
  const [hidden, setHidden] = useState(false);
  if (hidden || items.length === 0) return null;
  return (
    <Alert severity="info" sx={{ mb: 2 }} onClose={() => setHidden(true)} closeText="Not now">
      <AlertTitle>These are left. Do you still want to add them?</AlertTitle>
      <Stack direction="row" spacing={1} useFlexGap sx={{ flexWrap: 'wrap' }}>
        {items.map(({ label, onClick }) => (
          <Button key={label} size="small" startIcon={<AddIcon />} onClick={onClick}>{label}</Button>
        ))}
      </Stack>
    </Alert>
  );
}
