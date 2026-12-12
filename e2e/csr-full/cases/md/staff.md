# CSR staff screens (other than grants) and CSR roles: test-case inventory

Read from the live-commit trees only:
- Frontend: `D:/tta-vendor-dup-fe/src` (FE)
- Backend: `D:/tta-csr-integ-be/backend` (BE)

All on-screen text below is copied from the code. Text in quotes is exact; `<x>` marks a value that comes from data.

Notes for the Playwright script:
- The CSR rail starts collapsed (`DashboardLayout.jsx:104-110`, localStorage `tta_sidebar`). Collapsed, a rail item shows only its icon, and the label is a tooltip (`SidebarFrame.jsx:28-60`). Click "Toggle sidebar" first, or set `localStorage.tta_sidebar = 'open'`, or select links by `href`.
- API base is `REACT_APP_API_URL` (`/api`). FE error text for a refused JSON request is built in `services/api.js:153-170`: `data.message || data.detail`; otherwise `"<field>: <first message>"`.
- A DRF permission class with no `message` refuses with DRF's default "You do not have permission to perform this action." DRF here is `>=3.13,<3.15` (`requirements.txt`), where an `OR`-composed permission also falls back to that default.

---

## 1. Routes in this area

| Route | Gate (FE) | Component | Source |
|---|---|---|---|
| `/csr/login` | public | CSRLogin | `App.js:106` |
| `/csr` | `GrantedRoute module="csr"` | CSRDashboard | `App.js:212-216` |
| `/csr/activities/new?project=<grantId>` | `GrantedRoute csr edit`, denied → CSRNoEditAccess | CSRActivityFormPage | `App.js:243-247` |
| `/csr/activities/:id/edit` | same | CSRActivityFormPage | `App.js:248-252` |
| `/csr/activities` | redirect to `/csr` | – | `App.js:298` |
| `/csr/activity-types` | redirect to `/csr` | – | `App.js:349` |
| `/csr/partners` | csr view | CSRPartnersPage | `App.js:301-305` |
| `/csr/partners/new` | csr edit, denied → CSRNoEditAccess | CSRPartnerFormPage | `App.js:306-310` |
| `/csr/partners/:id/edit` | csr edit, denied → CSRNoEditAccess | CSRPartnerFormPage | `App.js:311-315` |
| `/csr/partners/:id` | csr view | CSRPartnerDetailPage | `App.js:316-320` |
| `/csr/contacts` | csr view | CSRContactsPage | `App.js:323-327` |
| `/csr/contacts/new?project=<grantId>` | csr edit, denied → CSRNoEditAccess | CSRContactFormPage | `App.js:267-271` |
| `/csr/contacts/:id/edit` | csr edit, denied → CSRNoEditAccess | CSRContactFormPage | `App.js:272-276` |
| `/csr/programmes` | csr view | CSRProgrammesPage | `App.js:329-333` |
| `/csr/reports` | csr view | CSRReportsPage | `App.js:334-338` |
| `/csr/reports/new?project=<grantId>` | csr edit, denied → CSRNoEditAccess | CSRReportFormPage | `App.js:253-257` |
| `/csr/reports/:id/edit` | csr edit, denied → CSRNoEditAccess | CSRReportFormPage | `App.js:258-262` |
| `/csr/branding` | `RoleBasedRoute [SUPER_ADMIN, ADMIN]` | CSRBrandingPage | `App.js:357-361` |
| `/csr/account` | none; signed in only (RequireAuth) | CSRAccountPage | `App.js:367` |
| `/admin` (Admin > CSR) | `RoleBasedRoute [SUPER_ADMIN, ADMIN]` | AdminPage | `App.js:192-196` |
| `/unauthorized` | public | Unauthorized ("Access Denied") | `App.js:108` |

Every `/csr/*` route except `/csr/login` sits inside `RequireAuth` and the CSR shell, `DashboardLayout sidebar={CSRSidebar}` (`App.js:110, 211`). Outside this area, but in the roles matrix: `/csr/projects`, `/csr/projects/new`, `/csr/projects/:id/edit`, `/csr/:id`, `/csr/:id/funder-preview`, `/csr/utilisation`, `/csr/expenses/new` and `/csr/clients`.

## 2. API endpoints used in this area

| Method + path | Caller | Server permission | Source (BE) |
|---|---|---|---|
| POST `/api/auth/login/` | CSRLogin | public | `accounts/views.py:90-121` |
| POST `/api/auth/otp/request/` | CSRLogin | public | `otp/views.py:29-110` |
| POST `/api/auth/otp/verify/` | CSRLogin | public; refuses an inactive account and CSR_CLIENT | `otp/views.py:115-182` |
| GET `/api/permissions/me/` | AuthContext | IsAuthenticated | `permissions/views.py:214-225` |
| GET `/api/csr/projects/` | Dashboard, Reports, Branding | ModulePermission csr (view) | `csr/views.py:128-131, 211` |
| GET `/api/csr/projects/:id/` | Activity form | csr view | same |
| GET `/api/csr/projects/:id/trials/` | Activity form | csr view | `csr/views.py:260-261` |
| GET `/api/csr/projects/:id/utilisation-certificate/` | Dashboard | ModulePermission csr (view); `csr_certificate` left the registry (D-045) | `csr/views.py` (UtilisationCertificateView) |
| GET/POST `/api/csr/activities/`; GET/PUT/PATCH/DELETE `/api/csr/activities/:id/` | Activity form, Activities tab | csr view to read; csr edit to POST, PUT, PATCH or DELETE | `csr/views.py:545-577`, `permissions/rules.py:15-32` |
| GET/POST `/api/csr/activities/:id/photos/`; GET/DELETE `/api/csr/activities/:id/photos/:photoId/` | ActivityPhotos | csr view / csr edit | `csr/views.py:556-577` |
| GET `/api/csr/activity-types/` | Activity form, Activities tab, Admin | ReadCatalogPermission (ADMIN/SUPER_ADMIN role or csr view) | `csr/views.py:52-61, 306-318` |
| POST/PUT/DELETE `/api/csr/activity-types/[:id/]` | Admin > CSR > Activity Types | IsAdminRole ("Admins only."); DELETE in use → 409 | `csr/views.py:43-49, 310-337` |
| GET `/api/csr/partners/` | Activity form, Contact form | ReadCatalogPermission | `csr/views.py:367-382` |
| GET/POST `/api/csr/partner-records/`; GET/PATCH/DELETE `/api/csr/partner-records/:id/` | Partners pages, Contact form | csr view / csr edit | `csr/views.py:385-430` |
| GET `/api/csr/partner-records/vendor-options/` | Partner form (new) | csr view | `csr/views.py:432-438` |
| GET `/api/csr/partner-records/:id/delivered/` | Partner detail | csr view | `csr/views.py:454-497` |
| GET/POST `/api/csr/people/`; PUT/DELETE `/api/csr/people/:id/` | Contacts page, Contact form | GET: ReadCatalogPermission; POST/PUT: IsAdminRole OR csr edit; DELETE: IsAdminRole | `csr/views.py:704-739` |
| GET/POST `/api/csr/contacts/`; GET/PUT `/api/csr/contacts/:id/` | Contact form | csr view / csr edit | `csr/views.py:742-757` |
| GET `/api/config/?category=training_programme&active=true` | Programmes page, Activity form (useFreshConfigList) | ReadOpenModulePermission (any signed-in internal user) | `config/views.py:267-289` |
| GET `/api/config/?category=partner_category&active=true` | Partner form | same | same |
| POST `/api/config/bulk/`, DELETE `/api/config/:id/`, POST `/api/config/rename/` | Programmes page, Admin | category `training_programme` (and the merged `workshop_name`): csr edit, and `config` edit alone is refused (D-048); every other category: `config` edit | `config/views.py:242-288` |
| GET `/api/auth/profile/` | Account page ("Last signed in") | IsAuthenticated; `last_login` is written on every sign-in | `accounts/views.py:93-96, 154-165`; `otp/views.py:188-189` |
| GET/POST `/api/csr/reports/`; GET/PUT/DELETE `/api/csr/reports/:id/` (JSON or multipart `data` + `file`/`removeFile`) | Reports page, Report form | csr view / csr edit | `csr/views.py:155-198, 580-631` |
| GET/POST/DELETE `/api/csr/reports/:id/file/` | ReportFileButton, Report form | csr view (GET) / csr edit | `csr/views.py:605-631` |
| GET/POST `/api/csr/branding/`; PUT/DELETE `/api/csr/branding/:id/` (JSON or multipart) | Branding page | IsAdminRole for every method | `csr/views.py:499-508` |
| POST/DELETE `/api/csr/branding/:id/image/(logo|login-image)/` | (API only; page uses multipart save) | IsAdminRole | `csr/views.py:523-542` |

## 3. Roles matrix

Where the checks live:
- FE: `GrantedRoute` (`auth/GrantedRoute.jsx:13-64`) reads `perms.grants` for every non-super user, ADMIN included. It falls back to the role list `[SUPER_ADMIN, ADMIN]` only when `/permissions/me/` failed.
- FE: `RoleBasedRoute` (`auth/RoleBasedRoute.jsx`) for Branding, Funders and Admin.
- FE: `useGrants` (`auth/useGrants.js`) drives the rail and in-page buttons. It has `isAdminRole` for SUPER_ADMIN or ADMIN.
- FE: `DashboardLayout.jsx:166-168` sends CSR_CLIENT to `/client` from every page in the shell.
- FE: `ProtectedByPermission` and `usePermission` are not used anywhere in CSR or the CSR rail (grep of `components/csr`, `components/layout`).
- BE: `ModulePermission` (`permissions/enforcement.py:57-94`). It allows a SUPER_ADMIN, denies CSR_CLIENT before any grant lookup, and otherwise maps the request to a grant: GET needs view, POST needs edit plus can_create, PUT and PATCH need edit, DELETE needs edit plus can_delete (`rules.py:15-32`; csr has create and delete: `registry.py:32`; `csr_certificate` left the registry with D-045, so a stored row for it gates nothing). Its refusal reads "You do not have permission to perform this action on this module."
- BE: `IsAdminRole` ("Admins only.") and `ReadCatalogPermission` (`csr/views.py:43-61`).
- BE: ADMIN is not bypassed by `ModulePermission`, but an ADMIN always has csr VIEW from its role (D-046, `enforcement.py` `ROLE_IMPLIED_VIEW`, also reported by `/api/permissions/me/`). Reads pass; writes need the csr edit grant.

Legend: open = the page renders. /unauth = redirect to `/unauthorized` ("Access Denied"). NoEdit = CSRNoEditAccess ("You can view CSR, but not change it"). →/client = DashboardLayout redirect.

| Item | SUPER_ADMIN | ADMIN (role; csr view always, D-046) | Staff with csr edit (REP / CSR_OPS / ADMIN) | Staff with csr view only | Leftover `csr_certificate` row only (no csr; gates nothing, D-045) | TTA user, no csr grant | CSR_CLIENT (funder) |
|---|---|---|---|---|---|---|---|
| `/csr/login` sign-in lands on | `/csr` | `/csr` | `/csr` | `/csr` | `/csr` → /unauth | `/csr` → /unauth | `/client` |
| `/login` sign-in lands on | `/dashboard` | `/dashboard` | `/csr` if it holds no TTA module (AuthContext.jsx:33-38,126), else `/dashboard` | same | `/dashboard` | `/dashboard` | `/client` |
| `/csr`, `/csr/partners`, `/csr/partners/:id`, `/csr/contacts`, `/csr/programmes`, `/csr/reports` | open | open | open | open | /unauth | /unauth | →/client |
| `/csr/utilisation` (not this area) | open | open | open | open | /unauth | /unauth | →/client |
| `/csr/activities/new`, `/csr/activities/:id/edit`, `/csr/reports/new`, `/csr/reports/:id/edit`, `/csr/contacts/new`, `/csr/contacts/:id/edit`, `/csr/partners/new`, `/csr/partners/:id/edit` | open | open with csr edit, else NoEdit | open | NoEdit | /unauth | /unauth | →/client |
| `/csr/expenses/new` (not this area) | open | open with csr edit, else NoEdit | open | NoEdit | /unauth | /unauth | →/client |
| `/csr/branding`, `/csr/clients` | open | open (role) | /unauth unless ADMIN role | /unauth unless ADMIN role | /unauth | /unauth | →/client |
| `/csr/account` | open | open | open | open | open | open | →/client |
| `/admin` (Admin > CSR) | open | open | /unauth unless ADMIN role | same | /unauth | /unauth | →/client |
| Rail: "Dashboard", "Projects", "Partners", "Contacts", "Programmes & Workshops", "Reports", "Work Utilisation" | yes | yes | yes | yes | no | no | – |
| Rail: "Funders", "Branding" | yes | yes | only if ADMIN role | only if ADMIN role | no | no | – |
| Rail: "Switch to TTA" | yes | yes | if it views any of trials, vendors, workorders, payments, reps, courier, config | same | same | same | – |
| Dashboard "New Project" | yes | if csr edit | yes | no | – | – | – |
| Partners "Add partner"; detail "Edit" / "Remove" | yes | if csr edit | yes | no | – | – | – |
| Contacts "Add person" / "Edit" | yes | yes (isAdminRole) | yes | no | – | – | – |
| Contacts "Delete" | yes | yes | only if ADMIN role | only if ADMIN role | – | – | – |
| Programmes Add / Edit / Delete | yes | only if csr edit | yes | no ("You can view this list…") | – | – | – |
| Grant Activities tab "Add Activity", pencil, bin, date-passed prompt | yes | if csr edit | yes | no (row expands instead) | – | – | – |
| Admin > CSR > Funder Organisations / CSR Partner Types writes | yes | needs `config` edit grant on server | – | – | – | – | – |
| Admin > CSR > Activity Types add / edit / delete | yes | yes (IsAdminRole) | 403 "Admins only." if not ADMIN | 403 | 403 | 403 | 403 |
| API `/api/csr/activities|reports|contacts|partner-records|projects` read | 200 | 200 | 200 | 200 | 403 (module msg) | 403 (module msg) | 403 (module msg) |
| API same, write | 2xx | needs csr edit | 2xx | 403 (module msg) | 403 | 403 | 403 |
| API `/api/csr/activity-types/` GET, `/api/csr/partners/` GET, `/api/csr/people/` GET | 200 | 200 (role) | 200 | 200 | 403 (default msg) | 403 (default msg) | 403 (default msg) |
| API `/api/csr/people/` POST / PUT | 2xx | 2xx (role) | 2xx | 403 (default msg) | 403 | 403 | 403 |
| API `/api/csr/people/:id/` DELETE | 204 / 409 | 204 / 409 | 403 "Admins only." | 403 "Admins only." | 403 | 403 | 403 |
| API `/api/csr/branding/*` any method | 2xx | 2xx | 403 "Admins only." | 403 "Admins only." | 403 | 403 | 403 |
| API `/api/config/` write, category `training_programme` | 2xx | 2xx only with csr edit (`config` edit alone: 403, D-048) | 2xx | 403 (module msg) | 403 | 403 | 403 |
| API `/api/csr/projects/:id/utilisation-certificate/` | 200 | 200 | 200 | 200 | 403 | 403 | 403 |

"module msg" = "You do not have permission to perform this action on this module." "default msg" = "You do not have permission to perform this action."

---

## 4. Test cases

### A. Login, shell, rail, account, no-edit page

### S-01 CSR login page renders
- Role: signed out
- Pre: none
- Steps:
  1. Open `/csr/login`.
- Expect: heading "Welcome back". Line "Together, we create opportunities that change lives through football." Inputs with placeholders "Email address" and "Password". Text "Forgotten your password? Ask your administrator to reset it." Buttons "Log in" and "Use a one-time code", with the divider "or". No sidebar.
- Writes data: no
- Server rule: no
- Source: FE `App.js:106`, `CSRLogin.jsx:414, 421, 434, 458, 495, 499, 510`

### S-02 Login form validation (empty)
- Role: signed out
- Pre: none
- Steps:
  1. Open `/csr/login`.
  2. Click "Log in" with both fields empty.
- Expect: helper "Email is required" under the email field and "Password is required" under the password field. No request is sent.
- Writes data: no
- Server rule: no
- Source: FE `CSRLogin.jsx:203-212`, `utils/validation.js:14,51`

### S-03 Login form validation (format)
- Role: signed out
- Pre: none
- Steps:
  1. Type "abc" in "Email address" and "12345" in "Password".
  2. Click "Log in".
- Expect: "Please enter a valid email address" and "Password must be at least 6 characters long".
- Writes data: no
- Server rule: no
- Source: FE `utils/validation.js:23,59`

### S-04 Wrong credentials
- Role: signed out
- Pre: an existing user email
- Steps:
  1. Enter that email and a wrong password of 6 or more characters.
  2. Click "Log in".
- Expect: the button reads "Signing in..." while it waits, then an error Alert "Invalid email or password". The user stays on `/csr/login`.
- Writes data: no
- Server rule: yes. POST `/api/auth/login/` → 401 `{message: 'Invalid email or password'}`
- Source: FE `CSRLogin.jsx:214-226`, `services/api.js:301-325`; BE `accounts/views.py:112-115`

### S-05 Disabled account refused
- Role: signed out
- Pre: a user with is_active=false
- Steps:
  1. Sign in with that user's correct password.
  2. Sign in with the same email and a wrong password.
- Expect: Alert "Invalid email or password", the same answer as a wrong password, so the screen does not say the account exists. The user stays on `/csr/login`.
- Writes data: no
- Server rule: yes. POST `/api/auth/login/` with the correct password → 401 `{success: false, message: 'Invalid email or password'}`, no tokens; identical to the 401 for the same email with a wrong password. Deliberate: the email backend refuses an inactive user before the view's "Account is disabled" branch (`accounts/views.py:106-110`, unreachable) can run, and a backend test pins the generic answer.
- Source: BE `accounts/backends.py:20`, `accounts/views.py:112-115`, `csr/tests.py:1109-1122`

### S-06 Staff sign-in lands on CSR dashboard
- Role: staff with csr view (any role except CSR_CLIENT)
- Pre: the account exists
- Steps:
  1. On `/csr/login`, enter valid credentials.
  2. Click "Log in".
- Expect: the URL becomes `/csr`. The header reads "CSR Dashboard" and the breadcrumb "Home / CSR Dashboard".
- Writes data: no
- Server rule: no
- Source: FE `CSRLogin.jsx:216-218`, `DashboardLayout.jsx:38`

### S-07 Funder signing in at the CSR door goes to the portal
- Role: CSR_CLIENT
- Pre: an active funder login
- Steps:
  1. On `/csr/login`, sign in with the funder's credentials.
- Expect: the URL becomes `/client` (the funder portal). No CSR rail is shown.
- Writes data: no
- Server rule: no (login allows it)
- Source: FE `CSRLogin.jsx:100-106, 218`

### S-08 Already signed in: CSR login redirects
- Role: staff with csr view, already signed in; and CSR_CLIENT, already signed in
- Pre: an active session
- Steps:
  1. Open `/csr/login`.
- Expect: staff are sent to `/csr`. CSR_CLIENT is sent to `/client`.
- Writes data: no
- Server rule: no
- Source: FE `CSRLogin.jsx:135-140`

### S-09 TTA user without csr grant signs in at CSR door
- Role: TTA user (REP) with no csr grant
- Pre: an account with TTA grants only
- Steps:
  1. Sign in on `/csr/login`.
- Expect: the user lands on `/unauthorized` with "Access Denied", "You don't have permission to access this page. Please contact your administrator if you believe this is an error." and the buttons "Go Back" and "Dashboard".
- Writes data: no
- Server rule: no (FE gate)
- Source: FE `CSRLogin.jsx:218`, `GrantedRoute.jsx:52-56`, `Unauthorized.jsx:47-79`

### S-10 One-time code: invalid phone
- Role: signed out
- Pre: none
- Steps:
  1. On `/csr/login`, click "Use a one-time code".
  2. Type "12345" in "10-digit mobile number".
  3. Click "Send code".
- Expect: helper "Enter a valid 10-digit mobile number." No request is sent. "Back to password" returns to the password form.
- Writes data: no
- Server rule: also enforced at POST `/api/auth/otp/request/` → 400 "Enter a valid 10-digit mobile number."
- Source: FE `CSRLogin.jsx:151-158, 540-545`; BE `otp/views.py:39`

### S-11 One-time code: send, countdown, wrong code
- Role: staff with a phone on their account
- Pre: an OTP backend (or a test stub)
- Steps:
  1. Click "Use a one-time code", enter the 10-digit number, click "Send code".
  2. Check the text, then type "12" and click "Verify and sign in".
  3. Type a wrong 6-digit code and click "Verify and sign in".
- Expect:
  - After step 1: "We sent a 6-digit code to <phone>." and "Resend available in 60s", counting down. When it reaches 0 a "Resend code" link appears. "Use a different number" goes back to the phone step.
  - After step 2: "Enter the 6-digit code sent to your phone."
  - After step 3: the server message "Incorrect OTP. <n> attempt(s) left."
- Writes data: yes (an OTP row)
- Server rule: yes. POST `/api/auth/otp/verify/` → 400 with that message
- Source: FE `CSRLogin.jsx:183-200, 552-616`; BE `otp/views.py:162`

### S-12 One-time code refused for a funder
- Role: CSR_CLIENT with a phone
- Pre: a funder user with a phone
- Steps:
  1. At `/csr/login`, request and enter a valid code for the funder's phone.
- Expect: error "This login method is not available for your account."
- Writes data: no (no session)
- Server rule: yes. 403 from POST `/api/auth/otp/verify/`
- Source: BE `otp/views.py:178-181`

### S-13 TTA sidebar door into CSR
- Role: staff with csr view and at least one TTA module
- Pre: grants
- Steps:
  1. Sign in on `/login`.
  2. In the TTA sidebar click "CSR".
- Expect: the URL becomes `/csr` and the CSR rail replaces the TTA sidebar.
- Writes data: no
- Server rule: no
- Source: FE `Sidebar.jsx:51, 82`

### S-14 CSR-only user is sent into CSR from the TTA login
- Role: staff with csr view only (no trials, reps, vendors, workorders, payments, courier or config)
- Pre: grants
- Steps:
  1. Sign in on `/login`.
- Expect: once the grants load, the URL is replaced with `/csr`.
- Writes data: no
- Server rule: no
- Source: FE `AuthContext.jsx:23-38, 121-127`

### S-15 Rail items for a CSR editor without TTA modules
- Role: staff (REP or CSR_OPS) with csr edit only
- Pre: grants
- Steps:
  1. Open `/csr` and click "Toggle sidebar".
- Expect: in order: "Dashboard", "Projects", "Partners", "Contacts", "Programmes & Workshops", "Reports", "Work Utilisation". There is no "Funders", no "Branding" and no "Switch to TTA". The rail title is "CSR" with the subtitle "Project Delivery". The footer reads "Building a better tomorrow through meaningful action today."
- Writes data: no
- Server rule: no
- Source: FE `CSRSidebar.jsx:205-232, 182`

### S-16 Rail for ADMIN / SUPER_ADMIN
- Role: SUPER_ADMIN; ADMIN with csr view
- Pre: none
- Steps:
  1. Open `/csr` with the rail open.
- Expect: the rail lists every item in S-15, then a divider, "Funders" and "Branding", then a divider and "Switch to TTA".
- Writes data: no
- Server rule: no
- Source: FE `CSRSidebar.jsx:195, 205-231`

### S-17 "Switch to TTA" visibility and target
- Role: (a) csr-only staff; (b) staff with csr plus e.g. a vendors view grant
- Pre: grants
- Steps:
  1. Open the rail in each session.
  2. In session (b), click "Switch to TTA".
- Expect: (a) has no "Switch to TTA". (b) has it, and clicking it goes to `/`, which redirects to `/dashboard` (the TTA layout).
- Writes data: no
- Server rule: no
- Source: FE `CSRSidebar.jsx:41, 206, 231`, `App.js:89-97`

### S-18 Active rail item on a grant page
- Role: csr view
- Pre: a grant with id G
- Steps:
  1. Open `/csr/G`.
  2. Open `/csr/partners`.
- Expect: on `/csr/G` "Projects" is highlighted. On `/csr/partners` only "Partners" is highlighted.
- Writes data: no
- Server rule: no
- Source: FE `CSRSidebar.jsx:54-81, 190-192, 221`

### S-19 Rail account menu: Account and Sign out
- Role: any staff in the CSR shell
- Pre: signed in
- Steps:
  1. Click the account row (aria-label "Account menu for <name>").
  2. Click "Account".
  3. Reopen the menu and click "Sign out".
- Expect: "Account" opens `/csr/account`. "Sign out" ends the session and lands on `/csr/login`.
- Writes data: no
- Server rule: no
- Source: FE `CSRSidebar.jsx:110-166`

### S-20 Account page content
- Role: staff with csr edit
- Pre: signed in
- Steps:
  1. Open `/csr/account`.
- Expect:
  - Heading "Account" and the line "Who you are signed in as, and what this account can reach.".
  - Facts "Role" = `<role>`, "Email", and "Last signed in" = the date and time of this account's last sign-in, read from the profile's `last_login` (for example "12 Dec 2026, 09:30 am"; "Not recorded" if it has never been written; "Could not load" if the profile read fails). There is no "Signed in at" fact and, since the profile carries no active flag, no "Status" fact (D-048: real data, not fixed text).
  - Under "Access", with the note "Access is granted per module by an administrator. Ask one to change anything here.", one row each: "CSR" Edit, "Payments", "Work orders", "Vendors", each reading "Edit", "View" or "No access" from the grants. No "Utilisation certificate" row (D-045).
  - A "Sign out" button.
- Writes data: no
- Server rule: yes. GET `/api/auth/profile/`; every sign-in writes `last_login`
- Source: FE `CSRAccountPage.jsx:22-28, 42-60, 95-108`; BE `accounts/views.py:93-96`; FE test `CSRAccountPage.test.jsx`

### S-21 Account page sign out
- Role: any staff
- Pre: signed in
- Steps:
  1. On `/csr/account` click "Sign out".
- Expect: the URL becomes `/csr/login` and opening `/csr` afterwards returns to `/csr/login`.
- Writes data: no
- Server rule: no
- Source: FE `CSRAccountPage.jsx:65-68`, `loginDoor.js:188`

### S-22 Header back button on CSR sub-pages
- Role: csr view
- Pre: none
- Steps:
  1. Open `/csr`, then click "Partners".
  2. Click "Go back".
- Expect: "Go back" is absent on `/csr` and present on `/csr/partners`. Clicking it returns to `/csr`.
- Writes data: no
- Server rule: no
- Source: FE `DashboardLayout.jsx:191-201`

### S-23 Session expiry inside CSR returns to the CSR door
- Role: any staff
- Pre: a session whose refresh token is invalid
- Steps:
  1. On `/csr/reports`, invalidate both tokens (clear `tta_refresh` and corrupt `tta_token`).
  2. Reload the page.
- Expect: the user is redirected to `/csr/login`, not `/login`.
- Writes data: no
- Server rule: yes (401 then a failed refresh)
- Source: FE `loginDoor.js:184-188, 199-209`, `services/api.js:94-134`

### S-24 View-only user opening an edit route
- Role: staff with csr view only
- Pre: a grant G
- Steps:
  1. Open `/csr/activities/new?project=G`.
- Expect: in the CSR shell, "You can view CSR, but not change it" and "Ask an admin for edit access to make this change.", with a "Go back" button that goes to the previous page. The same happens on `/csr/partners/new`, `/csr/reports/new?project=G` and `/csr/contacts/new?project=G`.
- Writes data: no
- Server rule: no (FE); the server would also refuse the write (see S-38)
- Source: FE `GrantedRoute.jsx:53-55`, `CSRNoEditAccess.jsx:7-19`, `App.js:243-276, 306-315`

### S-25 No CSR grant at all opening an edit route
- Role: TTA user with no csr grant
- Pre: none
- Steps:
  1. Open `/csr/partners/new`.
- Expect: redirect to `/unauthorized` ("Access Denied"), not the no-edit page.
- Writes data: no
- Server rule: no
- Source: FE `GrantedRoute.jsx:55-56`

### S-26 Funder kept out of the CSR shell
- Role: CSR_CLIENT
- Pre: a signed-in funder
- Steps:
  1. Open `/csr`, then `/csr/account`, then `/csr/branding`.
- Expect: each one redirects to `/client`. No CSR rail is ever drawn.
- Writes data: no
- Server rule: yes. Any `/api/csr/...` call → 403 "You do not have permission to perform this action on this module." (`/api/csr/branding/` → "Admins only.")
- Source: FE `DashboardLayout.jsx:166-168`; BE `enforcement.py:64-67`

### S-27 Old routes redirect
- Role: csr view
- Pre: none
- Steps:
  1. Open `/csr/activities`.
  2. Open `/csr/activity-types`.
- Expect: both land on `/csr` (the dashboard).
- Writes data: no
- Server rule: no
- Source: FE `App.js:298, 349`

### S-28 A leftover csr_certificate row and the rail
- Role: staff holding only a stored `csr_certificate` row (no csr grant)
- Pre: none
- Steps:
  1. Sign in on `/csr/login`.
  2. Open `/csr/account` and look at the rail.
- Expect:
  - After step 1: redirect to `/unauthorized`.
  - On `/csr/account` the rail has no item at all: every CSR item needs csr view, and the row grants nothing since D-045 (before, "Dashboard" and "Work Utilisation" were shown and led to "Access Denied").
- Writes data: no
- Server rule: GET `/api/csr/projects/` → 403 module msg; `/api/permissions/me/` does not report `csr_certificate`
- Source: FE `CSRSidebar.jsx:220-226`; BE `permissions/registry.py:28-32`, `permissions/views.py:83-90`

### B. Dashboard

### S-29 Dashboard with open grants
- Role: csr edit
- Pre: at least 2 open grants (status not Closed) with sanctioned amounts and different funders; optionally tagged expenses
- Steps:
  1. Open `/csr`.
- Expect:
  - Stat cards "Total Sanctioned" (trend "<n> open grants"), "Utilised" (trend "<x>% of sanction"), "Remaining" (trend "<y>% left", or "overspent") and "Not counted" (trend "nothing pending" or "<n> expenses").
  - Panel "Statistic" with "By funder", the rows "Utilised" and "Remaining", a donut and one legend row per funder.
  - Quick actions "New Project", "Projects", "Reports" and "Utilisation".
  - A meter "Utilisation" with "<p>%" and "<₹> counted of <₹>".
  - Panel "Sanctioned by grant" with "Open grants", "Total sanctioned" and the key "Sanctioned" / "Utilised", with one bar pair per grant (8 at most).
- Writes data: no
- Server rule: no
- Source: FE `CSRDashboard.jsx:127-175, 188-226, 272-371`

### S-30 Dashboard with no open grants
- Role: csr view
- Pre: no grants, or all Closed
- Steps:
  1. Open `/csr`.
- Expect: "Total Sanctioned", "Utilised" and "Remaining" show "—". The trends read "0 open grants" and "no open grants". "Not counted" shows "₹0" and "nothing pending". Both panels show "No grants yet.". No "₹0" appears in the grant money figures.
- Writes data: no
- Server rule: no
- Source: FE `CSRDashboard.jsx:127-165, 232, 307-308, 365-366`; test `CSRDashboard.noGrants.test.jsx:43`

### S-31 Closed grants excluded from totals
- Role: csr view
- Pre: one open grant of ₹10 L and one Closed grant of ₹5 L
- Steps:
  1. Open `/csr`.
- Expect: "Total Sanctioned" shows "₹10.00 L" with "1 open grant". The Closed grant is not in the bars or the donut.
- Writes data: no
- Server rule: no
- Source: FE `CSRDashboard.jsx:200, 228-229`

### S-32 Untagged-but-tagged money warning
- Role: csr view
- Pre: an open grant whose certificate has excludedItems (tagged expenses not counted)
- Steps:
  1. Open `/csr`.
- Expect: "Not counted" shows the amount with "<n> expense(s)", and the meter shows "<₹> tagged, not yet counted".
- Writes data: no
- Server rule: no
- Source: FE `CSRDashboard.jsx:155-163, 216-220, 343-345`

### S-33 Quick action "New Project" hidden for view-only
- Role: csr view only
- Pre: none
- Steps:
  1. Open `/csr`.
- Expect: the quick actions are "Projects", "Reports" and "Utilisation" only.
- Writes data: no
- Server rule: no
- Source: FE `CSRDashboard.jsx:170-175, 322`

### S-34 Quick action navigation
- Role: csr edit
- Pre: none
- Steps:
  1. Click "New Project", go back, click "Projects", go back, click "Reports", go back, click "Utilisation".
- Expect: the URLs are `/csr/projects/new`, `/csr/projects`, `/csr/reports` and `/csr/utilisation`.
- Writes data: no
- Server rule: no
- Source: FE `CSRDashboard.jsx:170-175, 323`

### S-35 Bar tooltip
- Role: csr view
- Pre: at least 1 open grant
- Steps:
  1. Hover a bar pair in "Sanctioned by grant".
- Expect: a tooltip with the grant name, "Sanctioned <₹>" and "Utilised <₹>".
- Writes data: no
- Server rule: no
- Source: FE `CSRDashboard.jsx:74-109`

### C. Activities (create, edit, list on the grant's Activities tab)

### S-36 Add Activity opens the form for that grant
- Role: csr edit
- Pre: grant G (name N, a TTA project and season), at least one activity type
- Steps:
  1. Open `/csr/G` and click the tab "Activities (<n>)".
  2. Click "Add Activity".
- Expect: the URL is `/csr/activities/new?project=G`. The header reads "New Activity". The breadcrumb is a button "<N>", then "/", then "New Activity". The context line reads "Grant: <N> · TTA project: <P> · <season>". The sections are "What happened", "Term & status", "Delivery" (with no type picked yet it reads as a generic activity: "Delivered By" and "Partner") and "Photos".
- Writes data: no
- Server rule: no
- Source: FE `CSRProjectDetailPage.jsx:1001-1008`, `CSRActivityFormPage.jsx:366-372, 415-433`, `DashboardLayout.jsx:59`

### S-37 Create activity with no grant in the URL
- Role: csr edit
- Pre: none
- Steps:
  1. Open `/csr/activities/new` with no `?project=`.
- Expect: "No grant selected", "An activity has to belong to a grant. Open it from the grant's Activities tab." and a "Back to projects" button that goes to `/csr/projects`. No form is shown.
- Writes data: no
- Server rule: projectId is required (serializer)
- Source: FE `CSRActivityFormPage.jsx:398-413`

### S-38 Required fields
- Role: csr edit
- Pre: grant G
- Steps:
  1. On `/csr/activities/new?project=G` click "Save" with "Title" and "Activity Type" empty.
- Expect: "Required" under "Title" and "Pick an activity type" under "Activity Type". No request is sent.
- Writes data: no
- Server rule: yes. POST without them → 400 (`title`, `activityTypeId` required)
- Source: FE `CSRActivityFormPage.jsx:249-264`; BE `csr/serializers.py:512-514`, `models.py:197-209`

### S-39 No activity types defined
- Role: csr edit
- Pre: the CSRActivityType table is empty
- Steps:
  1. Open `/csr/activities/new?project=G`.
- Expect: the "Activity Type" picker is disabled with the help "No activity types yet. They are added in Admin > CSR > Activity Types, by an admin.", and "Save" is disabled.
- Writes data: no
- Server rule: no
- Source: FE `CSRActivityFormPage.jsx:323, 448-464, 693`

### S-40 Activity type is a type-to-search combobox
- Role: csr edit
- Pre: types "Trial", "Workshop", "Training Programme" and "Community Event"; one with isMaster=true
- Steps:
  1. Click "Activity Type" (placeholder "Search activity types").
  2. Type "zzz".
  3. Clear the text and pick "Workshop".
  4. Click the "Clear selection" (x) button.
- Expect: the list opens. A master type shows the hint "Master template". Typing "zzz" shows "No activity type matches.". Picking puts "Workshop" in the box. The x clears it.
- Writes data: no
- Server rule: no
- Source: FE `CSRActivityFormPage.jsx:352-354, 448-460`, `CSRCombobox.jsx:126-189`

### S-41 Type cascade: Trial
- Role: csr edit
- Pre: grant G with trials, type "Trial"
- Steps:
  1. Pick Activity Type "Trial".
- Expect: a "Delivery" section with "What this trial was, and who ran it." and only "Linked Trial (optional)" (placeholder "Search this grant's trials", help "Link an existing trial, if this activity is one."). The options read "<trialCode> — <trialName>" and come only from this grant's trials. There is no "Delivered By" and no "Partner".
- Writes data: no
- Server rule: no (see Suspected defects D-8)
- Source: FE `CSRActivityFormPage.jsx:34-56, 164-171, 360-362, 613-627`; BE `csr/views.py:260-261`

### S-42 Type cascade: Workshop
- Role: csr edit
- Pre: type "Workshop", Programmes & Workshops list has entries
- Steps:
  1. Pick Activity Type "Workshop".
- Expect: under "Delivery", the pickers "Workshop" (placeholder "Search workshops", help "For a workshop activity. Leave blank otherwise."), "Delivered By" and "Partner". There is no "Linked Trial (optional)" and no "Training Programme".
- Writes data: no
- Server rule: no
- Source: FE `CSRActivityFormPage.jsx:48, 567-590`

### S-43 Type cascade: Training
- Role: csr edit
- Pre: type "Training Programme"
- Steps:
  1. Pick Activity Type "Training Programme".
- Expect: "Training Programme" (placeholder "Search training programmes", help "For a multi-month training. Pair it with the start and end dates above."), "Delivered By" and "Partner". Its options are the same list as the "Workshop" picker (Programmes & Workshops).
- Writes data: no
- Server rule: yes. Both fields accept only `training_programme` rows
- Source: FE `CSRActivityFormPage.jsx:54, 204-208, 592-611`; BE `csr/serializers.py:540-550`

### S-44 Type cascade: generic type
- Role: csr edit
- Pre: type "Community Event"
- Steps:
  1. Pick that type.
- Expect: "Delivery" with "What this activity was, and who ran it.", "Delivered By" and "Partner" only.
- Writes data: no
- Server rule: no
- Source: FE `CSRActivityFormPage.jsx:55, 566-570`

### S-45 Changing type clears fields that no longer apply
- Role: csr edit
- Pre: types Workshop and Trial
- Steps:
  1. Pick "Workshop", then a Workshop, "Delivered By" = "Partner — delivered by a partner" and a Partner.
  2. Change Activity Type to "Trial", then back to "Workshop".
- Expect: the Workshop, Delivered By ("—") and Partner are empty again.
- Writes data: no
- Server rule: no
- Source: FE `CSRActivityFormPage.jsx:239-247`

### S-46 Programmes list loading state (useFreshConfigList)
- Role: csr edit
- Pre: a slow GET `/api/config/?category=training_programme&active=true`
- Steps:
  1. Pick "Workshop" while the list is still loading.
- Expect: the help under Workshop reads "Loading workshops…" (for Training, "Loading training programmes…"). It does not read "No workshops yet". The picker and "Save" are disabled until the list arrives.
- Writes data: no
- Server rule: no
- Source: FE `useFreshConfigList.js:131-160`, `ConfigListHelp.jsx:166-178`, `CSRActivityFormPage.jsx:328-329, 581-588, 693`

### S-47 Programmes list fails to load
- Role: csr edit
- Pre: the config GET returns 500
- Steps:
  1. Pick "Workshop".
  2. Click "Retry" after the server recovers.
- Expect: "Could not load the workshops." with a "Retry" button, and "Save" disabled. Retry loads the list and enables Save. A generic type, which has no workshop field, can still be saved while the list is failing.
- Writes data: no
- Server rule: no
- Source: FE `ConfigListHelp.jsx:170-177`; test `CSRActivityFormPage.test.jsx:779, 823`

### S-48 Programmes list empty
- Role: csr edit
- Pre: no active `training_programme` rows
- Steps:
  1. Pick "Workshop", then a Training type.
- Expect: "No workshops yet. They are added in CSR > Programmes & Workshops." and "No training programmes yet. They are added in CSR > Programmes & Workshops." Both pickers are disabled.
- Writes data: no
- Server rule: no
- Source: FE `CSRActivityFormPage.jsx:584-588, 605-609`

### S-49 Status options and default
- Role: csr edit
- Pre: grant G
- Steps:
  1. Open a new activity and look at "Status" with no Start Date.
  2. Set "Start Date" to tomorrow.
  3. Set it to yesterday.
- Expect: "Status" offers exactly "Planned", "Completed" and "Cancelled". With no date it is "Completed". Tomorrow switches it to "Planned" and yesterday back to "Completed". Only "Start Date" and "End Date" exist (no third date). The help reads "Leave End blank for a single-day activity."
- Writes data: no
- Server rule: yes. Without a status the server applies the same default
- Source: FE `CSRActivityFormPage.jsx:20, 61-67, 221-228, 467-505`, `activityVisibility.js:45-47`; BE `csr/serializers.py:584-589`, `activity_dates.py`

### S-50 Picked status sticks
- Role: csr edit
- Pre: grant G
- Steps:
  1. Choose "Status" = "Cancelled".
  2. Change "Start Date" to a future date.
- Expect: "Status" stays "Cancelled".
- Writes data: no
- Server rule: no
- Source: FE `CSRActivityFormPage.jsx:226, 230-233`

### S-51 End date before start refused
- Role: csr edit
- Pre: grant G, a type
- Steps:
  1. Enter Title "T", pick a type, Start "2026-12-10", End "2026-12-01".
  2. Click "Save".
- Expect: "End date must be on or after the start date." under "End Date". No request is sent.
- Writes data: no
- Server rule: yes. 400 `endDate: End date must be on or after the start date.`
- Source: FE `CSRActivityFormPage.jsx:258-261, 489-497`; BE `csr/serializers.py:606-612`

### S-52 Funder line beside Save
- Role: csr edit
- Pre: a grant with showHeldBackToFunder off
- Steps:
  1. With "Visible to funder" on and Status "Completed", read the line beside "Save".
  2. Switch "Visible to funder" off.
  3. Turn it on again; set Status "Cancelled".
  4. Set Status "Planned" with End Date yesterday.
- Expect: (1) "Visible to funder". (2) "Not visible to funder". (3) "Not visible to funder". (4) "Not visible to funder". The help under the switch reads "The funder sees this activity, labelled Planned or Completed, unless you switch this off."
- Writes data: no
- Server rule: no
- Source: FE `activityVisibility.js:13-56`, `CSRActivityFormPage.jsx:541-556, 696`

### S-53 City comes from the grant's cities
- Role: csr edit
- Pre: grant G with 2 cities; grant H with none (an older grant: the server now refuses a new grant without cities, "Pick the cities this grant funds.")
- Steps:
  1. On a new activity of G, open "City" (placeholder "Search this grant's cities").
  2. Repeat on a new activity of H.
- Expect: G lists only its 2 cities as "<cityName>, <state>", with help "One of the cities this grant funds.". On H the picker is disabled with "This grant has no cities yet. Pick them on the grant first."
- Writes data: no
- Server rule: yes (see S-54)
- Source: FE `CSRActivityFormPage.jsx:173-188, 336-338, 355-357, 509-527`

### S-54 Server refuses a city outside the grant
- Role: csr edit (API)
- Pre: grant G, TrialCity C not in G's cities
- Steps:
  1. POST `/api/csr/activities/` with `projectId: G, trialCityId: C` plus a title and type.
- Expect: 400 `{trialCityId: ["That city isn't one of this grant's cities."]}`. In the UI this shows as "trialCityId: That city isn't one of this grant's cities." beside "Save".
- Writes data: no
- Server rule: yes
- Source: BE `csr/serializers.py:613-623`

### S-55 Delivered By: Partner requires a partner
- Role: csr edit
- Pre: a grant G
- Steps:
  1. Open `/csr/activities/new?project=G`, type a title, pick "Workshop".
  2. Set "Delivered By" = "Partner — delivered by a partner" and leave "Partner" empty.
  3. Click "Save".
- Expect: "Name the partner that delivered this, or set delivery to Self." under "Partner". No request is sent. The page and the server now use one wording.
- Writes data: no
- Server rule: yes. API 400 `partnerId: Name the partner that delivered this, or set delivery to Self.` (same wording)
- Source: FE `CSRActivityFormPage.jsx:261-265`; BE `csr/serializers.py` (CSRActivitySerializer.validate)

### S-56 Delivered By: Self disables and clears Partner
- Role: csr edit
- Pre: an active partner P1
- Steps:
  1. On a new activity, pick "Workshop" and Partner P1.
  2. Set "Delivered By" = "Self — delivered by TTA".
  3. Set "Delivered By" back to "Partner — delivered by a partner".
- Expect: step 2: the "Partner" picker is disabled with the help "Not needed — this one was delivered by TTA." and is empty: the partner picked earlier is cleared, so it is not saved with a Self activity. Step 3: "Partner" is enabled and still empty.
- Writes data: no
- Server rule: no (the server accepts Self with a partner on purpose; the form no longer sends one)
- Source: FE `CSRActivityFormPage.jsx:231-236, 643-650`

### S-57 Partner picker lists active CSR partners only
- Role: csr edit
- Pre: partner records P1 (active) and P2 (inactive)
- Steps:
  1. Open "Partner" (placeholder "Search partners").
- Expect: P1 is listed and P2 is not. The help reads "Partners added on the CSR Partners page.". With no partners at all it reads "No partners yet. Add one on the CSR Partners page."
- Writes data: no
- Server rule: yes. GET `/api/csr/partners/` filters `csr_partners__is_active=True`, and a write naming P2 gets 400 `partnerId: This vendor is not a CSR partner. Add it on the CSR Partners page first.`
- Source: FE `CSRActivityFormPage.jsx:190-202, 665-671`; BE `csr/views.py:367-382`, `partners.py:46-47`, `csr/serializers.py:169-181`

### S-58 Create activity: happy path
- Role: csr edit
- Pre: grant G with a city, type "Workshop", a programme, partner P1
- Steps:
  1. On `/csr/activities/new?project=G`: Title "Life skills session", Activity Type "Workshop", Start today, Status "Completed", City (first), Location "Ground 2", What happened "Ran a session".
  2. Workshop: pick the first. Delivered By: "Partner — delivered by a partner". Partner: P1.
  3. Click "Save".
- Expect: the button reads "Saving…", then the page goes to `/csr/G` on the Activities tab with the toast "Activity logged.". The new row shows: When = today ("dd Mon yyyy"); Activity "Life skills session" with "Visible to funder" under it; Location "<city> · Ground 2"; Type "Workshop"; Status "Completed".
- Writes data: yes
- Server rule: yes. POST `/api/csr/activities/`
- Source: FE `CSRActivityFormPage.jsx:274-321`, `CSRProjectDetailPage.jsx:371-381, 1024-1062`, `activityLocation.js`

### S-59 Activities tab list columns and footer
- Role: csr view
- Pre: grant G with 3 activities, one with Start+End dates
- Steps:
  1. Open `/csr/G` and the "Activities (3)" tab.
- Expect: column headers "When", "Activity", "Location", "Type" and "Status". The ranged row shows "<start> → <end>". The footer reads "Showing 3 of 3 activities logged on this grant". With none, it shows "No activities yet".
- Writes data: no
- Server rule: no
- Source: FE `CSRProjectDetailPage.jsx:66-69, 1024-1032, 1126-1131`

### S-60 Activity row details
- Role: csr view
- Pre: an activity linked to trial code TC1
- Steps:
  1. Click the chevron "Show details for activity <title>".
- Expect: a detail panel with "Location" (same value as the column) and "Linked to" = "trial TC1" (or "a workshop", "a training programme", "nothing else").
- Writes data: no
- Server rule: no
- Source: FE `CSRProjectDetailPage.jsx:1084-1124`

### S-61 View-only user on the Activities tab
- Role: csr view only
- Pre: grant G with activities, one Planned with a passed date
- Steps:
  1. Open the Activities tab and click a row.
- Expect: no "Add Activity" button, no pencil or bin, and no date-passed prompt. Clicking a row expands its details instead of opening the edit page.
- Writes data: no
- Server rule: no
- Source: FE `CSRProjectDetailPage.jsx:285, 1002, 1036-1043, 1063-1078, 1096`

### S-62 Edit activity loads the record
- Role: csr edit
- Pre: activity A on grant G
- Steps:
  1. On the Activities tab click the pencil "Edit activity <title>".
- Expect: the URL is `/csr/activities/A/edit`. The header reads "Edit Activity". The fields hold the stored values. The status keeps the stored value even if the date is changed.
- Writes data: no
- Server rule: no
- Source: FE `CSRActivityFormPage.jsx:108-152, 85`, `DashboardLayout.jsx:75`

### S-63 Edit activity: save
- Role: csr edit
- Pre: activity A
- Steps:
  1. Change "Title", then click "Save".
- Expect: back on `/csr/G`, Activities tab, toast "Activity updated.". The PUT body carries `projectId`.
- Writes data: yes
- Server rule: yes. PUT `/api/csr/activities/A/`
- Source: FE `CSRActivityFormPage.jsx:299-307`

### S-64 Edit an activity that does not exist
- Role: csr edit
- Pre: no activity 999999
- Steps:
  1. Open `/csr/activities/999999/edit`.
- Expect: "Activity not found" and "No activity could be loaded for reference 999999. It may have been deleted, or you may not have access to it.", with a "Back" button that goes to `/csr/projects`.
- Writes data: no
- Server rule: yes. GET → 404
- Source: FE `CSRActivityFormPage.jsx:381-396`

### S-65 Cancel leaves without saving
- Role: csr edit
- Pre: grant G
- Steps:
  1. On a new activity type a Title, then click "Cancel".
  2. Repeat, but click the breadcrumb "<grant name>".
- Expect: both return to `/csr/G` (Activities tab) with no toast and no new row.
- Writes data: no
- Server rule: no
- Source: FE `CSRActivityFormPage.jsx:266-272, 419-421, 690-692`

### S-66 Held entries stay visible on edit
- Role: csr edit
- Pre: activity A holding a city the grant has since dropped, a workshop Admin removed, and a partner now inactive
- Steps:
  1. Open `/csr/activities/A/edit`.
- Expect: City, Workshop and Partner still show their names (the workshop as "<name> (removed in TTA)").
- Writes data: yes, on Save (accepted unchanged)
- Server rule: yes. Held entries are accepted; a different retired entry is refused with "That workshop has been removed from the catalog. Pick one that is still listed, or have it added back first."
- Source: FE `CSRActivityFormPage.jsx:210-216, 330-350`; BE `csr/serializers.py:145-151, 184-211, 613-616, 625-638`

### S-67 Photos only after first save
- Role: csr edit
- Pre: grant G
- Steps:
  1. Open `/csr/activities/new?project=G` and look at "Photos".
- Expect: the sub-text "The funder's Overview leads with the latest activity photo." and the help "Save the activity first, then open it again to add photos.". There is no upload control.
- Writes data: no
- Server rule: no
- Source: FE `CSRActivityFormPage.jsx:679-685`

### S-68 Photos: upload and remove
- Role: csr edit
- Pre: activity A with 0 photos; one PNG under 4 MB
- Steps:
  1. On `/csr/activities/A/edit`, under "Photos", use "Add photos" (file input aria-label "Add activity photos") to pick the PNG.
  2. Click "Remove" on the thumbnail.
- Expect: before the upload the help reads "0 of 8. PNG, JPG or WEBP, up to 4 MB each. The funder sees them once the activity is Completed and shown to them.". During the upload the label reads "Uploading…". Afterwards a thumbnail appears and the count reads "1 of 8…". Remove takes it away. The photo is saved immediately, without clicking Save.
- Writes data: yes
- Server rule: yes. POST/DELETE `/api/csr/activities/A/photos/...`
- Source: FE `ActivityPhotos.jsx:54-151`; BE `csr/views.py:556-577`

### S-69 Photos: wrong type or too large
- Role: csr edit
- Pre: activity A; an SVG file; a 5 MB JPG
- Steps:
  1. Pick the SVG.
  2. Pick the 5 MB JPG.
- Expect: "<name>.svg: upload a PNG, JPG or WEBP photo." and "<name>.jpg is larger than 4 MB. Export a smaller version.". Nothing is uploaded.
- Writes data: no
- Server rule: yes. Also refused server-side: "Upload a PNG, JPG or WEBP photo." / "The photo is larger than 4 MB. Export a smaller version." / "The file does not match its .<ext> extension."
- Source: FE `ActivityPhotos.jsx:66-72`; BE `activity_photos.py:20-36`

### S-70 Photos: more than 8 refused
- Role: csr edit
- Pre: activity A with 7 photos
- Steps:
  1. Pick 2 photos at once.
  2. Add 1 photo, then try 1 more.
- Expect: "Only 1 more photo can be added to this activity." After reaching 8, the "Add photos" input is disabled, so one more cannot be picked. A ninth photo sent straight to the server is refused with "An activity can carry up to 8 photos. Remove one first."
- Writes data: yes (step 2 adds 1)
- Server rule: yes. Same 8-photo cap
- Source: FE `ActivityPhotos.jsx:59-65, 142-147`; BE `activity_photos.py:23-24`

### S-71 Date-passed prompt: Mark completed
- Role: csr edit
- Pre: activity A, Status Planned, End (or Start) date before today
- Steps:
  1. Open the grant's Activities tab.
  2. Under row A click "Mark completed".
- Expect: under the row, "Date passed — did this happen?" with "Mark completed", "Cancelled" and "Change date". After the click the row's Status reads "Completed" and the prompt disappears.
- Writes data: yes
- Server rule: yes. PATCH `/api/csr/activities/A/` `{status:"Completed"}`
- Source: FE `DatePassedPrompt.jsx:79-117`, `CSRProjectDetailPage.jsx:435-442, 1096-1102`; BE `activity_dates.py:8-16`

### S-72 Date-passed prompt: Cancelled and Change date
- Role: csr edit
- Pre: two date-passed Planned activities
- Steps:
  1. Click "Cancelled" on one.
  2. Click "Change date" on the other.
- Expect: the first shows Status "Cancelled" and "Not visible to funder". The second opens `/csr/activities/<id>/edit` without saving.
- Writes data: yes (first only)
- Server rule: yes
- Source: FE `DatePassedPrompt.jsx:108-113`, `activityVisibility.js:17`

### S-73 Delete activity
- Role: csr edit
- Pre: activity A
- Steps:
  1. Click the bin "Delete activity <title>".
  2. In the dialog "Delete activity" ('Delete activity "<title>"?') click "Delete".
- Expect: toast "Activity deleted." and the row is gone. "Cancel" keeps it.
- Writes data: yes
- Server rule: yes. DELETE needs csr edit
- Source: FE `CSRProjectDetailPage.jsx:444-457, 1070-1076`

### S-74 View-only API write refused
- Role: csr view only (API)
- Pre: grant G
- Steps:
  1. POST `/api/csr/activities/` with valid data.
  2. PATCH `/api/csr/activities/A/`.
  3. DELETE `/api/csr/activities/A/`.
- Expect: each returns 403 `{detail: "You do not have permission to perform this action on this module."}`.
- Writes data: no
- Server rule: yes
- Source: BE `enforcement.py:57-94`, `rules.py:27-32`

### S-75 Activity on a deleted grant refused
- Role: csr edit (API)
- Pre: a soft-deleted grant D
- Steps:
  1. POST `/api/csr/activities/` with `projectId: D`.
- Expect: 400 `projectId: Invalid pk "D" - object does not exist.`
- Writes data: no
- Server rule: yes
- Source: BE `csr/serializers.py:513`, `live.py`

### D. Partners

### S-76 Partners list
- Role: csr view
- Pre: partners P1 (active, types "Education" and "Life skills", 2 activities, 1 contact) and P2 (inactive, no activity)
- Steps:
  1. Open `/csr/partners`.
- Expect: heading "Partners" with "The organisations that deliver CSR work: life skills, player development, education. Each one is a vendor from the TTA vendor list.". Columns "Partner", "Partner type", "Activities", "Contacts" and "Status". P1 reads "Education, Life skills", "2 activities", "1 contact", "Active". P2 reads "0 activities", "0 contacts", "Inactive". Rows are sorted by name. The footer reads "Showing 2 of 2 partners".
- Writes data: no
- Server rule: no
- Source: FE `CSRPartnersPage.jsx:50-131`, `partnerTypes.js`

### S-77 Partners search and empty states
- Role: csr view
- Pre: as S-76
- Steps:
  1. Type "life" in "Search name or partner type".
  2. Type "zzz".
- Expect: "life" keeps P1 and the footer reads "Showing 1 of 2 partners". "zzz" shows "No partners match. Clear the search.". With no partners at all the page reads "No partners yet. Add a vendor from the TTA vendor list as a CSR partner."
- Writes data: no
- Server rule: no
- Source: FE `CSRPartnersPage.jsx:35-42, 74, 90-95`

### S-78 "Add partner" only for editors
- Role: csr edit vs csr view
- Pre: none
- Steps:
  1. Open `/csr/partners` as each.
- Expect: the editor sees "Add partner". The viewer does not.
- Writes data: no
- Server rule: yes. POST `/api/csr/partner-records/` by the viewer → 403 module msg
- Source: FE `CSRPartnersPage.jsx:60-65`; BE `csr/views.py:385-386`

### S-79 New partner form: vendor list excludes existing partners
- Role: csr edit
- Pre: Admin vendor names V1 (no partner), V2 (already a partner), V3 (removed in Admin)
- Steps:
  1. Click "Add partner".
  2. Click "Partner name" (placeholder "Search vendor names").
- Expect: the URL is `/csr/partners/new` and the header reads "New Partner". The breadcrumb reads "Partners / New Partner". V1 is listed, by bare name. V2 and V3 are not. The help reads "Added in Admin > Vendor Names, by an admin.".
- Writes data: no
- Server rule: yes. `vendor-options` = active vendor_name rows with no CSR partner
- Source: FE `CSRPartnerFormPage.jsx:18, 41-70, 194-218`; BE `csr/views.py:432-438`, `partners.py:56-60`

### S-80 New partner: no vendors left
- Role: csr edit
- Pre: every active vendor name is already a partner
- Steps:
  1. Open `/csr/partners/new`.
- Expect: the picker is disabled with "No vendor names left to pick. Added in Admin > Vendor Names, by an admin.", and "Save" is disabled.
- Writes data: no
- Server rule: no
- Source: FE `CSRPartnerFormPage.jsx:117, 153, 271`

### S-81 New partner: partner types list
- Role: csr edit
- Pre: Admin CSR Partner Types "Education" and "Life skills"
- Steps:
  1. Open `/csr/partners/new`.
- Expect: while loading, the legend "Partner types *" shows "Loading partner types…". Then one checkbox per type, none ticked, with the help "Added in Admin > CSR > CSR Partner Types, by an admin.". With none in Admin the help reads "No partner types yet. Added in Admin > CSR > CSR Partner Types, by an admin.". If the list fails it reads "Could not load the partner types." with "Retry", and Save stays disabled.
- Writes data: no
- Server rule: no
- Source: FE `CSRPartnerFormPage.jsx:19, 37-38, 154, 224-251, 271`, `ConfigListHelp.jsx`

### S-82 New partner: validation
- Role: csr edit
- Pre: as S-79
- Steps:
  1. Click "Save" with nothing picked.
- Expect: "Pick a vendor." under "Partner name" and "Pick at least one partner type." under "Partner types". No request is sent.
- Writes data: no
- Server rule: yes. API without types → 400 `partnerCategoryIds: Pick the partner type.`
- Source: FE `CSRPartnerFormPage.jsx:121-127`; BE `csr/serializers.py:813-815, 832-836`

### S-83 New partner: save
- Role: csr edit
- Pre: V1, type Education
- Steps:
  1. Pick V1 and tick "Education".
  2. Click "Save".
- Expect: "Saving…", then `/csr/partners/<newId>` with the toast "Partner added.". The page shows the name V1, "Partner types" Education and "Status" Active.
- Writes data: yes
- Server rule: yes. POST `/api/csr/partner-records/`
- Source: FE `CSRPartnerFormPage.jsx:129-149`, `CSRPartnerDetailPage.jsx:36, 225-233`

### S-84 Same vendor added twice refused
- Role: csr edit (API or a stale page)
- Pre: V2 already a partner
- Steps:
  1. POST `/api/csr/partner-records/` `{vendorNameId: V2, partnerCategoryIds:[E]}`.
- Expect: 400 `vendorNameId: ["This vendor is already a CSR partner."]`. In the form this shows under "Partner name".
- Writes data: no
- Server rule: yes
- Source: BE `csr/serializers.py:802`; FE `CSRPartnerFormPage.jsx:139-147`

### S-85 Removed vendor name refused
- Role: csr edit (API)
- Pre: V3 inactive
- Steps:
  1. POST with `vendorNameId: V3`.
- Expect: 400 `vendorNameId: This vendor name has been removed in TTA Admin.`
- Writes data: no
- Server rule: yes
- Source: BE `csr/serializers.py:799-801`

### S-86 Partner detail: TTA link absent
- Role: csr view
- Pre: partner P1 whose vendor name has no linked TTA vendor record
- Steps:
  1. Open `/csr/partners/P1`.
- Expect: the section "From TTA" with "TTA vendor record" = "Not set up in TTA yet. An admin links it in TTA Vendors." and "Read-only. Kept in TTA Vendors.".
- Writes data: no
- Server rule: no
- Source: FE `PartnerTTASummary.jsx:10, 19-41`; BE `csr/serializers.py:710-714`

### S-87 Partner detail: TTA link present
- Role: csr view
- Pre: P1's vendor name linked by an admin to a TTA vendor with an entity name, service types and a city/state
- Steps:
  1. Open `/csr/partners/P1`.
- Expect: "Registered name", "Service types" and "City, State" show values, and a missing one shows "Not set". No PAN, bank or address is shown.
- Writes data: no
- Server rule: yes. Only those fields are sent
- Source: FE `PartnerTTASummary.jsx:12-34`; BE `csr/serializers.py:696-707`

### S-88 Partner detail: activities delivered and contacts
- Role: csr view
- Pre: P1 named on 2 activities on grant G and on 1 partner contact
- Steps:
  1. Open `/csr/partners/P1`.
  2. Click an activity title.
- Expect: "Activities delivered" has the columns "Date", "Activity", "Type", "Grant", "City" and "Status". "Contacts" has "Name", "Designation", "Email", "Grant" and "Phone". The click opens `/csr/G` on the Activities tab. Empty sections read "No activities name this partner yet." / "No contacts represent this partner yet.".
- Writes data: no
- Server rule: no
- Source: FE `CSRPartnerDetailPage.jsx:105, 164-207`; BE `csr/views.py:454-497`

### S-89 Partner whose vendor name was removed in Admin
- Role: csr view
- Pre: P1's vendor name soft-deleted in Admin > Vendor Names
- Steps:
  1. Open `/csr/partners` and `/csr/partners/P1`.
- Expect: the name reads "<name> (removed in TTA)". The detail page shows "This vendor name was removed in TTA Admin. Past activities keep it; it can't be picked for new ones."
- Writes data: no
- Server rule: no
- Source: FE `CSRPartnerDetailPage.jsx:135-139`; BE `csr/serializers.py:145-151, 769-770`

### S-90 Edit partner: types and active
- Role: csr edit
- Pre: P1
- Steps:
  1. On `/csr/partners/P1` click "Edit".
  2. Untick "Active"; tick a second type.
  3. Click "Save".
- Expect:
  - The URL is `/csr/partners/P1/edit` and the breadcrumb reads "Partners / Edit <name>".
  - "Partner name" is a read-only text box, with the help "Added in Admin > Vendor Names, by an admin.".
  - The help under the "Active" checkbox reads "An inactive partner stays on past activities but cannot be picked for new ones.". "From TTA" is shown.
  - Saving sends a PATCH with partnerCategoryIds and isActive only, and lands on `/csr/partners/P1` with the toast "Partner updated.". The status reads "Inactive".
- Writes data: yes
- Server rule: yes. PATCH; a changed vendorNameId → 400 "A partner's vendor can't be changed. Add the other vendor as its own partner."
- Source: FE `CSRPartnerFormPage.jsx:120-149, 196-263`; BE `csr/serializers.py:795-798`

### S-91 Edit partner: untick all types refused
- Role: csr edit
- Pre: P1 with 1 type
- Steps:
  1. Untick its only type and click "Save".
- Expect: "Pick at least one partner type." No request is sent.
- Writes data: no
- Server rule: yes. 400 `partnerCategoryIds: Pick the partner type.`
- Source: FE `CSRPartnerFormPage.jsx:124`; BE `csr/serializers.py:813-815`

### S-92 Edit partner: a type retired in Admin stays
- Role: csr edit
- Pre: P1 holds type "Education", since deleted in Admin > CSR > CSR Partner Types
- Steps:
  1. Open `/csr/partners/P1/edit`.
  2. Click "Save".
- Expect: the checkbox reads "Education (removed in TTA)" and is ticked. The save succeeds.
- Writes data: yes
- Server rule: yes. A held retired type is accepted; a retired type not held → 400 "That partner type has been removed from the catalog. Pick one that is still listed, or have it added back first."
- Source: FE `CSRPartnerFormPage.jsx:76-89`; BE `csr/serializers.py:816-831, 184-211`

### S-93 Inactive partner not pickable on new records
- Role: csr edit
- Pre: P1 set Inactive and named on activity A
- Steps:
  1. Open a new activity (Workshop type) and the "Partner" picker.
  2. Open `/csr/activities/A/edit`.
- Expect: P1 is not offered on the new activity. On A it is still selected and saves.
- Writes data: yes, on Save
- Server rule: yes
- Source: BE `partners.py:46-47`, `csr/serializers.py:169-174`; test `test_csr_partners.py:106`

### S-94 Remove an unused partner
- Role: csr edit
- Pre: partner P2 with no activities and no contacts
- Steps:
  1. On `/csr/partners/P2` click "Remove".
  2. In the dialog "Remove partner" ("Remove <name> as a CSR partner? The vendor stays in the TTA vendor list.") click "Remove".
- Expect: the button reads "Working…" while it waits, then the page goes to `/csr/partners`. P2 is gone from the list and offered again in "Add partner".
- Writes data: yes
- Server rule: yes. DELETE → 204
- Source: FE `CSRPartnerDetailPage.jsx:62-71, 214-222`; BE `csr/views.py:409-430`

### S-95 Remove a partner in use refused
- Role: csr edit
- Pre: P1 named on 1 activity
- Steps:
  1. Click "Remove", then "Remove".
- Expect: the dialog closes. An error Alert reads "This partner is named on 1 activity, so it can't be removed. Make it inactive instead.".
- Writes data: no
- Server rule: yes. 409 `{detail, code:'protected_fk'}`
- Source: FE `CSRPartnerDetailPage.jsx:66-70, 133`; BE `csr/views.py:409-428`

### S-96 Partner detail for a viewer
- Role: csr view only
- Pre: P1
- Steps:
  1. Open `/csr/partners/P1`.
  2. Open `/csr/partners/P1/edit`.
- Expect: there is no "Edit" and no "Remove" button. The edit URL shows "You can view CSR, but not change it".
- Writes data: no
- Server rule: yes. PATCH/DELETE → 403 module msg
- Source: FE `CSRPartnerDetailPage.jsx:120-130`, `App.js:311-315`

### S-97 Partner not found
- Role: csr view
- Pre: no partner 999999
- Steps:
  1. Open `/csr/partners/999999`.
  2. Open `/csr/partners/999999/edit` as an editor.
- Expect: "Partner not found" and "No partner could be loaded for reference 999999. It may have been removed, or you may not have access to it.", with a "Back to partners" button.
- Writes data: no
- Server rule: yes. 404
- Source: FE `CSRPartnerDetailPage.jsx:84-100`, `CSRPartnerFormPage.jsx:164-181`

### E. Contacts list, grant contact form, programmes, activity types

### S-98 Contacts list
- Role: csr view
- Pre: people A (active) and B (inactive) on the list
- Steps:
  1. Open `/csr/contacts`.
- Expect: heading "Contacts" with "The IKF people picked as IKF representatives on each grant's Contacts tab. Client and partner representatives are typed on the grant itself. Editing a person here updates every grant.". Columns "Name", "Designation", "Email", "Phone" and "Status", with the values "Active" and "Inactive". The footer reads "Showing 2 of 2 people". A blank field shows "—".
- Writes data: no
- Server rule: no
- Source: FE `CSRContactsPage.jsx:155-305`

### S-99 Contacts search and empty states
- Role: csr view
- Pre: as S-98
- Steps:
  1. Type part of A's email in "Search name, designation, email or phone".
  2. Type "zzz".
- Expect: only A is listed. "zzz" shows "No people match. Clear the search.". An empty list reads "No people yet.".
- Writes data: no
- Server rule: no
- Source: FE `CSRContactsPage.jsx:66-72, 242, 258-263`

### S-100 Add a person
- Role: csr edit (not ADMIN)
- Pre: none
- Steps:
  1. Click "Add person".
  2. In "New person" type Name " Ravi ", Designation "Coach", Email "ravi@x.in" and Phone "9999999999".
  3. Click "Add person" (submit).
- Expect: the button is disabled while Name is blank. After saving, the form closes and "Ravi" (trimmed) appears in the list with "Active".
- Writes data: yes
- Server rule: yes. POST `/api/csr/people/` (IsAdminRole OR csr edit)
- Source: FE `CSRContactsPage.jsx:113-136, 170-234`; BE `csr/views.py:714-719`

### S-101 Duplicate email refused
- Role: csr edit
- Pre: A has email a@x.in
- Steps:
  1. "Add person" with Name "Other" and Email "A@X.IN".
- Expect: the client blocks it with 'A person with the email "A@X.IN" is already on the list.'. Through the API, POST returns 400 and the form shows "A person with this email is already on the list."
- Writes data: no
- Server rule: yes
- Source: FE `CSRContactsPage.jsx:107-122`; BE `csr/serializers.py:1243-1254`

### S-102 Edit a person
- Role: csr edit
- Pre: A
- Steps:
  1. Click "Edit" (aria-label "Edit <name>").
  2. Change the phone and untick "Active (offered on grants)".
  3. Click "Save".
- Expect: the form title reads "Edit <name>". After saving, the row shows the new phone and "Inactive".
- Writes data: yes
- Server rule: yes. PUT `/api/csr/people/A/`
- Source: FE `CSRContactsPage.jsx:84-89, 177-234`

### S-103 Delete only for admins
- Role: csr edit (REP) vs ADMIN with csr view
- Pre: A
- Steps:
  1. Look for "Delete" on the row as each.
- Expect: the REP sees "Edit" only. The ADMIN sees "Edit" and "Delete".
- Writes data: no
- Server rule: yes. DELETE by the REP → 403 "Admins only."
- Source: FE `CSRContactsPage.jsx:274-292`; BE `csr/views.py:716-717`

### S-104 Admin deletes an unused person
- Role: ADMIN
- Pre: person C on no grant
- Steps:
  1. Click "Delete".
  2. In the dialog "Delete person" ("Delete <name> from the contacts list? This cannot be undone.") click "Delete".
- Expect: C is removed from the list.
- Writes data: yes
- Server rule: yes. 204
- Source: FE `CSRContactsPage.jsx:138-152, 309-316`

### S-105 Admin delete refused when the person is on a grant
- Role: ADMIN
- Pre: person A named as an IKF contact on 1 grant
- Steps:
  1. Delete A and confirm.
- Expect: the page Alert reads "<A> is a contact on 1 grant, so they can't be deleted. Mark them inactive instead, or remove them from those grants first.". A stays in the list.
- Writes data: no
- Server rule: yes. 409
- Source: FE `CSRContactsPage.jsx:138-152, 30-36`; BE `csr/views.py:721-739`

### S-106 Read-only contacts
- Role: csr view only
- Pre: A
- Steps:
  1. Open `/csr/contacts`.
- Expect: there is no "Add person", no "Edit" and no "Delete".
- Writes data: no
- Server rule: yes. POST/PUT → 403 "You do not have permission to perform this action."
- Source: FE `CSRContactsPage.jsx:39-40`; BE `csr/views.py:714-719`

### S-107 Grant contact form: IKF representative
- Role: csr edit
- Pre: grant G; active person A on the list
- Steps:
  1. On `/csr/G` "Contacts" tab click "Add Contact".
  2. Set "Contact Type" = "IKF representative".
  3. In "Person" (placeholder "Search people by name, designation or email") pick A.
  4. Click "Save".
- Expect:
  - The URL is `/csr/contacts/new?project=G`, the header reads "New Contact" and the section is "Who they are".
  - After the pick, a read-only "Contact details" section reads "From CSR > Contacts. Changing them there updates every grant." and shows Designation, Email and Phone.
  - After saving, the page returns to the grant's Contacts tab with the toast "Contact added.".
- Writes data: yes
- Server rule: yes
- Source: FE `CSRProjectDetailPage.jsx:917-925`, `CSRContactFormPage.jsx:27-31, 352-380, 452-470, 272`

### S-108 Grant contact form: person required
- Role: csr edit
- Pre: grant G
- Steps:
  1. Choose "IKF representative" and click "Save" without a person.
- Expect: "Pick a person" under "Person".
- Writes data: no
- Server rule: yes. 400 `personId: Pick a person from CSR > Contacts.`
- Source: FE `CSRContactFormPage.jsx:246`; BE `csr/serializers.py:1267, 1406-1408`

### S-109 Grant contact form: client representative is typed
- Role: csr edit
- Pre: grant G
- Steps:
  1. Choose "Client representative".
  2. Click "Save" with Name empty.
  3. Type a Name and save.
- Expect: "Person" is replaced by "Contact details" with "Typed for this grant only." and the fields "Name *", "Designation", "Email" and "Phone". An empty Name shows "Enter the name.". With a Name it saves and the toast reads "Contact added.".
- Writes data: yes
- Server rule: yes. Blank name → 400 `name: Enter the name.`
- Source: FE `CSRContactFormPage.jsx:245, 416-450`; BE `csr/serializers.py:1387-1388`

### S-110 Grant contact form: partner representative
- Role: csr edit
- Pre: grant G; active partner P1 with type Education
- Steps:
  1. Choose "Partner representative".
  2. In "Partner organisation" pick P1.
- Expect: the select starts at "— none —". The help reads "Which partner this person represents." and then "Partner type: Education (set on the partner)". With no partners it reads "No partners yet. Add one on the CSR Partners page." and the select is disabled.
- Writes data: no
- Server rule: yes. A partner on a non-partner type → 400 "A partner organisation applies only to a partner representative. Set the contact type to partner, or clear the organisation."
- Source: FE `CSRContactFormPage.jsx:386-413`; BE `csr/serializers.py:1444-1449`

### S-111 Same person twice on a grant refused
- Role: csr edit
- Pre: A already an IKF representative on G
- Steps:
  1. Add A again as "IKF representative" on G.
- Expect: under "Person", "<A> is already a contact of this type on this grant."
- Writes data: no
- Server rule: yes. 400 personId
- Source: BE `csr/serializers.py:1454-1465`; FE `CSRContactFormPage.jsx:278-286`

### S-112 Retired person not offered
- Role: csr edit
- Pre: person B inactive
- Steps:
  1. Open "Person" on a new IKF contact.
- Expect: B is not listed. On an existing contact holding B, B shows as "<B> (inactive)" and still saves.
- Writes data: no
- Server rule: yes. A new pick of B → 400 "This person is retired on CSR > Contacts. Pick an active person."
- Source: FE `CSRContactFormPage.jsx:126-143`; BE `csr/serializers.py:1411-1416`

### S-113 Contact form without a grant / not found
- Role: csr edit
- Pre: none
- Steps:
  1. Open `/csr/contacts/new`.
  2. Open `/csr/contacts/999999/edit`.
- Expect: (1) "No grant selected" and "A contact has to belong to a grant. Open it from the grant's Contacts tab.", with "Back to projects". (2) "Contact not found" and "No contact could be loaded for reference 999999. It may have been deleted, or you may not have access to it.", with "Back".
- Writes data: no
- Server rule: no
- Source: FE `CSRContactFormPage.jsx:298-330`

### S-114 Programmes & Workshops list
- Role: csr view
- Pre: training_programme rows X and Y
- Steps:
  1. Open `/csr/programmes`.
- Expect: heading "Programmes & Workshops" with "The workshops and training programmes picked on a CSR activity. One list serves both the Workshop and the Training Programme field.". A panel "Programmes & Workshops" lists X and Y, with the filter "Filter by name". A viewer sees the sub-text "You can view this list. Ask an admin for CSR edit access to change it." and no Edit, Delete or "Add New" controls.
- Writes data: no
- Server rule: no
- Source: FE `CSRProgrammesPage.jsx:81-104`, `AdminPage.jsx:118-330`

### S-115 Programmes list loading (no false empty)
- Role: csr view
- Pre: a slow config GET
- Steps:
  1. Open `/csr/programmes`.
- Expect: "Loading…" with a spinner, never "No options added yet." while loading. If the load fails: "Could not load Programmes & Workshops. Check your connection and try again." with "Retry".
- Writes data: no
- Server rule: no
- Source: FE `CSRProgrammesPage.jsx:38-49`, `AdminPage.jsx:78-103, 194-197`

### S-116 Programmes: add
- Role: csr edit
- Pre: none
- Steps:
  1. Under "Add New" type "Football 101" in "Option name".
  2. Click "Add".
- Expect: "Football 101" appears in the list. The sub-text reads "Renaming one updates every activity that uses it. Removing one keeps it on the activities that already have it.". The new entry is offered in the activity Workshop/Training pickers on the next form open.
- Writes data: yes
- Server rule: yes. POST `/api/config/bulk/` with category training_programme needs csr edit (D-048; `config` edit alone is refused, S-156)
- Source: FE `CSRProgrammesPage.jsx:51-62`, `utils/adminStorage.js:264-282`; BE `config/views.py:242-282`

### S-117 Programmes: duplicate refused
- Role: csr edit
- Pre: X exists
- Steps:
  1. Add "x" (lower case).
- Expect: a warning '"x" already exists.' and nothing is sent.
- Writes data: no
- Server rule: no (client check)
- Source: FE `AdminPage.jsx:124-135`

### S-118 Programmes: rename
- Role: csr edit
- Pre: X held by an activity
- Steps:
  1. Click the "Edit" icon on X, type "X2" and click "Save" (check icon).
- Expect: a success Alert reads 'Renamed "X" to "X2". Every CSR activity using it follows automatically.' The activity shows "X2".
- Writes data: yes
- Server rule: yes. POST `/api/config/rename/`; a clash the open page already lists is stopped in the browser ('"X2" already exists.', nothing sent); a clash it does not list yet → error Alert with the server text '"X2" already exists. Use merge to combine two names.'
- Source: FE `CSRProgrammesPage.jsx:62-71`; BE `config/views.py:439-500`

### S-119 Programmes: delete keeps held entries
- Role: csr edit
- Pre: Y held by activity A
- Steps:
  1. Click "Delete" on Y.
  2. Open `/csr/activities/A/edit`.
- Expect: Y leaves the list (no confirm dialog). On A, the Workshop/Training reads "Y (removed in TTA)". A new activity does not offer Y.
- Writes data: yes (soft delete)
- Server rule: yes. DELETE `/api/config/<Y>/` sets is_active=false
- Source: FE `AdminPage.jsx:144-150`, `adminStorage.js:293-310`; BE `config/views.py:413-438`

### S-120 Programmes write refused to viewers and other lists
- Role: csr view only; csr edit (API)
- Pre: none
- Steps:
  1. As the viewer: POST `/api/config/bulk/` `{items:[{category:'training_programme', value:'Z'}]}`.
  2. As the csr editor: POST the same with category `season`.
- Expect: both return 403 "You do not have permission to perform this action on this module.".
- Writes data: no
- Server rule: yes
- Source: BE `config/views.py:251-282`; test `test_programmes_in_csr.py:81, 123`

### S-121 Activity types are managed in Admin > CSR
- Role: ADMIN
- Pre: none
- Steps:
  1. Open `/admin` (heading "Admin Settings", "Manage the dropdown options available across the application.").
  2. Click the "CSR" section header.
- Expect: three panels: "Funder Organisations", "CSR Partner Types" and "Activity Types". The Activity Types sub-text reads "The kinds of CSR activity (e.g. Trial, Workshop, Training Programme). Picked when adding an activity inside a CSR project. A name containing trial, workshop or training shows that kind's fields on the activity form. Added and edited only here; an activity type in use cannot be deleted."
- Writes data: no
- Server rule: no
- Source: FE `AdminPage.jsx:758-764, 866-896`

### S-122 Admin adds and renames an activity type
- Role: ADMIN
- Pre: none
- Steps:
  1. In "Activity Types", type "Workshop - Life Skills" in "Option name" and click "Add".
  2. Edit it to "Life Skills Workshop" and save.
- Expect: the list shows it after each step. A new activity form offers it, with the Workshop fields (the name contains "workshop").
- Writes data: yes
- Server rule: yes. POST / PUT `/api/csr/activity-types/` (IsAdminRole)
- Source: FE `AdminPage.jsx:712-728`, `CSRActivityFormPage.jsx:34-40`; BE `csr/views.py:310-318`

### S-123 Admin deletes an unused activity type
- Role: ADMIN
- Pre: type T with no activities
- Steps:
  1. Click "Delete" on T.
  2. In the dialog "Delete activity type?" ('Delete the activity type "T"? This cannot be undone.') click "Delete".
- Expect: T leaves the list.
- Writes data: yes
- Server rule: yes. 204
- Source: FE `AdminPage.jsx:730-746, 899-908`; BE `csr/views.py:320-337`

### S-124 Activity type in use cannot be deleted
- Role: ADMIN
- Pre: type T used by 2 activities
- Steps:
  1. Delete T and confirm.
- Expect: an Alert inside the Activity Types panel reads "This activity type is used by 2 activities, so it can't be deleted.". T stays.
- Writes data: no
- Server rule: yes. 409 `code: protected_fk`
- Source: FE `AdminPage.jsx:736-741, 892-893`; BE `csr/views.py:320-337`

### S-125 Non-admin CSR editor cannot write activity types
- Role: REP with csr edit (API)
- Pre: none
- Steps:
  1. POST `/api/csr/activity-types/` `{name:'X'}`.
  2. DELETE `/api/csr/activity-types/<id>/`.
- Expect: both return 403 `{detail: "Admins only."}`. The REP has no `/admin` page (/unauthorized). GET still returns 200.
- Writes data: no
- Server rule: yes
- Source: BE `csr/views.py:43-49, 310-318`; test `test_activity_type_delete.py:45`

### F. Reports

### S-126 Reports page defaults
- Role: csr view
- Pre: reports across 2 grants, some visible to the funder and some not
- Steps:
  1. Open `/csr/reports`.
- Expect:
  - Heading "Reports" with "Every report across every grant. A report reaches the funder only once it is marked client-visible.".
  - A gate figure "<n>" with "reports are written but not yet released to the funder, of <total> in all" ("report is" when n=1).
  - Toolbar: search "Search report name, grant or activity", select "Funder" = "All reports", select "Grant" = "All grants", select "Sort reports" = "Newest first".
  - Columns "Added", "File", "Activity", "Grant" and "Funder", with the chips "Visible" and "Not visible". Pages of 5 rows.
- Writes data: no
- Server rule: no
- Source: FE `CSRReportsPage.jsx:42-46, 79-83, 172-243`, `reportSort.js`

### S-127 Funder filter
- Role: csr view
- Pre: as S-126
- Steps:
  1. In "Funder" pick "Not visible to funder", then "Visible to funder", then "All reports".
- Expect: only unreleased, then only released, then all. The page resets to 1.
- Writes data: no
- Server rule: no
- Source: FE `CSRReportsPage.jsx:42-46, 128-131, 149`

### S-128 Grant filter and search
- Role: csr view
- Pre: grants G1 and G2
- Steps:
  1. In "Grant" pick G1.
  2. Type an activity title in the search.
- Expect: only G1's reports, narrowed to that activity's. The footer reads "Showing <a-b> of <m> matching, of <total> filed in total".
- Writes data: no
- Server rule: no
- Source: FE `CSRReportsPage.jsx:126-141, 294-301`

### S-129 Sort options
- Role: csr view
- Pre: 3+ reports
- Steps:
  1. Open "Sort reports".
- Expect: the options "Newest first", "Oldest first", "Name A–Z", "Name Z–A", "By report type", "By activity" and "By grant", each reordering the list.
- Writes data: no
- Server rule: no
- Source: FE `reportSort.js:3-11`

### S-130 Pagination
- Role: csr view
- Pre: 6+ reports
- Steps:
  1. Click "Next", then "Previous".
- Expect: "Page 2 of <n>". "Previous" is disabled on page 1 and "Next" on the last page.
- Writes data: no
- Server rule: no
- Source: FE `CSRReportsPage.jsx:37, 302-326`

### S-131 Row opens its grant on the Reports tab
- Role: csr view
- Pre: report R on grant G
- Steps:
  1. Click row R (or focus it and press Enter).
- Expect: the URL becomes `/csr/G` with the Reports tab selected.
- Writes data: no
- Server rule: no
- Source: FE `CSRReportsPage.jsx:255-268`

### S-132 Download an uploaded file / open a link
- Role: csr view
- Pre: R1 with an uploaded file; R2 with a fileUrl
- Steps:
  1. Click the download icon (aria-label "Download uploaded file <name>") on R1.
  2. Click the link icon (title "Open document") on R2.
- Expect: R1's file is handed over and the row does not navigate: a PDF or image opens in a new tab, any other type (Word, Excel, PowerPoint) downloads under its own name. R2 opens its link in a new tab.
- Writes data: no
- Server rule: yes. GET `/api/csr/reports/R1/file/` (404 "Not found." if none)
- Source: FE `ReportFileButton.jsx`, `utils/reportFile.js:32-51`, `CSRReportsPage.jsx:272-284`; BE `csr/views.py:605-617`

### S-133 Reports page load failure
- Role: csr view
- Pre: GET `/api/csr/reports/` fails
- Steps:
  1. Open `/csr/reports`.
- Expect: an error Alert with the message and "Retry". There is no gate figure and no "No reports yet".
- Writes data: no
- Server rule: no
- Source: FE `CSRReportsPage.jsx:88-104, 180-200, 245`

### S-134 Reports empty
- Role: csr view
- Pre: no reports
- Steps:
  1. Open `/csr/reports`.
- Expect: the gate reads "0 reports are written but not yet released to the funder". The list shows "No reports yet" and "A report is a document filed against a grant or one of its activities.".
- Writes data: no
- Server rule: no
- Source: FE `CSRReportsPage.jsx:193-200, 245-251`

### S-135 New report form
- Role: csr edit
- Pre: grant G with activities; other reports already typed "Quarterly"
- Steps:
  1. On the grant's Reports tab click "Add Report".
- Expect:
  - The URL is `/csr/reports/new?project=G` and the header reads "New Report". The section "The report" reads "Name it, give its type, and attach the document.".
  - The fields in order:
    - "Report Name *" (help "What this report is.")
    - "Report Type" (a free-text box suggesting "Quarterly"; help "Optional. Types already used on other reports are suggested.")
    - "Attach *" with "Upload a file" (help "PDF, image, Word, Excel or PowerPoint, up to 15 MB.") and "or paste a link" (help "A file or a link, either is enough")
    - "Date shown to funder (optional)"
    - "Show to funder" (ticked; help "The funder sees this title on their portal.")
    - "More" (closed), holding "Activity (optional)" with "— None —" and this grant's activities only
  - Beside Save it reads "Visible to funder".
- Writes data: no
- Server rule: no
- Source: FE `CSRProjectDetailPage.jsx:1136-1144`, `CSRReportFormPage.jsx:16-19, 288-446`

### S-136 Report: name and attachment required
- Role: csr edit
- Pre: grant G
- Steps:
  1. Click "Save" with everything empty.
- Expect: "Required" under Report Name and "Upload the report, or paste a Drive link." under Attach. No request is sent.
- Writes data: no
- Server rule: yes. The server now refuses both on create with the same words (S-158)
- Source: FE `CSRReportFormPage.jsx:146-155`; BE `csr/serializers.py` (CSRReportSerializer.validate)

### S-137 Report with a link only
- Role: csr edit
- Pre: grant G
- Steps:
  1. Name "Q3 report", Report Type "Quarterly", link "https://drive.google.com/x", untick "Show to funder", then "Save".
- Expect: the line beside Save reads "Not visible to funder" before saving. The page returns to `/csr/G` on the Reports tab with the toast "Report filed.". `/csr/reports` lists it as "Q3 report (Quarterly)" with "Not visible", and the gate count rises by 1.
- Writes data: yes
- Server rule: yes. POST JSON `/api/csr/reports/`
- Source: FE `CSRReportFormPage.jsx:198-226`, `activityVisibility.js:58-60`, `CSRReportsPage.jsx:270`

### S-138 Report link must be http(s)
- Role: csr edit
- Pre: grant G
- Steps:
  1. Name "X", link "drive.google.com/x", then "Save".
- Expect: the page stays and the error reads "fileUrl: Enter a valid http:// or https:// link.".
- Writes data: no
- Server rule: yes. 400
- Source: BE `csr/serializers.py:68, 91-94, 910-913`; FE `services/api.js:153-170`

### S-139 Report with a file only
- Role: csr edit
- Pre: grant G; a PDF under 15 MB
- Steps:
  1. Name "Annual", choose the PDF in "Upload a file", then "Save".
- Expect: the help reads "<name>.pdf (<size>) will be uploaded on save." with "Clear chosen file". The save sends one multipart request and returns with "Report filed.". The Reports page row shows a download icon.
- Writes data: yes
- Server rule: yes. POST multipart (`data`, `file`)
- Source: FE `CSRReportFormPage.jsx:157-163, 211-216, 355-372`; BE `csr/views.py:173-182, 589-598`

### S-140 Report file refused client-side
- Role: csr edit
- Pre: a 16 MB PDF; a .zip
- Steps:
  1. Choose each in turn.
- Expect: "The file is larger than 15 MB." and "Upload a PDF, image (PNG, JPG, WEBP), Word, Excel or PowerPoint file.". Save is blocked.
- Writes data: no
- Server rule: yes. Same messages server-side; a file whose bytes don't match the extension → "The file does not match its .<ext> extension." and the save shows "Nothing was saved. The file does not match its .<ext> extension."
- Source: FE `utils/reportFile.js:15-22`, `CSRReportFormPage.jsx:232-235`; BE `report_files.py:56-57, 81-95`

### S-141 Edit report: stored file controls
- Role: csr edit
- Pre: report R with an upload and no link
- Steps:
  1. Open `/csr/reports/R/edit`.
  2. Click "Remove", then "Save".
  3. Click "Keep current file".
  4. Click "Replace", choose a file, then "Save".
- Expect:
  - On open: "<file> (<size>)" with the buttons "Download", "Replace" and "Remove".
  - After Remove and Save: "<file> will be removed on save.", and Save is refused with "Upload the report, or paste a Drive link." (no link).
  - "Keep current file" restores the file.
  - Replace and Save sends the new file and shows the toast "Report updated.".
- Writes data: yes (step 4)
- Server rule: yes. PUT multipart with `file` or `removeFile`
- Source: FE `CSRReportFormPage.jsx:115-118, 146-155, 323-354`; BE `csr/views.py:589-598`

### S-142 Report not found / no grant
- Role: csr edit
- Pre: none
- Steps:
  1. Open `/csr/reports/new`.
  2. Open `/csr/reports/999999/edit`.
- Expect: (1) "No grant selected" and "A report has to belong to a grant. Open it from the grant's Reports tab.". (2) "Report not found" and "No report could be loaded for reference 999999. It may have been deleted, or you may not have access to it.".
- Writes data: no
- Server rule: no
- Source: FE `CSRReportFormPage.jsx:244-276`

### G. Branding and Admin settings link

### S-143 Branding page as an admin
- Role: ADMIN with csr view; SUPER_ADMIN
- Pre: one branding row for grant G (funder F, slug f)
- Steps:
  1. Click "Branding" in the rail.
- Expect: the URL is `/csr/branding` and the header reads "Branding". The heading reads "Client Portal Branding" with "White-label a funder's portal — logo, colours and login image, per grant. The funder reaches their branded login at /client/<slug>/login.". Buttons "Admin Settings" and "New". The row reads "F" and "/client/f/login", with "Edit branding F" and "Delete branding F" icons.
- Writes data: no
- Server rule: yes. GET `/api/csr/branding/` (IsAdminRole)
- Source: FE `CSRBrandingPage.jsx:315-376`, `CSRSidebar.jsx:229`

### S-144 "Admin Settings" link
- Role: ADMIN
- Pre: none
- Steps:
  1. On `/csr/branding` click "Admin Settings".
- Expect: the URL becomes `/admin` (the TTA layout) with the heading "Admin Settings".
- Writes data: no
- Server rule: no
- Source: FE `CSRBrandingPage.jsx:326-329`, `App.js:192-196`

### S-145 New branding: validation
- Role: ADMIN
- Pre: none
- Steps:
  1. Click "New".
  2. Click "Save" with "Project" empty and "Slug (URL key)" empty.
- Expect: the dialog title reads "New Branding". The errors read "Pick a project" and "Required".
- Writes data: no
- Server rule: yes (projectId and slug required)
- Source: FE `CSRBrandingPage.jsx:223-229, 380-402`

### S-146 New branding: slug suggestion and funder name
- Role: ADMIN
- Pre: grant H without branding, funder "Acme Trust"
- Steps:
  1. "New", then pick "Project" H.
- Expect: "Funder name" reads "Acme Trust" (read-only), with the helper "The grant's funder. Renamed in Admin > CSR > Funder Organisations, by an admin.". The slug is suggested from the funder, and the helper reads "Invitation link: /client/<slug>/login. It locks once the funder signs in.".
- Writes data: no
- Server rule: no
- Source: FE `CSRBrandingPage.jsx:107-115, 391-402`

### S-147 Brand colour validation
- Role: ADMIN
- Pre: dialog open
- Steps:
  1. Type "blue" in "Primary colour" and Save.
  2. Type "#FFF" and Save.
  3. Type "2c6a4f".
  4. Type "#FFFF99".
- Expect: (1) and (2) show "Use a 6-digit hex colour, e.g. #2C6A4F.". (3) is accepted and saved as "#2C6A4F". (4) shows the helper "Too light for text on white; the portal will use a darker shade of it for text.".
- Writes data: (3) yes
- Server rule: yes. A bad colour sent to the API → 400 "Enter a colour as #RRGGBB, for example #0B5FFF."
- Source: FE `CSRBrandingPage.jsx:17-18, 196-221, 227-229`, `brandColour.js:4-28`; BE `csr/serializers.py:119-137`

### S-148 Logo image checks
- Role: ADMIN
- Pre: an SVG; a 2 MB PNG; a valid PNG
- Steps:
  1. "Upload" under "Logo" with each file in turn.
- Expect: the SVG shows "Upload a PNG, JPG or WEBP image.". The 2 MB PNG shows "The logo is larger than 1 MB. Export a smaller version.". The valid PNG shows "<name>, <size>, uploaded when you save", with the note "Empty edges were trimmed." when it was trimmed and a "Remove" button. The Preview shows the logo.
- Writes data: no (until Save)
- Server rule: yes. Same type and size limits server-side
- Source: FE `brandImage.js:24-44`, `CSRBrandingPage.jsx:117-178, 404`; BE `brand_images.py:22-48`

### S-149 Save branding
- Role: ADMIN
- Pre: grant H
- Steps:
  1. Complete the fields, "Status" = "Active", then "Save".
- Expect: the toast "Branding saved.", the dialog closes, and a new row appears.
- Writes data: yes
- Server rule: yes. POST JSON, or multipart when images are attached
- Source: FE `CSRBrandingPage.jsx:223-252`

### S-150 Unsafe image URL refused
- Role: ADMIN
- Pre: dialog open
- Steps:
  1. "Logo URL" = "javascript:alert(1)", then Save.
- Expect: the toast error "logoUrl: Enter a valid http:// or https:// link.".
- Writes data: no
- Server rule: yes. 400
- Source: BE `csr/serializers.py:1506-1509, 91-94`

### S-151 Slug locked after a funder has signed in
- Role: ADMIN
- Pre: branding for G whose funder login has signed in at least once
- Steps:
  1. Click "Edit branding <F>".
- Expect: "Slug (URL key)" is disabled, with the helper "Locked: a funder has already signed in at /client/<slug>/login.".
- Writes data: no
- Server rule: yes. Changing it through the API → 400 "A funder has already signed in through this link, so it can no longer change."
- Source: FE `CSRBrandingPage.jsx:396-402`; BE `csr/serializers.py:1526-1536`

### S-152 Inactive and delete branding
- Role: ADMIN
- Pre: a branding row
- Steps:
  1. Edit it, set "Status" = "Inactive", then "Save".
  2. Click "Delete branding <F>", and in the dialog "Delete branding" ('Delete branding "<F>"?') click "Delete".
- Expect: after (1) the row shows an "Inactive" pill. After (2) the toast reads "Branding deleted." and the row is gone.
- Writes data: yes
- Server rule: yes
- Source: FE `CSRBrandingPage.jsx:254-271, 367, 412-415`

### S-153 Non-admin CSR editor refused Branding
- Role: REP with csr edit
- Pre: none
- Steps:
  1. Open `/csr/branding`.
  2. GET `/api/csr/branding/` with the REP's token.
- Expect: (1) redirects to `/unauthorized`, and there is no "Branding" item in the rail. (2) returns 403 `{detail:"Admins only."}`.
- Writes data: no
- Server rule: yes
- Source: FE `App.js:357-361`; BE `csr/views.py:505-508`

### S-154 Admin Settings > CSR lists: Funder Organisations and CSR Partner Types
- Role: SUPER_ADMIN (or an ADMIN holding the `config` edit grant)
- Pre: none
- Steps:
  1. On `/admin` open "CSR".
  2. In "CSR Partner Types" add "Sports", then rename it to "Sport".
  3. In "Funder Organisations" rename an entry.
- Expect:
  - After adding, the new type is offered as a checkbox on `/csr/partners/new`.
  - The partner-type rename shows 'Renamed partner category "Sports" to "Sport". Updated <n> vendor(s).'.
  - The funder rename shows 'Renamed funder "<old>" to "<new>". Every CSR grant using it follows automatically.'.
- Writes data: yes
- Server rule: yes. These categories need the `config` edit grant. An ADMIN without it gets "Failed to save — the change was not saved. Check your connection and try again." (403 behind it)
- Source: FE `AdminPage.jsx:625-643, 655-694, 873-886`; BE `config/views.py:267-289`

### H. Fixes and rulings of 12 Dec 2026

### S-155 An ADMIN without a csr row reads CSR
- Role: ADMIN with no `csr` grant row
- Pre: grants exist
- Steps:
  1. Sign in on `/csr/login`.
  2. Open the rail.
  3. Open `/csr/projects`, then `/csr/projects/new`.
  4. Open `/csr/branding`.
  5. API: GET `/api/permissions/me/`, GET `/api/csr/projects/`, POST `/api/csr/projects/`.
- Expect: step 1 lands on `/csr` with the header "CSR Dashboard" (not "Access Denied"). Step 2 the rail reads "Dashboard", "Projects", "Partners", "Contacts", "Programmes & Workshops", "Reports", "Work Utilisation", "Funders", "Branding", "Switch to TTA". Step 3 the grants list loads with no "New Project"; the form route shows "You can view CSR, but not change it". Step 4 the Branding page loads with no error. Step 5: `grants.csr` = view true, edit false; the list 200; the POST 403 "You do not have permission to perform this action on this module.".
- Writes data: no
- Server rule: yes, D-046: ADMIN carries csr view from its role (`ROLE_IMPLIED_VIEW`); edit stays a grant
- Source: BE `permissions/enforcement.py` (ROLE_IMPLIED_VIEW, get_grant), `permissions/views.py:224-230`; FE `CSRSidebar.jsx:194-232`, `GrantedRoute.jsx:52-56`

### S-156 Programmes writes need csr edit; config edit alone is refused
- Role: staff with `config` edit and csr view only (API); CSR editor with no `config` grant (API)
- Pre: none
- Steps:
  1. `POST /api/config/bulk/` as the config editor: `{items:[{category:'training_programme', value:'Z'}]}`.
  2. As the config editor, POST the same with category `partner_category`.
  3. As the CSR editor, POST step 1's body.
- Expect: 1 → 403 "You do not have permission to perform this action on this module."; nothing is written. 2 → 201 (other lists still follow `config`). 3 → 201.
- Writes data: yes (2, 3)
- Server rule: yes, D-048: one CSR rule; `training_programme` writes need csr edit, never `config`
- Source: BE `config/views.py:242-288`; BE test `csr/test_programmes_in_csr.py`

### S-157 Activity type names are unique, whatever the case
- Role: ADMIN (API)
- Pre: activity type T named "E2E Kind <n>"
- Steps:
  1. POST `/api/csr/activity-types/` `{name: "e2e kind <n>"}`.
  2. Create type U, then PUT U `{name: "E2E KIND <n>"}`.
  3. PUT T `{name: "e2e kind <n>"}` (its own name in another case).
- Expect: 1 and 2 → 400 `name: An activity type with this name already exists.`; nothing changes. 3 → 200: a type may change the case of its own name.
- Writes data: yes
- Server rule: yes, `CSRActivityTypeSerializer.validate_name` compares names case-insensitively
- Source: BE `csr/serializers.py` (CSRActivityTypeSerializer.validate_name)

### S-158 Report API requires a name, and a file or a link
- Role: csr edit (API)
- Pre: grant G
- Steps:
  1. POST `/api/csr/reports/` `{projectId: G, title: "", fileUrl: "https://docs.e2e.test/a.pdf"}`.
  2. POST `{projectId: G, title: "R", fileUrl: ""}` (JSON, no file).
  3. POST multipart: `data` = `{projectId: G, title: "R2"}` with a PDF in `file`.
  4. PATCH an older report that has neither a file nor a link (written before this rule) with `{visibleToClient: false}`.
- Expect: 1 → 400 `title: Required`. 2 → 400 `fileUrl: Upload the report, or paste a Drive link.`. 3 → 201 with the file. 4 → 200: a save that does not touch the title or the attachment is judged as before. The server now agrees with the form (S-136).
- Writes data: yes (3, 4)
- Server rule: yes, `CSRReportSerializer.validate`
- Source: BE `csr/serializers.py` (CSRReportSerializer.validate); FE `CSRReportFormPage.jsx:146-155`

### S-159 A linked trial and a report's activity must belong to the grant
- Role: csr edit (API)
- Pre: grant G (TTA project, Season 5); trial T9 of another season; grant H with activity AH
- Steps:
  1. POST `/api/csr/activities/` on G with `linkedTrialId` = T9.
  2. POST `/api/csr/reports/` on G with `activityId` = AH and a link.
  3. POST the same activity on G with a trial of G's own project and season.
- Expect: 1 → 400 `linkedTrialId: That trial isn't one of this grant's trials.`. 2 → 400 `activityId: That activity isn't one of this grant's activities.`. 3 → 201.
- Writes data: yes (3)
- Server rule: yes (before, only the form narrowed the choices)
- Source: BE `csr/serializers.py` (CSRActivitySerializer.validate, CSRReportSerializer.validate); BE `csr/grant_cities.py` (grant_trials)

### S-160 Header "Profile" in the CSR shell opens the CSR Account page (REMOVED)
- Removed 2026-12-12: in the CSR shell the header account menu is hidden (`csrDesign.css:668` `.dashboard-layout:has(.sidebar--csr) .dashboard-header-right{display:none}`); CSR users reach Account from the sidebar avatar menu. D-6 was not reachable; the DashboardLayout change was reverted.

### S-161 Partner counts leave out deleted grants
- Role: csr edit (API)
- Pre: partner P with one activity on grant G and none elsewhere
- Steps:
  1. `GET /api/csr/partner-records/<P>/` and P's row in `GET /api/csr/partner-records/`.
  2. A super admin deletes G (soft delete); read both again.
- Expect: step 1 `activityCount` 1 in both. Step 2 `activityCount` 0 in both, the same as P's own "delivered" list, which leaves out deleted grants.
- Writes data: yes (2)
- Server rule: yes, the counts skip activities and contacts on deleted grants
- Source: BE `csr/views.py` (CSRPartnerRecordViewSet.get_queryset annotate), `csr/serializers.py` (CSRPartnerRecordSerializer.get_activityCount), `csr/live.py`

### S-162 Dashboard says when it could not load
- Role: csr view
- Pre: GET `/api/csr/projects/` answers 500 (made in the browser)
- Steps:
  1. Open `/csr`.
- Expect: the red line "Could not load the CSR dashboard."; no "No grants yet." and no "Total Sanctioned" card. The dashboard asks only for the grants and their certificates: no request to `/api/csr/deliverables/`, `/api/csr/activities/` or `/api/csr/reports/`.
- Writes data: no
- Server rule: no
- Source: FE `CSRDashboard.jsx:186-226, 269-273`; FE test `CSRDashboard.loadFailure.test.jsx`

---

## 5. Suspected defects

Fixed on 12 Dec 2026 (FE `csr/e2e-fixes-1212`, BE `csr/e2e-fixes-1212-be`); the cases now expect the fix. Each line keeps the original finding after "Was:".

- D-1 FIXED: every CSR rail item needs csr view, and csr_certificate left the registry (D-045); S-28. Was: "Work Utilisation" is shown to a user who holds only csr_certificate, but the route needs csr view, so the click lands on "Access Denied". The server also gives csr_certificate no read access to csr data. Evidence: FE `CSRSidebar.jsx:226` vs `App.js:343-347`; BE `permissions/registry.py:98-111` (`'csr': ['csr_certificate']` only).
- D-2 FIXED: "Dashboard" needs csr view like the rest; S-28, S-155. Was: The rail item "Dashboard" is shown to everyone who reaches the CSR shell, with no `canView('csr')` check, while `/csr` needs csr view. Examples are an ADMIN without the csr grant who opened Branding or Funders, a csr_certificate-only user, or any user on `/csr/account`. For them it leads to `/unauthorized`. Evidence: FE `CSRSidebar.jsx:220` vs `App.js:212-216`.
- D-3 FIXED: an ADMIN always has csr view (D-046), so Branding reads the grants; S-155. Was: The route and the API make Branding admin-only by role, but the page also loads `csrAPI.projects.getAll()`, which needs the csr grant. An ADMIN without csr view gets the toast "You do not have permission to perform this action on this module." and "No branding yet" (rows are dropped with the failed `Promise.all`), and the "Project" picker in "New" is empty. Evidence: FE `CSRBrandingPage.jsx:84-95`, `App.js:357-361`; BE `csr/views.py:128-131, 505-508`.
- D-4 FIXED: every CSR list reads all pages (getAllPages). Was: Several lists read only the first page of 100. `CSRPagination.page_size = 100` and `getAll()` is called without `limit` or `getAllPages`:
  - `/csr/reports` (reports, grants and activities), where the gate count, footer totals, Grant filter and Activity column go wrong once there are more than 100 rows. Most likely to show first is activities across all grants, as "—" in the Activity column.
  - The dashboard grants list.
  - The activity form and contact form partner pickers (`/csr/partners/`).
  - The report form activity picker.
  - Evidence: BE `csr/views.py:122-125`; FE `CSRReportsPage.jsx:91-94`, `CSRDashboard.jsx:192`, `CSRActivityFormPage.jsx:192`, `CSRContactFormPage.jsx` (partners effect), `CSRReportFormPage.jsx` (activities effect `csrAPI.activities.getAll({ project })`). Other screens use `getAllPages` (`services/allPages.js`).
- D-5 FIXED: the dashboard shows "Could not load the CSR dashboard." and fetches only the grants; S-162. Was: The dashboard swallows every load failure. Each fetch has `.catch(() => [])`, so the error "Could not load the CSR dashboard." can never show, and a failed load reads as "No grants yet." with "—" figures. It also fetches deliverables, activities and reports and never uses them. Evidence: FE `CSRDashboard.jsx:191-224`.
- D-6 NOT A DEFECT: the header account menu is hidden in the CSR shell (`csrDesign.css:668`), so its "Profile" cannot be reached there. Was: The header account menu in the CSR shell still offers "Profile", which goes to `/profile` in the TTA layout. That is the exit CSRAccountPage was created to remove. Evidence: FE `DashboardLayout.jsx:140-143, 271` vs the comment at `CSRAccountPage.jsx:21-26`.
- D-7 FIXED: "Self" clears the partner; S-56. Was: On the activity form, setting "Delivered By" to "Self" only disables the Partner picker. A partner picked earlier is kept and sent as `partnerId`, and the server accepts Self plus a partner on purpose. Such a "Self" activity then appears under the partner's "Activities delivered", counts in its Activities column, and blocks "Remove". Evidence: FE `CSRActivityFormPage.jsx:295, 653-672`; BE `csr/serializers.py:591-605`, `views.py:409-428, 448-452`.
- D-8 FIXED: the server checks the linked trial and the report's activity; S-159. Was: The server does not check that a linked trial belongs to the activity's grant (`linkedTrialId` queryset is `Trial.objects.all()`), or that a report's `activityId` is on the report's grant. Only the UI narrows the choices. Evidence: BE `csr/serializers.py:515-518, 890-893`.
- D-9 FIXED: the server requires a name and a file or link on create; S-136, S-158. Was: The report rules disagree. The UI requires "Report Name" and a file or link. The API accepts a blank title and neither (`title` has `allow_blank=True`, and there is no cross-field validate). Evidence: FE `CSRReportFormPage.jsx:146-155`; BE `csr/serializers.py:901-913`.
- D-10 FIXED: the partner counts leave out deleted grants; S-161. Was: The partner list counts and the partner detail disagree. `activityCount`/`contactCount` (and the "can't be removed" check) count activities and contacts on soft-deleted grants, while "Activities delivered" and "Contacts" on the detail page exclude them. A partner can read "1 activity" in the list, show "No activities name this partner yet." on its page, and still refuse Remove. Evidence: BE `csr/views.py:391-404, 409-428` vs `448-461` (`live_children`).
- D-12 FIXED: the server refuses a duplicate name in any case; S-157. Was: Activity-type names are not unique on the server. Duplicates are prevented only by the Admin panel's client-side check. Evidence: BE `csr/models.py:189-191`, `csr/serializers.py:213-218`; FE `AdminPage.jsx:124-135`.
- D-13 FIXED: the Account page shows "Last signed in" from the profile and no fixed facts (D-048); S-20. Was: The Account page hard-codes "Signed in at" = "CSR" and "Status" = "Active", whichever door was used and whatever the account's state. Evidence: FE `CSRAccountPage.jsx:99-106`.
- D-14 FIXED: one wording, "Name the partner that delivered this, or set delivery to Self."; S-55. Was: The Partner refusal on the activity form has two wordings. The client says "Name the partner, or set delivery to Self.", while the server says "Name the partner that delivered this, or set delivery to Self.". Which one appears depends on the path. Evidence: FE `CSRActivityFormPage.jsx:256`; BE `csr/serializers.py:603-604`.
- D-15 FIXED: programme writes need csr edit on the server too (D-048); S-156. Was: The Programmes & Workshops page is editable only with csr edit (`readOnly={!canEdit('csr')}`). The server also accepts writes from anyone with the `config` edit grant, so an ADMIN with config edit and csr view only sees a read-only list the server would let them change. Evidence: FE `CSRProgrammesPage.jsx:22, 102`; BE `config/views.py:267-282`.
- D-16 FIXED: moot: an ADMIN always has csr view (D-046), so the Contacts route opens; S-155. Was: For an ADMIN, the Contacts page writes are role-based (`isAdminRole`, matching the server's `IsAdminRole | csr edit`), but the route needs csr view. An ADMIN without the csr grant whom the server would allow to add, edit and delete people cannot open the page. Evidence: FE `App.js:323-327`, `CSRContactsPage.jsx:40`; BE `csr/views.py:714-719`.

Still open:

- D-11: The "in use" count in the activity-type delete refusal also includes activities on deleted grants, so the 409 can name activities nobody can see. Evidence: BE `csr/views.py:323-326`.
