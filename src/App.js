// src/App.js - WITH ERROR BOUNDARIES
import { useEffect } from "react";
import { Routes, Route, Navigate } from "react-router-dom";
import { ErrorBoundary } from 'react-error-boundary';
import { useAuth } from "./auth/AuthContext";
import Box from "@mui/material/Box";
import CircularProgress from "@mui/material/CircularProgress";
import Typography from "@mui/material/Typography";

import Login from "./auth/Login";
import RequireAuth from "./auth/RequireAuth";
import RoleBasedRoute from "./auth/RoleBasedRoute";
import GrantedRoute from "./auth/GrantedRoute";
import { ROLES, REPORT_KEYS } from "./auth/roles";
import Unauthorized from "./components/Unauthorized";

import DashboardLayout from "./components/layout/DashboardLayout";
import CSRSidebar from "./components/layout/CSRSidebar";
import CSRThemeProvider from "./components/csr/CSRThemeProvider";
import CSRLogin from "./components/csr/CSRLogin";
import CSRNoEditAccess from "./components/csr/CSRNoEditAccess";
import ClientLogin from "./components/client/ClientLogin";
import { lazyPage, prefetchPages } from "./lazyPage";
import FunderRoute from "./auth/FunderRoute";

// Import error handling components
import ErrorFallback from "./components/error/ErrorFallback";
import { logError } from "./utils/errorLogger";

// Every screen behind a sign-in loads the first time it is opened, so the
// login pages need only this first file. prefetchPages fetches the rest in the
// background once someone is signed in.
const DashboardHome = lazyPage(() => import("./components/dashboard/DashboardHome"));
const REPManagementPage = lazyPage(() => import("./components/rep/REPManagementPage"));
const TrialManagementPage = lazyPage(() => import("./components/trials"), "TrialManagementPage");
const TrialWizard = lazyPage(() => import("./components/trials"), "TrialWizard");
const ProjectDashboard = lazyPage(() => import("./components/trials"), "ProjectDashboard");
const VendorManagementPage = lazyPage(() => import("./components/vendors"), "VendorManagementPage");
const PaymentManagementPage = lazyPage(() => import("./components/payments"), "PaymentManagementPage");
const WorkOrderManagementPage = lazyPage(() => import("./components/workorders"), "WorkOrderManagementPage");
const BankManagementPage = lazyPage(() => import("./components/bank"), "BankManagementPage");
const ProfilePage = lazyPage(() => import("./components/profile"), "ProfilePage");
const AdminPage = lazyPage(() => import("./components/admin/AdminPage"));
const SocialMediaReport = lazyPage(() => import("./components/reports/SocialMediaReport"));
const ReportsHub = lazyPage(() => import("./components/reports/ReportsHub"));
const PaymentAuditReport = lazyPage(() => import("./components/reports/PaymentAuditReport"));
const VendorAuditReport = lazyPage(() => import("./components/reports/VendorAuditReport"));
const TrialSpendReport = lazyPage(() => import("./components/reports/TrialSpendReport"));
const TrialsReport = lazyPage(() => import("./components/reports/TrialsReport"));
const CourierManagementPage = lazyPage(() => import("./components/courier/CourierManagementPage"));
const csrPage = (name) => lazyPage(() => import("./components/csr"), name);
const CSRDashboard = csrPage("CSRDashboard");
const CSRProjectManagementPage = csrPage("CSRProjectManagementPage");
const CSRProjectFormPage = csrPage("CSRProjectFormPage");
const CSRActivityFormPage = csrPage("CSRActivityFormPage");
const CSRReportFormPage = csrPage("CSRReportFormPage");
const CSRContactFormPage = csrPage("CSRContactFormPage");
const CSRExpenseTagFormPage = csrPage("CSRExpenseTagFormPage");
const CSRProjectDetailPage = csrPage("CSRProjectDetailPage");
const CSRReportsPage = csrPage("CSRReportsPage");
const CSRUtilisationPage = csrPage("CSRUtilisationPage");
const CSRPartnersPage = csrPage("CSRPartnersPage");
const CSRContactsPage = csrPage("CSRContactsPage");
const CSRPartnerFormPage = csrPage("CSRPartnerFormPage");
const CSRPartnerDetailPage = csrPage("CSRPartnerDetailPage");
const CSRProgrammesPage = csrPage("CSRProgrammesPage");
const CSRClientsPage = csrPage("CSRClientsPage");
const CSRBrandingPage = csrPage("CSRBrandingPage");
const CSRAccountPage = csrPage("CSRAccountPage");
const ClientPortalPage = lazyPage(() => import("./components/client/ClientPortalPage"));
const FunderPreviewPage = lazyPage(() => import("./components/client/FunderPreviewPage"));
const PermissionsManagementPage = lazyPage(() => import("./components/permissions/PermissionsManagementPage"));
const RequestAccessPage = lazyPage(() => import("./components/permissions/RequestAccessPage"));

function App() {
  const { loading, isAuthenticated, user } = useAuth();

  useEffect(() => {
    if (isAuthenticated && user?.role !== ROLES.CSR_CLIENT) return prefetchPages();
    return undefined;
  }, [isAuthenticated, user?.role]);

  // Error handler function
  const handleError = (error, errorInfo) => {
    // Log error to console/service
    logError(error, errorInfo);
  };

  if (loading) {
    return (
      <Box
        sx={{
          minHeight: '100vh',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          bgcolor: 'var(--yellow-50)',
        }}
      >
        <Box sx={{ textAlign: 'center' }}>
          <CircularProgress size={52} sx={{ color: '#FBBF24', mb: 2 }} />
          <Typography variant="body1" sx={{ color: '#B45309', fontWeight: 600 }}>
            Loading...
          </Typography>
        </Box>
      </Box>
    );
  }

  return (
    <ErrorBoundary
      FallbackComponent={ErrorFallback}
      onError={handleError}
      onReset={() => {
        // Reset the app state and navigate to dashboard
        window.location.href = '/dashboard';
      }}
    >
      <Routes>
        {/* ENTRY ROUTE */}
        <Route
          path="/"
          element={
            isAuthenticated ? (
              <Navigate to={user?.role === ROLES.CSR_CLIENT ? "/client" : "/dashboard"} replace />
            ) : (
              <Navigate to="/login" replace />
            )
          }
        />

        {/* PUBLIC */}
        <Route path="/login" element={<Login />} />
        {/* Three front doors, one auth engine. /csr/login MUST be declared here
            — before the /csr outlet below — or the dynamic /csr/:id route
            captures "login" as a project id. It must also stay OUTSIDE
            RequireAuth, or nobody can reach it to log in. */}
        <Route path="/csr/login" element={<CSRThemeProvider><CSRLogin /></CSRThemeProvider>} />
        <Route path="/client/:slug/login" element={<ClientLogin />} />
        <Route path="/unauthorized" element={<Unauthorized />} />

        {/* PROTECTED */}
        <Route element={<RequireAuth />}>
          {/* Dashboard layout routes (with sidebar) */}
          <Route element={<DashboardLayout />}>
            <Route path="/dashboard" element={<DashboardHome />} />
            <Route path="/trials/create" element={
              <GrantedRoute module="trials" edit>
                <TrialWizard />
              </GrantedRoute>
            } />
            <Route path="/trials" element={
              <GrantedRoute module="trials">
                <TrialManagementPage />
              </GrantedRoute>
            } />
            <Route path="/trials/:id" element={
              <GrantedRoute module="trials">
                <ProjectDashboard />
              </GrantedRoute>
            } />
            <Route path="/rep-management" element={
              <GrantedRoute module="reps">
                <REPManagementPage />
              </GrantedRoute>
            } />
            <Route path="/vendors" element={
              <GrantedRoute module="vendors">
                <VendorManagementPage />
              </GrantedRoute>
            } />
            <Route path="/payments" element={
              <GrantedRoute module="payments">
                <PaymentManagementPage />
              </GrantedRoute>
            } />
            <Route path="/work-orders" element={
              <GrantedRoute module="workorders">
                <WorkOrderManagementPage />
              </GrantedRoute>
            } />
            <Route path="/bank-tds" element={
              <GrantedRoute module="payments">
                <BankManagementPage />
              </GrantedRoute>
            } />
            <Route path="/reports" element={
              <GrantedRoute anyOf={REPORT_KEYS}>
                <ReportsHub />
              </GrantedRoute>
            } />
            <Route path="/reports/payment-audit" element={
              <GrantedRoute module="report_payment_audit">
                <PaymentAuditReport />
              </GrantedRoute>
            } />
            <Route path="/reports/vendor-audit" element={
              <GrantedRoute module="report_vendor_audit">
                <VendorAuditReport />
              </GrantedRoute>
            } />
            <Route path="/reports/trial-spend" element={
              <GrantedRoute module="report_trial_spend">
                <TrialSpendReport />
              </GrantedRoute>
            } />
            <Route path="/reports/social-media" element={
              <GrantedRoute module="report_social_media">
                <SocialMediaReport />
              </GrantedRoute>
            } />
            <Route path="/reports/trials" element={
              <GrantedRoute module="report_trials">
                <TrialsReport />
              </GrantedRoute>
            } />
            <Route path="/courier" element={
              <GrantedRoute module="courier">
                <CourierManagementPage />
              </GrantedRoute>
            } />
            <Route path="/user-management" element={
              <RoleBasedRoute allowedRoles={[ROLES.SUPER_ADMIN]}>
                <PermissionsManagementPage />
              </RoleBasedRoute>
            } />
            {/* Old bookmark — Access Control merged into User Management */}
            <Route path="/access-control" element={<Navigate to="/user-management" replace />} />
            <Route path="/request-access" element={<RequestAccessPage />} />
            <Route path="/profile" element={<ProfilePage />} />
            <Route path="/admin" element={
              <RoleBasedRoute allowedRoles={[ROLES.SUPER_ADMIN, ROLES.ADMIN]}>
                <AdminPage />
              </RoleBasedRoute>
            } />
          </Route>

          {/* CSR app — its own shell. CSR_COMPLETE_REFERENCE.md §8 specifies
              /csr/* under CSRSidebar; it was routed inside TTA's outlet until
              2026-08-15, which is why CSR read as two sidebar items instead of
              an app. Paths are unchanged, so bookmarks and e2e specs still hold.
              Static /csr/... routes MUST stay before /csr/:id. */}
          <Route element={<CSRThemeProvider><DashboardLayout sidebar={CSRSidebar} /></CSRThemeProvider>}>
          <Route path="/csr" element={
            <GrantedRoute module="csr">
              <CSRDashboard />
            </GrantedRoute>
          } />
          <Route path="/csr/projects" element={
            <GrantedRoute module="csr">
              <CSRProjectManagementPage />
            </GrantedRoute>
          } />
          {/* Creating and editing a grant is a full page, not a modal — the
              form is long enough that a dialog hid most of it. Both paths are
              two segments under /csr/projects, so neither can be swallowed by
              the dynamic /csr/:id route below. */}
          <Route path="/csr/projects/new" element={
            <GrantedRoute module="csr" edit denied={<CSRNoEditAccess />}>
              <CSRProjectFormPage />
            </GrantedRoute>
          } />
          <Route path="/csr/projects/:id/edit" element={
            <GrantedRoute module="csr" edit denied={<CSRNoEditAccess />}>
              <CSRProjectFormPage />
            </GrantedRoute>
          } />
          {/* Activity and report editing follow the same page-not-modal move as
              the grant form above. Both are always entered from a grant's own
              tabs, which is the only place that knows which grant a NEW
              record belongs to — that id travels as ?project=<id> rather than
              a path segment, since the record does not exist yet to have its
              own id, and edit does not need it: a loaded record already
              carries its own projectId. */}
          <Route path="/csr/activities/new" element={
            <GrantedRoute module="csr" edit denied={<CSRNoEditAccess />}>
              <CSRActivityFormPage />
            </GrantedRoute>
          } />
          <Route path="/csr/activities/:id/edit" element={
            <GrantedRoute module="csr" edit denied={<CSRNoEditAccess />}>
              <CSRActivityFormPage />
            </GrantedRoute>
          } />
          <Route path="/csr/reports/new" element={
            <GrantedRoute module="csr" edit denied={<CSRNoEditAccess />}>
              <CSRReportFormPage />
            </GrantedRoute>
          } />
          <Route path="/csr/reports/:id/edit" element={
            <GrantedRoute module="csr" edit denied={<CSRNoEditAccess />}>
              <CSRReportFormPage />
            </GrantedRoute>
          } />
          {/* Contact is the same page-not-modal move, with the same ?project=
              id-carrying convention. Expense-tag has no edit route: the server
              keeps a tag audit-bound and write-once, and the modal it replaces
              never loaded an existing one either — only create exists. */}
          <Route path="/csr/contacts/new" element={
            <GrantedRoute module="csr" edit denied={<CSRNoEditAccess />}>
              <CSRContactFormPage />
            </GrantedRoute>
          } />
          <Route path="/csr/contacts/:id/edit" element={
            <GrantedRoute module="csr" edit denied={<CSRNoEditAccess />}>
              <CSRContactFormPage />
            </GrantedRoute>
          } />
          {/* D-045: tagging is a CSR edit, like every other CSR form. */}
          <Route path="/csr/expenses/new" element={
            <GrantedRoute module="csr" edit denied={<CSRNoEditAccess />}>
              <CSRExpenseTagFormPage />
            </GrantedRoute>
          } />
          {/* Activities and Reports are cross-project destinations, not just
              tabs inside one project. Both agreed documents name them as
              sidebar items: "CSR APP — Dashboard, Projects, Activities,
              Reports, Util. Cert". They were built only as project tabs, so a
              CSR operator could not answer "what is waiting on me" without
              opening every project in turn.

              Static /csr/... routes MUST stay above /csr/:id or the dynamic
              route swallows them. */}
          {/* D-037: activities are entered and listed inside each project. The
              old cross-grant list redirects so /csr/:id never sees "activities". */}
          <Route path="/csr/activities" element={<Navigate to="/csr" replace />} />
          {/* D-021: CSR partners. /new is listed before /:id so the literal
              segment is never read as an id. */}
          <Route path="/csr/partners" element={
            <GrantedRoute module="csr">
              <CSRPartnersPage />
            </GrantedRoute>
          } />
          <Route path="/csr/partners/new" element={
            <GrantedRoute module="csr" edit denied={<CSRNoEditAccess />}>
              <CSRPartnerFormPage />
            </GrantedRoute>
          } />
          <Route path="/csr/partners/:id/edit" element={
            <GrantedRoute module="csr" edit denied={<CSRNoEditAccess />}>
              <CSRPartnerFormPage />
            </GrantedRoute>
          } />
          <Route path="/csr/partners/:id" element={
            <GrantedRoute module="csr">
              <CSRPartnerDetailPage />
            </GrantedRoute>
          } />
          {/* D-044: the people grants name as contacts. Read with the csr
              grant; the page offers add and edit only to those who can write. */}
          <Route path="/csr/contacts" element={
            <GrantedRoute module="csr">
              <CSRContactsPage />
            </GrantedRoute>
          } />
          {/* D-044: the list both activity pickers read, kept in CSR. */}
          <Route path="/csr/programmes" element={
            <GrantedRoute module="csr">
              <CSRProgrammesPage />
            </GrantedRoute>
          } />
          <Route path="/csr/reports" element={
            <GrantedRoute module="csr">
              <CSRReportsPage />
            </GrantedRoute>
          } />
          <Route path="/csr/utilisation" element={
            <GrantedRoute module="csr">
              <CSRUtilisationPage />
            </GrantedRoute>
          } />
          {/* D-037: activity types are managed in TTA Admin > CSR, by admins only. */}
          <Route path="/csr/activity-types" element={<Navigate to="/csr" replace />} />
          {/* Funder onboarding — admin-only, not csr-grant gated. Static path
              must precede the dynamic /csr/:id route. */}
          <Route path="/csr/clients" element={
            <RoleBasedRoute allowedRoles={[ROLES.SUPER_ADMIN, ROLES.ADMIN]}>
              <CSRClientsPage />
            </RoleBasedRoute>
          } />
          <Route path="/csr/branding" element={
            <RoleBasedRoute allowedRoles={[ROLES.SUPER_ADMIN, ROLES.ADMIN]}>
              <CSRBrandingPage />
            </RoleBasedRoute>
          } />
          {/* The signed-in user's own page, inside the CSR shell. The rail's
              account menu used to point at /profile, which renders under TTA's
              layout — clicking it dropped a CSR operator out of CSR entirely.
              No grant gate: everyone who reached this shell has an account.
              Static path must precede the dynamic /csr/:id route. */}
          <Route path="/csr/account" element={<CSRAccountPage />} />
          <Route path="/csr/:id" element={
            <GrantedRoute module="csr">
              <CSRProjectDetailPage />
            </GrantedRoute>
          } />
          </Route>

          {/* Preview as funder (D-018): the funder portal for one grant, shown
              to staff full width in the portal's own shell, not the CSR one.
              Three segments, so /csr/:id cannot swallow it. */}
          <Route path="/csr/:id/funder-preview" element={
            <GrantedRoute module="csr">
              <FunderPreviewPage />
            </GrantedRoute>
          } />
        </Route>

        {/* External CSR funder portal — own shell, no TTA sidebar. Outside
            RequireAuth so a signed-out funder lands on their own page, not
            the staff /login; FunderRoute keeps the role gate for a session. */}
        <Route path="/client" element={
          <FunderRoute>
            <ClientPortalPage />
          </FunderRoute>
        } />

        {/* FALLBACK */}
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </ErrorBoundary>
  );
}

export default App;
