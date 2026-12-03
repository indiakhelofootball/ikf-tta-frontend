import React, { useState } from 'react';
import { Box, Divider } from '@mui/material';

import { FunderLogins } from './CSRClientsPage';
import { BrandingManager } from './CSRBrandingPage';

// One grant's funder in one place (16 Nov audit, item 4): the logins that sign
// in to it and its portal branding, managed with the same screens as the
// Funders and Branding pages. A login's portal link is read from the branding,
// so a branding save reloads the logins rather than leave them showing the old link.
export default function CSRGrantFunderTab({ projectId }) {
  const [brandingVersion, setBrandingVersion] = useState(0);
  return (
    <Box>
      <FunderLogins key={brandingVersion} projectId={projectId} />
      <Divider sx={{ my: 3 }} />
      <BrandingManager projectId={projectId} onSaved={() => setBrandingVersion((v) => v + 1)} />
    </Box>
  );
}
