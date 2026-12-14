// Shown when the grants fetch failed. Unknown access is not "no access": say it
// could not be loaded and let the user try again (W02-F2, 21 Sep 2026).
import { Alert, Button } from "@mui/material";
import { useAuth } from "./AuthContext";

export default function AccessLoadFailed() {
  const { permsFailed, retryPerms } = useAuth();
  if (!permsFailed) return null;
  return (
    <Alert
      severity="error"
      sx={{ mb: 2 }}
      action={<Button color="inherit" size="small" onClick={retryPerms}>Retry</Button>}
    >
      Your access could not be loaded, so your menu may be missing items. Nothing has been removed.
    </Alert>
  );
}
