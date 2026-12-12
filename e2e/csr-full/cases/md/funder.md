# CSR funder side: test-case inventory (code as it behaves today)

Trees read: frontend `D:/tta-vendor-dup-fe/src` (cited as `FE/...`), backend `D:/tta-csr-integ-be/backend` (cited as `BE/...`).
All on-screen strings below are copied from the code. Curly quotes and the ellipsis character are as written in the source (`’`, `…`, `—`, `–`, `·`, `₹`).

Role meanings used below:
- super admin = `SUPER_ADMIN`; admin = `ADMIN`
- CSR editor = non-admin staff with the `csr` grant can_edit; CSR viewer = non-admin staff with `csr` can_view only
- funder = `CSR_CLIENT` login created by "Onboard Funder"

## Routes in this area

| Route | Guard | Renders | Source |
|---|---|---|---|
| `/csr/clients` | RoleBasedRoute SUPER_ADMIN, ADMIN (else `/unauthorized`) | Funders page (`CSRClientsPage` -> `FunderLogins`) | FE/App.js:352-356 |
| `/csr/branding` | RoleBasedRoute SUPER_ADMIN, ADMIN | Branding page (`BrandingManager`) | FE/App.js:357-361 |
| `/csr/:id` (tab "Funder") | GrantedRoute csr view; tab shown only to SUPER_ADMIN/ADMIN role | `CSRGrantFunderTab` = FunderLogins(projectId) + BrandingManager(projectId) | FE/App.js (csr/:id), FE/components/csr/CSRProjectDetailPage.jsx:286-288, 907, 1263 |
| `/csr/:id/funder-preview` | GrantedRoute csr view (outside the CSR shell) | `FunderPreviewPage` | FE/App.js:378-382 |
| `/client/:slug/login` | public | `ClientLogin` | FE/App.js:107 |
| `/client` | `FunderRoute`: signed out -> `ClientSignedOut`; signed in non-funder -> `/unauthorized`; funder -> `ClientPortalPage` | | FE/App.js:388-392, FE/auth/FunderRoute.jsx:14-17 |
| `/client#project` `#activities` `#athletes` `#reports` `#deliverables` `#certificate` | tab kept in URL hash | | FE/components/client/ClientPortalPage.jsx:25-38 |
| `/` | funder -> `/client`, staff -> `/dashboard` | | FE/App.js:89-97 |
| `/unauthorized` | public | "Access Denied" page | FE/components/Unauthorized.jsx |
| any staff route inside `DashboardLayout` (`/dashboard`, `/csr`, `/csr/...`, `/trials`...) | a funder session is redirected to `/client` | | FE/components/layout/DashboardLayout.jsx:166-168 |

## API endpoints used

Funder (portal):
- `POST /api/auth/login/` (throttle scope `login`, 10/min per IP) - BE/accounts/views.py:73-120, BE/backend/settings.py:172-178
- `POST /api/auth/token/refresh/` (on any 401) - FE/services/api.js:93-135, 242-280
- `POST /api/auth/change-password/` - BE/accounts/views.py:185-222
- `GET /api/client/branding/<slug>/` (public, throttle `branding` 60/min) - BE/csr/client_views.py:168-181
- `GET /api/client/branding/<slug>/<logo|login-image>/?v=<version>` (public, same throttle) - BE/csr/client_views.py:184-202
- `GET /api/client/my-branding/[?project_id=]` - BE/csr/client_views.py:205-217
- `GET /api/client/project/[?project_id=]` (list; server ignores project_id here and returns every grant the login may open, own first) - BE/csr/client_views.py:89-104
- `GET /api/client/activities/[?project_id=]` - BE/csr/client_views.py:107-117
- `GET /api/client/activities/<id>/photos/<photoId>/?v=<version>` - BE/csr/client_views.py:118-128
- `GET /api/client/reports/[?project_id=]` - BE/csr/client_views.py:131-139
- `GET /api/client/reports/<id>/file/` - BE/csr/client_views.py:140-149
- `GET /api/client/deliverables/[?project_id=]` - BE/csr/client_views.py:152-165
- `GET /api/client/athletes/[?project_id=]` - BE/csr/client_views.py:257-261
- `GET /api/client/certificate/[?project_id=]` - BE/csr/client_views.py:220-254
- Router detail routes also exist (not used by the UI): `GET /api/client/{project,activities,reports,deliverables,athletes}/<id>/`
- `GET /api/permissions/me/` (staff only: since 12 Dec 2026 a funder session no longer fires it on tab focus) - FE/auth/AuthContext.jsx:131-147

Staff:
- `GET /api/csr/clients/` (admin role only) - BE/csr/views.py:803-813
- `POST /api/csr/clients/` body `{projectId, firstName, lastName, email, password}` - BE/csr/views.py:815-858
- `PATCH /api/csr/clients/<id>/access/` body `{isActive}` - BE/csr/views.py:861-904
- `POST /api/csr/clients/<id>/password/` body `{password}` - BE/csr/views.py:993-1040
- `PATCH /api/csr/clients/<id>/years/` body `{extraProjectIds}` - BE/csr/views.py:932-990
- `GET /api/csr/projects/` (pickers; page size 100) - BE/csr/views.py:122-131
- `GET/POST /api/csr/branding/`, `PUT/DELETE /api/csr/branding/<id>/` (JSON, or multipart with `data` + `logo` / `login-image` / `remove` parts) - BE/csr/views.py:499-542, FE/services/api.js:1194-1210, 1341-1346
- `GET /api/csr/projects/<id>/funder-view/` (csr view grant; ModulePermission refuses CSR_CLIENT) - BE/csr/views.py:297-303, BE/csr/funder_scope.py:114-127
- `GET /api/csr/activities/<id>/photos/<photoId>/`, `GET /api/csr/reports/<id>/file/` (preview only) - FE/services/api.js:1247, 1267

Server refusal texts referenced below:
- Admin-only funder endpoints: `403 {"detail": "Admins only."}` - BE/csr/views.py:804, 816, 876, 943, 1006
- Branding CRUD by non-admin: `403 {"detail": "Admins only."}` (IsAdminRole.message) - BE/csr/views.py:43-49, 505-508
- Any internal module (`/api/csr/...` grant routes, `/api/trials/` etc.) called by a funder: `403 {"detail": "You do not have permission to perform this action on this module."}` - BE/permissions/enforcement.py:57-66
- `/api/client/...` called by staff: `403 {"detail": "CSR client access required."}`; by a CSR_CLIENT with no link: `403 {"detail": "CSR client access required.", "code": "no_project"}` - BE/csr/client_permissions.py:10-25
- Grant not openable / hidden row: `404 {"detail": "Not found."}` - BE/csr/client_views.py:51-68

---

## A. Staff: Funders page and grant Funder tab

### F-01 Funders page opens for an admin
- Role: admin (repeat as super admin)
- Pre: at least one funder login exists
- Steps: 1. Sign in at `/csr/login`. 2. In the CSR sidebar click "Funders" (route `/csr/clients`).
- Expect: heading "Funders"; text "Each funder gets a read-only login onto one grant. They sign in with the password you set, and can change it from their portal."; button "Onboard Funder"; column heads "Onboarded", "Funder", "Email", "Grant", "Access"; each row shows date (e.g. "08 Oct 2026"), name, email, grant name, portal path with "Copy link", and buttons "Other years", "Reset password", "Revoke"; footer "Showing N of N funders onboarded in total" ("funder" when N = 1).
- Writes data: no
- Server rule: yes (`GET /api/csr/clients/` admin role only)
- Source: FE/components/csr/CSRClientsPage.jsx:401-411, 422-495; FE/components/layout/CSRSidebar.jsx:195, 228; BE/csr/views.py:803-813

### F-02 Funders page empty state
- Role: admin
- Pre: no funder logins exist
- Steps: 1. Open `/csr/clients`.
- Expect: "No funders onboarded yet" and "Onboarding a funder creates their portal login and ties it to one grant — they see that grant and nothing else."; no "Showing ..." footer.
- Writes data: no
- Server rule: no
- Source: FE/components/csr/CSRClientsPage.jsx:432-438, 488

### F-03 CSR editor / viewer cannot reach the Funders or Branding pages (UI)
- Role: CSR editor, CSR viewer (non-admin role)
- Pre: user holds the csr grant, role is not SUPER_ADMIN/ADMIN
- Steps: 1. Sign in at `/csr/login`. 2. Look at the sidebar. 3. Type `/csr/clients` in the address bar. 4. Type `/csr/branding`.
- Expect: sidebar has no "Funders" and no "Branding" items; both URLs land on `/unauthorized` showing "Access Denied" and "You don't have permission to access this page. Please contact your administrator if you believe this is an error." with buttons "Go Back" and "Dashboard".
- Writes data: no
- Server rule: no (route guard)
- Source: FE/App.js:352-361; FE/auth/RoleBasedRoute.jsx:16-18; FE/components/layout/CSRSidebar.jsx:195, 228-229; FE/components/Unauthorized.jsx

### F-04 Non-admin staff refused by the funder API
- Role: CSR editor (also CSR viewer)
- Pre: signed-in non-admin token
- Steps: 1. Call `GET /api/csr/clients/`. 2. `POST /api/csr/clients/` with a valid body. 3. `PATCH /api/csr/clients/<id>/access/ {"isActive": false}`. 4. `POST /api/csr/clients/<id>/password/ {"password": "Xyz12345!"}`. 5. `PATCH /api/csr/clients/<id>/years/ {"extraProjectIds": []}`. 6. `GET /api/csr/branding/`.
- Expect: every call `403 {"detail": "Admins only."}`; nothing changes.
- Writes data: no
- Server rule: yes (as listed)
- Source: BE/csr/views.py:803-806, 815-817, 875-877, 942-944, 1005-1007, 505-508

### F-05 Grant Funder tab shown to admins only
- Role: admin (positive); CSR editor and CSR viewer (negative)
- Pre: a grant exists
- Steps: 1. Open `/csr/<grantId>`. 2. Read the tab row.
- Expect: admin sees tabs "Overview", "Contacts (n)", "Activities (n)", "Reports (n)", "Contracts", "Athletes (n)", ["Utilisation" when the user can view certificates], "Funder". CSR editor/viewer: no "Funder" tab and no `/api/csr/clients/` call is made.
- Writes data: no
- Server rule: no
- Source: FE/components/csr/CSRProjectDetailPage.jsx:284-288, 897-908; FE/components/csr/CSRProjectDetailPage.funderTab.test.jsx:132-145

### F-06 Funder tab content and empty state
- Role: admin
- Pre: grant G with no funder login; grant H with one login
- Steps: 1. Open `/csr/<G>` and click tab "Funder". 2. Repeat for H.
- Expect: section "Funder logins" with "The read-only logins that sign in to this grant." and button "Onboard Funder". For G: "No funder login on this grant yet" and "Onboarding a funder creates their portal login and ties it to this grant." For H: only H's logins are listed (logins of other grants are left out). Below a divider: section "Portal branding" (see F-33).
- Writes data: no
- Server rule: no
- Source: FE/components/csr/CSRClientsPage.jsx:375, 388-400, 427-431; FE/components/csr/CSRGrantFunderTab.jsx:11-19

### F-07 Funder tab lists logins that open this grant as another year (read-only)
- Role: admin
- Pre: login L signs in to grant A and has grant B ticked in "Other years"
- Steps: 1. Open `/csr/<B>`, tab "Funder".
- Expect: below the table, heading "Also open this grant as another year", text "These logins sign in to another grant and have this one ticked as another year. They are managed on their own grant’s Funder tab or on the Funders page."; L's row shows "Signs in to <A name>" and no action buttons ("Revoked" pill if revoked).
- Writes data: no
- Server rule: no
- Source: FE/components/csr/CSRClientsPage.jsx:376-378, 499-524

### F-08 Onboard a funder from the Funders page (happy path, link created)
- Role: admin
- Pre: grant G exists with a funder set and NO branding row; email not used by any user
- Steps: 1. `/csr/clients` -> click "Onboard Funder". 2. Dialog "Onboard a Funder": pick "Project" option "<Funder> — <Grant>". 3. Fill "First Name", "Last Name", "Email", "Initial Password" (8+ chars, not common, not all digits). 4. Click "Create Funder".
- Expect: button reads "Creating…" while saving; dialog closes; dialog "Send these to the funder" opens (F-14); row appears in the table with portal path `/client/<slug>/login` where slug = slugified funder name (e.g. "Vardhman Steel" -> `vardhman-steel`; `-2`, `-3` appended if taken); a branding row for G now exists (visible on `/csr/branding`).
- Writes data: yes (User role CSR_CLIENT, CSRClientUser, CSRClientBranding if none)
- Server rule: yes (`POST /api/csr/clients/` 201)
- Source: FE/components/csr/CSRClientsPage.jsx:21-99, 354-373; BE/csr/views.py:815-858; BE/csr/portal_links.py:20-37; BE/csr/test_portal_links.py:24-63

### F-09 Second login on the same grant reuses the existing link
- Role: admin
- Pre: grant G already has branding (slug `acme`)
- Steps: 1. Onboard a second login on G (F-08 steps).
- Expect: both rows show `/client/acme/login`; branding (logo, colour, slug) unchanged.
- Writes data: yes
- Server rule: yes
- Source: BE/csr/portal_links.py:32-37; BE/csr/test_portal_links.py:34-46

### F-10 Onboard form client-side validation
- Role: admin
- Pre: none
- Steps: 1. "Onboard Funder". 2. Click "Create Funder" with everything empty. 3. Enter email `abc`, click again. 4. Enter password `short`, click again.
- Expect: "Project" helper "Pick a project"; "Email" helper "Required" then "Enter a valid email"; "Initial Password" helper "At least 8 characters" (otherwise its helper reads "Share this with the funder; they can change it with Change password on their portal."). No request sent.
- Writes data: no
- Server rule: no
- Source: FE/components/csr/CSRClientsPage.jsx:31-39, 63-88

### F-11 Onboard refused by the server (duplicate email / weak password / bad project)
- Role: admin
- Pre: a user with email E exists
- Steps: 1. Onboard with email E (any case). 2. Onboard with password `password123` or `12345678`. 3. (API) POST with a non-existent or deleted `projectId`.
- Expect: dialog stays open; error snackbar shows the server text joined: "A user with this email already exists." / "This password is too common." / "This password is entirely numeric." / "Project not found."; HTTP 400 `{"success": false, "errors": {...}}`; nothing created (no branding row either).
- Writes data: no
- Server rule: yes (`POST /api/csr/clients/` 400)
- Source: FE/components/csr/CSRClientsPage.jsx:363-370; BE/csr/views.py:826-845; BE/backend/settings.py:135-140; BE/csr/test_portal_links.py:63

### F-12 Onboard with no grants
- Role: admin
- Pre: no live CSR grants
- Steps: 1. "Onboard Funder".
- Expect: "Project" disabled with helper "No CSR projects yet — create one first."; "Create Funder" disabled.
- Writes data: no
- Server rule: no
- Source: FE/components/csr/CSRClientsPage.jsx:52, 63-68, 93

### F-13 Onboard from the grant's Funder tab is locked to that grant
- Role: admin
- Pre: grant G
- Steps: 1. `/csr/<G>` tab "Funder" -> "Onboard Funder".
- Expect: "Project" preselected to "<Funder> — <G>" and the list holds only G; save sends `projectId` = G.
- Writes data: yes on save
- Server rule: yes
- Source: FE/components/csr/CSRClientsPage.jsx:526-533; FE/components/csr/CSRProjectDetailPage.funderTab.test.jsx:168

### F-14 Send details dialog after onboarding
- Role: admin
- Pre: F-08 just completed
- Steps: 1. Read dialog "Send these to the funder". 2. Click "Copy all". 3. Paste into a text editor. 4. Click "Done".
- Expect: text "The password is shown only now. Copy the details and send them to the funder."; read-only fields "Portal link" (`<origin>/client/<slug>/login`), "Email", "Password"; snackbar "Details copied." (or "Copy failed. Select the text and copy it." if the clipboard is blocked); pasted text is exactly five lines: "Your CSR programme portal", "Link: <url>", "Email: <email>", "Password: <password>", "After signing in, you can change the password with Change password at the top of the portal."; reopening the page never shows the password again.
- Writes data: no
- Server rule: no
- Source: FE/components/csr/CSRClientsPage.jsx:204-257, 359-361

### F-15 Copy link on a row / row with no link
- Role: admin
- Pre: login A on a grant with active branding; login B on a grant whose branding is "Inactive" or deleted
- Steps: 1. `/csr/clients`, click "Copy link" on A. 2. Look at B's row on `/csr/clients` and on B's grant "Funder" tab.
- Expect: A: snackbar "Link copied." (or "Copy failed. Select the link and copy it."), clipboard holds `<origin>/client/<slug>/login`. B: no "Copy link"; text "No portal link. Set it up on the Branding page." (Funders page) / "No portal link. Set it up under Portal branding below." (Funder tab).
- Writes data: no
- Server rule: yes (portalPath is '' when branding inactive or missing)
- Source: FE/components/csr/CSRClientsPage.jsx:447-465; BE/csr/portal_links.py:40-47; BE/csr/test_portal_links.py:58

### F-16 Reset a funder's password
- Role: admin
- Pre: funder login F
- Steps: 1. Click "Reset password" on F. 2. Dialog "Reset password": read text. 3. Type a new password in "New Password". 4. Click "Reset Password".
- Expect: text "Sets a new password for <email>. They sign in with this one from now on." (no claim that open sessions end, D-048); button "Saving…" while saving; snackbar "Password reset for <email>."; dialog closes; F can sign in with the new password and not the old one; F's `is_active` is unchanged (a revoked login stays revoked).
- Writes data: yes
- Server rule: yes (`POST /api/csr/clients/<id>/password/` 200; refresh tokens blacklisted)
- Source: FE/components/csr/CSRClientsPage.jsx:101-137, 117-119, 319-334; BE/csr/views.py:993-1040; FE/components/csr/CSRClientsPage.test.jsx:31

### F-17 Reset password validation (client and server)
- Role: admin
- Pre: funder login F with email `acme@x.org`
- Steps: 1. "Reset password", type `abc`, click "Reset Password". 2. Type `password1`, click. 3. Type `acme@x.org1` or similar.
- Expect: 1: helper "At least 8 characters", no request. 2: snackbar "This password is too common." 3: snackbar "The password is too similar to the email address." (UserAttributeSimilarityValidator runs because the user is passed). HTTP 400 `{"success": false, "errors": {"password": [...]}}`.
- Writes data: no
- Server rule: yes
- Source: FE/components/csr/CSRClientsPage.jsx:107-109, 325-330; BE/csr/views.py:1021-1032; FE/components/csr/CSRClientsPage.test.jsx:42-62

### F-18 Revoke portal access
- Role: admin
- Pre: active funder login F, F signed in on another browser at `/client`
- Steps: 1. Click "Revoke" on F. 2. Confirm dialog title "Revoke portal access", message "Revoke portal access for <email>? They are signed out immediately. Their reports and certificate are kept, and you can restore access later.", click "Revoke" (shows "Working…"). 3. In F's browser, click any tab or refocus the window.
- Expect: snackbar "Access revoked."; row shows pill "Revoked" and button "Restore". F's next API call returns 401, the token refresh fails (blacklisted), and F is sent to `/client/<slug>/login?reason=expired`, which shows "Your session ended. Sign in again." (then the `?reason` leaves the address).
- Writes data: yes (`is_active=false`, refresh tokens blacklisted)
- Server rule: yes (`PATCH /api/csr/clients/<id>/access/` 200)
- Source: FE/components/csr/CSRClientsPage.jsx:293-317, 473, 480-482; FE/components/common/ConfirmDialog.jsx:48-58; BE/csr/views.py:861-904; FE/services/api.js:121-135; FE/auth/loginDoor.js:62-71

### F-19 Revoked funder cannot sign in
- Role: funder (revoked)
- Pre: F revoked (F-18)
- Steps: 1. Open `/client/<slug>/login`, enter F's email and correct password, click "Sign In".
- Expect: red alert "Invalid email or password" (not "Account is disabled", see defects); stays on the login page.
- Writes data: no
- Server rule: yes (`POST /api/auth/login/` 401 `{"success": false, "message": "Invalid email or password"}`)
- Source: BE/accounts/backends.py:20; BE/accounts/views.py:91-115; FE/components/client/ClientLogin.jsx:138-151

### F-20 Restore portal access
- Role: admin
- Pre: F revoked
- Steps: 1. Click "Restore" on F. 2. Confirm "Restore portal access" / "Restore portal access for <email>?" with "Restore". 3. F signs in.
- Expect: snackbar "Access restored."; "Revoked" pill gone; button reads "Revoke"; F signs in and sees the same reports/certificate as before.
- Writes data: yes
- Server rule: yes
- Source: FE/components/csr/CSRClientsPage.jsx:293-317; BE/csr/views.py:897-904

### F-21 Access endpoint guards (API)
- Role: admin
- Pre: a CSRClientUser link whose user is not CSR_CLIENT (data fault), any link id
- Steps: 1. `PATCH /api/csr/clients/<id>/access/ {"isActive": "no"}`. 2. Same on a link whose user is staff.
- Expect: 1: `400 {"success": false, "errors": {"isActive": "Must be true or false."}}`. 2: `403 {"detail": "Not a funder account."}` (same guard on `/password/` and `/years/`).
- Writes data: no
- Server rule: yes
- Source: BE/csr/views.py:879-895, 950-955, 1013-1018

### F-22 Other years: tick a same-funder grant
- Role: admin
- Pre: login L on grant A (funder X); grants B and C also funded by X; grant D funded by Y
- Steps: 1. Click "Other years" on L. 2. Dialog "Other years": read the list. 3. Tick B, click "Save". 4. Sign in as L and open `/client`.
- Expect: text "<email> signs in to <A>. Tick any other grant they should also be able to open from the year switcher on their portal."; checkboxes for B and C only, each labelled "<X> — <name> · FY <yyyy-yy>" (or "· No financial year"); D is not offered. After Save: "Saving…", snackbar "Years updated for <email>.", row shows "Also sees: <B> (FY ...)". L's portal shows B in the year switcher.
- Writes data: yes
- Server rule: yes (`PATCH /api/csr/clients/<id>/years/` 200)
- Source: FE/components/csr/CSRClientsPage.jsx:139-202, 336-352, 466-470; BE/csr/views.py:932-990; FE/components/csr/CSRClientsPage.test.jsx:108-134

### F-23 Other years: login whose grant has no funder
- Role: admin
- Pre: login L on grant A with no funder set
- Steps: 1. "Other years" on L.
- Expect: "There are no other grants of this funder."; Save sends an empty list.
- Writes data: yes on Save (no change)
- Server rule: no
- Source: FE/components/csr/CSRClientsPage.jsx:153-157, 172-173; FE/components/csr/CSRClientsPage.test.jsx:135

### F-24 Other years: legacy other-funder grant is labelled and can only be removed
- Role: admin
- Pre: login L (funder X) already linked to grant D of funder Y (linked before the rule)
- Steps: 1. "Other years" on L. 2. Untick D, "Save". 3. Reopen "Other years".
- Expect: step 1: D listed after the same-funder grants with " (another funder)" appended and red text "Linked before only the same funder’s grants were allowed. Once unticked and saved, it cannot be ticked again."; D ticked. Resubmitting with D still ticked is accepted. Step 3: D is no longer offered.
- Writes data: yes
- Server rule: yes (already-linked foreign grant kept on resubmit; removed one cannot be re-added)
- Source: FE/components/csr/CSRClientsPage.jsx:154-191; BE/csr/views.py:967-976; BE/csr/test_funder_login_same_funder.py:95-116

### F-25 Other years: server refuses another funder's grant (API / stale page)
- Role: admin
- Pre: login L on A (funder X); grant D funder Y; grant E with no funder
- Steps: 1. `PATCH /api/csr/clients/<L>/years/ {"extraProjectIds": [D]}`. 2. Same with [E]. 3. With `[999999]`. 4. With `"abc"`.
- Expect: 1: `400 errors.extraProjectIds` = "Not the same funder: <D> is funded by <Y> (this login is for <X>)." 2: "Funder not set, so the same funder cannot be confirmed: <E> has no funder set (this login is for <X>)." 3: "Grant not found: [999999]." 4: "A list of grant ids." In the UI the same text appears in the error snackbar. Nothing saved.
- Writes data: no
- Server rule: yes
- Source: BE/csr/views.py:907-929, 957-976; FE/components/csr/CSRClientsPage.jsx:343-348; FE/components/csr/CSRClientsPage.test.jsx:162

### F-26 Other years: own grant never stored as extra; untick removes access
- Role: admin
- Pre: L on A with B ticked
- Steps: 1. (API) PATCH years with `[A, B]`. 2. Untick B in the dialog, "Save". 3. As L, call `GET /api/client/activities/?project_id=<B>`.
- Expect: 1: A silently dropped, only B stored. 3: `404 {"detail": "Not found."}`; L's year switcher no longer lists B.
- Writes data: yes
- Server rule: yes
- Source: BE/csr/views.py:957; BE/csr/client_permissions.py:61-75; BE/csr/test_funder_years.py:57-66

### F-27 Branding page list and create
- Role: admin
- Pre: grant G without branding
- Steps: 1. Sidebar "Branding" (`/csr/branding`). 2. Click "New". 3. Dialog "New Branding": pick "Project" G. 4. Check "Funder name" fills from the grant (read-only) and "Slug (URL key)" is suggested. 5. Click "Save".
- Expect: page heading "Client Portal Branding", text mentioning `/client/<slug>/login`, buttons "Admin Settings" and "New"; slug helper "Invitation link: /client/<slug>/login. It locks once the funder signs in."; "Funder name" helper "The grant's funder. Renamed in Admin > CSR > Funder Organisations, by an admin."; a live "Preview" panel shows "Sign in to your programme report" and "Programme report for <name>". After Save: snackbar "Branding saved.", a row with the name and `/client/<slug>/login`.
- Writes data: yes
- Server rule: yes (`POST /api/csr/branding/`, admin only)
- Source: FE/components/csr/CSRBrandingPage.jsx:99-103, 223-267, 316-335, 355-431

### F-28 Branding validation
- Role: admin
- Pre: none
- Steps: 1. "New", Save with no project and empty slug. 2. Enter "Primary colour" `blue`, Save. 3. Enter "Primary colour" `#FFFFF0`.
- Expect: 1: "Pick a project", slug "Required". 2: "Use a 6-digit hex colour, e.g. #2C6A4F." 3: helper "Too light for text on white; the portal will use a darker shade of it for text." (saves).
- Writes data: no (1, 2)
- Server rule: no (client-side); server also validates colour
- Source: FE/components/csr/CSRBrandingPage.jsx:17-18, 198-231; BE/csr/serializers.py:1555-1559

### F-29 Branding image rules
- Role: admin
- Pre: branding row exists
- Steps: 1. Edit -> "Logo" "Upload" a 2 MB PNG. 2. Upload a `.gif`. 3. Upload a valid logo with empty margins, Save. 4. Click "Remove" on the logo, Save.
- Expect: hint text "PNG, JPG or WEBP, up to 1 MB. Empty edges are trimmed." / "Optional programme photo, up to 4 MB. A dark overlay keeps text readable."; refused files show an inline error (server text, e.g. "Upload a PNG, JPG or WEBP image."); a refused image on save gives "Nothing was saved. Logo: <reason>"; a picked file shows "<name>, <size>, uploaded when you save"; after Remove + Save the pasted "Logo URL" (if any) is used again.
- Writes data: yes (3, 4)
- Server rule: yes (BE/csr/brand_images.py size/type checks)
- Source: FE/components/csr/CSRBrandingPage.jsx:127-188, 241-263, 404-407; BE/csr/brand_images.py:18-48

### F-30 Branding Status "Inactive" kills the door
- Role: admin, then funder
- Pre: branding row for slug `acme`, logins on that grant
- Steps: 1. Edit branding, "Status" -> "Inactive", Save. 2. `/csr/clients`. 3. Visit `/client/acme/login`.
- Expect: 2: row pill "Inactive" on Branding page; funder rows show "No portal link. Set it up on the Branding page.". 3: warning "This portal link isn't recognised. Use the link from your invitation email." over a working, unbranded form (title "CSR Portal", graphite).
- Writes data: yes
- Server rule: yes (`GET /api/client/branding/acme/` 404 for inactive)
- Source: FE/components/csr/CSRBrandingPage.jsx:367, 412-415; BE/csr/client_views.py:178-181; BE/csr/portal_links.py:47

### F-31 Delete branding
- Role: admin
- Pre: branding row
- Steps: 1. Click the delete icon ("Delete branding <name>"). 2. Confirm title "Delete branding", message `Delete branding "<name>"?`, click "Delete".
- Expect: snackbar "Branding deleted."; logins on that grant show "No portal link..."; the old slug's login page shows the unrecognised-link warning.
- Writes data: yes
- Server rule: yes
- Source: FE/components/csr/CSRBrandingPage.jsx:269-287

### F-32 Slug lock after the funder signed in
- Role: admin
- Pre: a funder of the grant has signed in at least once
- Steps: 1. Edit the grant's branding.
- Expect: "Slug (URL key)" disabled with helper "Locked: a funder has already signed in at /client/<slug>/login."; changing it via API -> 400 "A funder has already signed in through this link, so it can no longer change." The lock engages after a real sign-in through the portal login, which now writes `last_login` (D-01 fixed).
- Writes data: no
- Server rule: yes
- Source: FE/components/csr/CSRBrandingPage.jsx:396-403; BE/csr/serializers.py:1491-1535

### F-33 Funder tab Portal branding section
- Role: admin
- Pre: grant G with no branding; grant H with branding
- Steps: 1. `/csr/<G>` tab "Funder". 2. Click "New", Save. 3. `/csr/<H>` tab "Funder".
- Expect: heading "Portal branding" with text "The logo, colours and login image of this grant’s funder portal, and the link its logins sign in at. It belongs to this grant only; other grants of <funder> keep their own. ..."; G: "No branding for this grant yet" / "Without it, this grant’s logins have no portal link of their own." and "New" (Project fixed to G, disabled). After Save the logins table reloads and shows the new link. H: only H's row, no "Admin Settings" button, no "New".
- Writes data: yes
- Server rule: yes
- Source: FE/components/csr/CSRBrandingPage.jsx:289-315, 341-346; FE/components/csr/CSRGrantFunderTab.jsx:12-17

---

## B. Funder login page, branding, sign out, password

### F-34 Branded login page loads
- Role: funder (signed out)
- Pre: active branding slug `acme` with logo, primary colour, funder name "Acme Foundation"
- Steps: 1. Open `/client/acme/login` at desktop width (>= 1200 px).
- Expect: browser tab title "Acme Foundation · CSR Portal"; left hero (landmark "Acme Foundation CSR Portal") with "Programme report", "Acme Foundation", "What your grant has delivered, where and when, with photos and reports, kept up to date by India Khelo Football." in the funder colour (or login image with dark overlay); right side: logo and "Acme Foundation" in one row, heading "Sign in", "Use the email your invitation was sent to.", fields with placeholders "Email address" and "Password", eye button "Show password", button "Sign In", footer "Forgotten your password? Ask your programme contact to reset it." and "Delivered by India Khelo Football". No OTP option.
- Writes data: no
- Server rule: yes (`GET /api/client/branding/acme/` public)
- Source: FE/components/client/ClientLogin.jsx:125-131, 250-349, 366-506; BE/csr/client_views.py:168-181

### F-35 Login page without branding colour or logo
- Role: funder (signed out)
- Pre: active branding with no colour and no logo
- Steps: 1. Open `/client/<slug>/login`.
- Expect: graphite hero and button (never TTA amber); an avatar with the first letter of the funder name beside the name; tab title "<Funder> · CSR Portal".
- Writes data: no
- Server rule: no
- Source: FE/components/client/ClientLogin.jsx:63-66, 159-166, 384-390

### F-36 Broken logo falls back to initial
- Role: funder
- Pre: branding whose logo URL 404s
- Steps: 1. Open the login page.
- Expect: avatar with initial + name instead of a broken image.
- Writes data: no
- Server rule: no
- Source: FE/components/client/ClientLogin.jsx:237, 375; FE/components/client/ClientLogin.test.jsx:152

### F-37 Wrong / unknown slug
- Role: anyone signed out
- Pre: no branding with slug `nope`
- Steps: 1. Open `/client/nope/login`. 2. Sign in with a valid funder account.
- Expect: warning "This portal link isn't recognised. Use the link from your invitation email."; title "CSR Portal"; form still works and signs the funder in to `/client`; the slug `nope` is NOT remembered (later expiry goes to `/client`, which shows the neutral signed-out text, F-46).
- Writes data: no
- Server rule: yes (`GET /api/client/branding/nope/` 404)
- Source: FE/components/client/ClientLogin.jsx:69, 114-120, 147-149, 411-413; FE/components/client/ClientLogin.test.jsx:62-95

### F-38 Wrong password
- Role: funder
- Pre: funder login exists
- Steps: 1. `/client/<slug>/login`, enter correct email, wrong password, "Sign In".
- Expect: "Signing in…" briefly, then red alert "Invalid email or password"; stays on the page.
- Writes data: no
- Server rule: yes (`POST /api/auth/login/` 401)
- Source: BE/accounts/views.py:111-115; FE/services/api.js:301-326; FE/auth/AuthContext.jsx:300-306

### F-39 Empty fields / malformed email
- Role: anyone
- Pre: none
- Steps: 1. Click "Sign In" with both fields empty. 2. Type `abc` in "Email address" and any password, click "Sign In".
- Expect: 1: red alert "Enter your email and password." (no request). 2: the browser's own email validation tooltip blocks the submit (field is `type="email"`, no `noValidate`); no request.
- Writes data: no
- Server rule: no
- Source: FE/components/client/ClientLogin.jsx:133-136, 422-441

### F-40 Show / hide password
- Role: anyone
- Pre: none
- Steps: 1. Type a password. 2. Click "Show password". 3. Click "Hide password".
- Expect: the field toggles between plain text and masked; button label swaps.
- Writes data: no
- Server rule: no
- Source: FE/components/client/ClientLogin.jsx:443-474

### F-41 Login throttling
- Role: anyone (same IP)
- Pre: none
- Steps: 1. Submit 11 sign-in attempts within one minute (any credentials).
- Expect: the 11th shows red alert "Request was throttled. Expected available in N seconds." (DRF text); a correct password is also refused until the window passes.
- Writes data: no
- Server rule: yes (`POST /api/auth/login/` 429, scope `login` 10/min)
- Source: BE/accounts/views.py:78-79; BE/backend/settings.py:172-173; FE/services/api.js:319-325

### F-42 Branding lookup throttled
- Role: anyone (same IP)
- Pre: none
- Steps: 1. Load `/client/<slug>/login` (or the branding image URLs) more than 60 times in a minute.
- Expect: the page renders the plain unbranded door ("CSR Portal", graphite) WITHOUT the unrecognised-link warning (only a 404 shows that warning).
- Writes data: no
- Server rule: yes (`GET /api/client/branding/<slug>/` 429, scope `branding` 60/min)
- Source: FE/components/client/ClientLogin.jsx:96-98, 116-120; BE/csr/client_views.py:176-177; BE/backend/settings.py:177

### F-43 Successful sign in remembers the slug
- Role: funder
- Pre: active branding slug `acme`
- Steps: 1. `/client/acme/login`, valid credentials, "Sign In". 2. Inspect localStorage.
- Expect: lands on `/client`; `tta_client_slug` = `acme`.
- Writes data: no (browser storage only)
- Server rule: yes
- Source: FE/components/client/ClientLogin.jsx:140-150; FE/components/client/ClientLogin.test.jsx:96

### F-44 Already signed in
- Role: funder; staff
- Pre: funder session in browser A; staff session in browser B
- Steps: 1. A: open `/client/acme/login`. 2. B: open `/client/acme/login`. 3. B: sign in with the funder's credentials.
- Expect: 1: immediately redirected to `/client`. 2: info alert "You're signed in to TTA as staff. Sign in with the client's account to view their portal." 3: the portal opens as the funder.
- Writes data: no
- Server rule: no
- Source: FE/components/client/ClientLogin.jsx:71, 80-83, 106-108, 414-416; FE/components/client/ClientLogin.test.jsx:166-198

### F-45 Staff account signs in on a funder door
- Role: CSR editor / admin
- Pre: signed out
- Steps: 1. `/client/acme/login`, sign in with a staff account.
- Expect: navigates to `/client`, which sends staff to `/unauthorized` ("Access Denied"); no `tta_client_slug` left behind.
- Writes data: no
- Server rule: no
- Source: FE/components/client/ClientLogin.jsx:147-150; FE/auth/FunderRoute.jsx:16; FE/auth/AuthContext.jsx:44-51

### F-46 Signed-out `/client` with and without a remembered door
- Role: funder (signed out)
- Pre: case 1 `tta_client_slug=acme`; case 2 no slug
- Steps: 1. Open `/client`.
- Expect: case 1: redirected to `/client/acme/login`. Case 2: centred text "Your session has ended. Open your organisation’s portal link to sign in again — it is in the invitation email from India Khelo Football." (never the staff `/login`).
- Writes data: no
- Server rule: no
- Source: FE/components/client/ClientSignedOut.jsx:11-27; FE/auth/FunderRoute.jsx:15

### F-47 Session-ended notice is shown once
- Role: funder
- Pre: none
- Steps: 1. Open `/client/acme/login?reason=expired`. 2. Reload.
- Expect: 1: info alert "Your session ended. Sign in again."; address becomes `/client/acme/login`. 2: no alert.
- Writes data: no
- Server rule: no
- Source: FE/components/client/ClientLogin.jsx:70, 84-92, 417-419; FE/components/client/ClientLogin.test.jsx:120-150

### F-48 Session expiry sends the funder to their own door
- Role: funder
- Pre: signed-in funder with `tta_client_slug=acme`
- Steps: 1. Make the refresh fail (revoke, or wait out the 8 h local timer / set `tta_login_time` older than 8 h and reload).
- Expect: no browser `alert()`; redirect to `/client/acme/login?reason=expired` with "Your session ended. Sign in again."
- Writes data: no
- Server rule: no
- Source: FE/auth/AuthContext.jsx:176-181, 229-238; FE/auth/loginDoor.js:47-71; FE/services/api.js:121-135

### F-49 Sign out (desktop)
- Role: funder
- Pre: signed in via `/client/acme/login`, width >= 821 px
- Steps: 1. Click "Sign out" in the header.
- Expect: lands on `/client/acme/login` (branded), never `/login` or `/csr/login`.
- Writes data: no
- Server rule: no
- Source: FE/components/client/ClientPortalPage.jsx:1683-1691, 1711-1714; FE/components/client/ClientSignedOut.jsx:17; FE/components/client/ClientPortalPage.test.jsx:1097-1136

### F-50 Change password happy path
- Role: funder
- Pre: signed in
- Steps: 1. Click "Change password". 2. Dialog "Change Password": fill "Current password", "New password", "Confirm new password". 3. Click "Change".
- Expect: "Saving…" then green "Password changed."; fields cleared; dialog stays open until "Close"; this tab stays signed in (new tokens adopted); other devices are signed out at their next refresh; next sign-in needs the new password.
- Writes data: yes
- Server rule: yes (`POST /api/auth/change-password/` 200)
- Source: FE/components/client/ClientChangePasswordDialog.jsx:24-60; FE/services/api.js:369-387; BE/accounts/views.py:185-219

### F-51 Change password client-side validation
- Role: funder
- Pre: signed in
- Steps: 1. "Change" with fields empty. 2. New password `short`. 3. New and confirm differ.
- Expect: helper under "Confirm new password": "Fill in all fields" / "New password must be at least 8 characters" / "New passwords do not match"; no request.
- Writes data: no
- Server rule: no
- Source: FE/components/client/ClientChangePasswordDialog.jsx:25-27, 48-51; FE/components/client/ClientChangePasswordDialog.test.jsx:21

### F-52 Change password refused by the server
- Role: funder
- Pre: signed in
- Steps: 1. Wrong "Current password". 2. Correct current, new `password123` (common).
- Expect: 1: "Old password is incorrect". 2: "This password is too common." (no field key; D-08 fixed). HTTP 400.
- Writes data: no
- Server rule: yes
- Source: BE/accounts/views.py:197-201, 222; BE/accounts/serializers.py:101-121; FE/services/api.js:155-170

---

## C. Funder portal

### F-53 Portal header, title and tabs
- Role: funder
- Pre: grant with branding (logo, colour, name), some data
- Steps: 1. Sign in, land on `/client`.
- Expect: header: logo + funder name ("Delivered by India Khelo Football" and buttons "Change password", "Sign out" at >= 821 px); eyebrow "Programme report for <funder> · Updated <h:mm am/pm>"; h1 = grant name; tab title "<funder> · CSR Portal"; tabs "Overview", "Activities (<n> delivered · <n> upcoming)", "Athletes (<n>)", "Reports (<n>)", "Deliverables (<n>)", "Certificate"; Overview selected.
- Writes data: no
- Server rule: no
- Source: FE/components/client/ClientPortalPage.jsx:25-32, 653-660, 1562-1567, 1644-1661, 1696-1731

### F-54 Tabs keep their place in the hash and support keys
- Role: funder
- Pre: signed in
- Steps: 1. Click "Reports". 2. Reload. 3. Browser Back. 4. Focus a tab and press ArrowRight, ArrowLeft, Home, End.
- Expect: URL `/client#reports` and Reports stays selected after reload; Back returns to the previous tab; arrow keys move selection with wrap-around; unknown hash (e.g. `#foo`) opens Overview.
- Writes data: no
- Server rule: no
- Source: FE/components/client/ClientPortalPage.jsx:35-38, 647-651, 669-685; FE/components/client/ClientPortalPage.test.jsx:354-400

### F-55 Overview: grant statement
- Role: funder
- Pre: Active grant, amount 921000, 2 cities (Pune MH, Wardha MH), funds received date, running period
- Steps: 1. Open Overview.
- Expect: label "Grant", amount "₹9,21,000"; line "Funded by <funder>, delivered by India Khelo Football in Pune, Wardha."; facts "Period" ("1 Apr 2026 – 31 Mar 2027"), "Progress" ("Day N of M"), "Funds received" (date), "Status" pill "Active". One city -> "in Ludhiana, Punjab". No cities -> no "in ..." part. Grant whose end date has passed (or not started) -> "Duration" ("12 months") instead of Progress; this goes by the dates only, so a Closed grant still inside its dates keeps "Progress". No funds date -> no "Funds received". No start/end -> "Period" "Not set". Grant description is never shown.
- Writes data: no
- Server rule: yes (only the grant's own cities are serialised)
- Source: FE/components/client/ClientPortalPage.jsx:717-766; FE/components/client/clientReport.js:23-50; BE/csr/client_serializers.py:109-112; FE/components/client/ClientPortalPage.test.jsx:891-977

### F-56 Overview: "What has been delivered" with targets
- Role: funder
- Pre: visible deliverables: A target 300 done 318; B target 50 done 20; C target 10 done 0; D target 5 no result, status Pending
- Steps: 1. Open Overview.
- Expect: tiles: A "318", "Target 300", tag "Target met", bar full (never "exceeded"); B "20", "Target 50", "40% of target"; C "0", "Target 10", "Not started"; D listed apart: "Target 5" with tag "No result recorded yet". No sum across units.
- Writes data: no
- Server rule: no
- Source: FE/components/client/ClientPortalPage.jsx:40-53, 175-226, 768-797; FE/components/client/ClientPortalPage.test.jsx:249-262, 1182

### F-57 Overview: all missed targets marked Not Delivered
- Role: funder
- Pre: closed grant; every deliverable without a result has status "Not Delivered"
- Steps: 1. Open Overview.
- Expect: sub-heading "Not delivered" above the list; rows show "Target N" with no per-row tag; "No result recorded yet" not shown.
- Writes data: no
- Server rule: no
- Source: FE/components/client/ClientPortalPage.jsx:727-729, 787-793; FE/components/client/ClientPortalPage.test.jsx:1309

### F-58 Overview: no deliverables, four sentences
- Role: funder
- Pre: grant with no visible deliverables; vary closed/open and completed activities
- Steps: 1. Open Overview for each case.
- Expect: open + n activities: "<n> activities have taken place so far. The targets this grant commits to will be set out here, each against what has been delivered." ("1 activity has" for one); closed + n: "<n> activities took place under this grant."; closed + none: "This grant has closed. Nothing was recorded against it."; open + none: "Nothing has been recorded against this grant yet. Activities and delivery progress appear here as they happen."
- Writes data: no
- Server rule: no
- Source: FE/components/client/ClientPortalPage.jsx:770-779

### F-59 Overview: "Where and when"
- Role: funder
- Pre: completed activities in several months and places
- Steps: 1. Open Overview. 2. Click a month that has activities.
- Expect: section "Where and when"; months list (labelled "Activities by month") showing only months with activity ("<n> held") or still ahead ("Ahead"); places (labelled "Places reached"), most visited first, "1 activity · latest 8 Oct 2026" / "<n> activities · latest ..."; clicking a month opens the Activities tab filtered to that month. With no dated/placed delivered activity and no grant month still ahead the whole section is absent (a running grant still lists its months ahead). Planned activities are not counted.
- Writes data: no
- Server rule: no
- Source: FE/components/client/ClientPortalPage.jsx:719-722, 799-834; FE/components/client/ClientPortalPage.test.jsx:537-560, 585, 1521

### F-60 Overview: "From the field" photos
- Role: funder
- Pre: 8 completed visible activities with photos, one of them with 7 photos
- Steps: 1. Open Overview. 2. Click "See all 7 photos". 3. Back to Overview, click "All activities (...)".
- Expect: heading "From the field"; photos of at most the 6 latest activities with photos, max 4 photos each, grouped under month headings (oldest first), each group titled with the activity, "<date> · <n> photos"; no large photo on top; images alt "<title>, k of n". "See all 7 photos" opens the Activities tab with that card expanded. A photo that fails to load is left out.
- Writes data: no
- Server rule: yes (photos only of Completed + visible activities)
- Source: FE/components/client/ClientPortalPage.jsx:242-287, 836-872; BE/csr/activity_photos.py:60-66; FE/components/client/ClientPortalPage.test.jsx:594-635, 1353-1371

### F-61 Overview: "From the field" without photos
- Role: funder
- Pre: completed activities, none with photos
- Steps: 1. Open Overview.
- Expect: list of the 3 latest delivered activities, each "<title>" and "<type> · <place> · <date range>"; "All activities (...)" button only when there are more activities than shown.
- Writes data: no
- Server rule: no
- Source: FE/components/client/ClientPortalPage.jsx:873-894; FE/components/client/ClientPortalPage.test.jsx:562

### F-62 Overview: "Latest reports" and footer
- Role: funder
- Pre: 5 visible reports, two without a name (rows from before 12 Dec 2026: the API now refuses a nameless report, so the case writes them directly)
- Steps: 1. Open Overview. 2. Click "All 5 reports".
- Expect: heading "Latest reports" with 3 most recent (by printed document date, else upload date): name (title, else file name, else "Report"), "<type> · <document date>", "Open" button/link. "All 5 reports" opens Reports tab. Footer "Delivered by India Khelo Football" and "Prepared for <funder>".
- Writes data: no
- Server rule: no
- Source: FE/components/client/ClientPortalPage.jsx:724, 897-940; FE/components/client/clientReport.js:302-315

### F-63 Activities tab: only switched-on activities, grouped by status
- Role: funder
- Pre: grant with show-held-back OFF; activities: Completed visible (C1), Completed hidden (C2), Planned future visible (P1), Planned past-date visible (P2), Cancelled visible (X1)
- Steps: 1. Open "Activities".
- Expect: tab label "Activities (1 delivered · 1 upcoming)"; sections "Upcoming" (P1, pill "Planned") then "Delivered" (C1, no status pill); C2, P2, X1 absent. Summary line "<n> activity delivered, 1 upcoming · <month span> · <cities>".
- Writes data: no
- Server rule: yes (`GET /api/client/activities/` excludes hidden, Cancelled and date-passed Planned)
- Source: BE/csr/funder_scope.py:40-61; BE/csr/activity_dates.py:20-26; FE/components/client/ClientPortalPage.jsx:469-475, 1010-1015, 1043-1064; FE/components/client/ClientPortalPage.test.jsx:636-752

### F-64 Activities tab: grant switch "Show cancelled and overdue activities to the funder" ON
- Role: admin/CSR editor sets the switch; funder checks
- Pre: same data as F-63
- Steps: 1. Staff: edit grant, tick "Show cancelled and overdue activities to the funder", save. 2. Funder: reload Activities.
- Expect: sections in order "Upcoming", "Awaiting update" (P2, pill "Planned"), "Delivered", "Cancelled" (X1, pill "Cancelled"); label "Activities (1 delivered · 1 upcoming · 1 awaiting update · 1 cancelled)"; C2 still absent (activity switch wins); P2/X1 show no photos.
- Writes data: yes (step 1)
- Server rule: yes
- Source: FE/components/csr/CSRProjectFormPage.jsx:500-511; BE/csr/funder_scope.py:48-54; FE/components/client/clientFormat.js (formatActivityCount); BE/csr/test_funder_activity_rules.py:366-405

### F-65 Activities tab: empty
- Role: funder
- Pre: no visible activities; open grant, then closed grant
- Steps: 1. Open "Activities".
- Expect: open: "Nothing published yet. Trials, workshops and training sessions under this grant appear here, both those coming up and those delivered."; closed: "No activities were published under this grant."
- Writes data: no
- Server rule: no
- Source: FE/components/client/ClientPortalPage.jsx:1023-1031

### F-66 Activities tab: order, month picker, kind filter
- Role: funder
- Pre: activities over several months and two kinds
- Steps: 1. Click "Oldest first", reload. 2. Click a month button. 3. Click a kind. 4. Click "Show all months". 5. Pick a month + kind, have staff hide the only match, return to the tab after 30 s (the buttons alone cannot reach an empty combination: picking a month clears the kind, and only kinds in that month are offered), click "Show everything".
- Expect: order choice remembered across reload (default "Newest first"); month buttons "All<count>" and short month names with counts ("None" disabled, "<n> ongoing"); after picking a month: "<Month YYYY>", "<n> activities", "Show all months"; kind buttons "All kinds" + kinds (shown only when > 1 kind); empty combination "Nothing of this kind in <Month YYYY>." with "Show everything".
- Writes data: no (localStorage `tta_client_activity_order`)
- Server rule: no
- Source: FE/components/client/ClientPortalPage.jsx:296-302, 1022-1106; FE/components/client/ClientPortalPage.test.jsx:1421-1488

### F-67 Activity card content
- Role: funder
- Pre: completed activity spanning 3 months, with city, venue, type, long description with a URL
- Steps: 1. Open "Activities", read the card. 2. Click "Read more", then "Show less".
- Expect: date block (e.g. "Jan–Mar" over "2026"; "No date" when undated), type label, place "<city>, <venue>", "Runs 3 months", title, description clamped to 3 lines with "Read more"/"Show less", URL shown as "site/path" link opening in a new tab; month rail "<Month YYYY>" with "<n> activities" or "Ongoing" and a "Continuing" line for running work. No delivery mode and no partner anywhere.
- Writes data: no
- Server rule: yes (serializer has no partner / delivery-mode fields)
- Source: FE/components/client/ClientPortalPage.jsx:945-1008, 1110-1134; BE/csr/client_serializers.py:114-143

### F-68 Activity photos on the card
- Role: funder
- Pre: completed activity with 3 photos; another with 8 photos; a Planned visible activity with photos
- Steps: 1. Open "Activities". 2. On the 8-photo card click "See all 8 photos", then "Show fewer photos".
- Expect: "Loading photos…" then 3 photos (no "See all"); 8-photo card shows 4, then all 8, then 4; images alt "<title>, k of n", each opens full size in a new tab. Planned activity: no photos, no photo request.
- Writes data: no
- Server rule: yes (photo list empty and photo URL 404 for non-Completed)
- Source: FE/components/client/ClientPortalPage.jsx:351-384, 949, 992-1004; BE/csr/funder_scope.py:55-57; BE/csr/client_views.py:118-128; FE/components/client/ClientPortalPage.test.jsx:1227-1257

### F-69 Athletes tab
- Role: funder
- Pre: 30 athletes: 5 Shortlisted, 2 Scholarship Awarded, 1 National Finals, rest Participated; categories U17/U19
- Steps: 1. Open "Athletes". 2. Click "All (30)". 3. Click "Show 5 more". 4. Search "u17". 5. Search "zzz".
- Expect: heading "Athletes Scouted (30)", summary "30 athletes · 5 shortlisted · U17 n · U19 n"; search placeholder "Search by name, position, category, status…"; pills (only those with someone): "Shortlisted (5)" selected by default, "All (30)", "Participated (22)", "Scholarship Awarded (2)", "National Finals (1)", "U17 (n)", "U19 (n)"; table "Athlete Name", "Position", "Category", "Status" (missing values "—"); 25 rows then "Show 5 more"; no-match "No athletes match your search or filter.". No date of birth, phone, city or photo.
- Writes data: no
- Server rule: yes (serializer: id, fullName, category, position, status only)
- Source: FE/components/client/ClientPortalPage.jsx:1141-1297; BE/csr/client_serializers.py:285-294; FE/components/client/ClientPortalPage.test.jsx:978-1096

### F-70 Athletes tab empty
- Role: funder
- Pre: no athletes; open then closed grant
- Steps: 1. Open "Athletes".
- Expect: subtitle "Players scouted under <grant>"; open: "No athletes recorded yet. Players scouted during trials and talent hunts will be profiled here."; closed: "No athletes were scouted or registered under this grant."; with nobody shortlisted the default filter is "All".
- Writes data: no
- Server rule: no
- Source: FE/components/client/ClientPortalPage.jsx:1158, 1204-1240

### F-71 Reports tab: only reports shown to funder
- Role: funder
- Pre: report R1 "Show to funder" on with an uploaded file; R2 on with only a link; R3 on with neither (a row from before 12 Dec 2026: the API now refuses one, so the case writes it directly); R4 off
- Steps: 1. Open "Reports". 2. Click "Open" on R1. 3. Click "Open" on R2.
- Expect: R1, R2, R3 listed (R4 absent; label "Reports (3)"); each "<name>" and "<type> · <document date>"; R1 "Open" -> "Opening…" then the file opens; R2 opens the link in a new tab; R3 "File not attached yet".
- Writes data: no
- Server rule: yes (`report_queryset` visible_to_client)
- Source: FE/components/csr/CSRReportFormPage.jsx:405-418; BE/csr/funder_scope.py:64-69; FE/components/client/ClientPortalPage.jsx:1299-1373

### F-72 Report file that fails
- Role: funder
- Pre: R1 with file; make the file request fail
- Steps: 1. Click "Open" on R1.
- Expect: row shows "The file could not be opened. Please try again."
- Writes data: no
- Server rule: no
- Source: FE/components/client/ClientPortalPage.jsx:1299-1310, 1363-1365; FE/components/client/ClientPortalPage.test.jsx:342

### F-73 Reports tab empty
- Role: funder
- Pre: no visible reports
- Steps: 1. Open "Reports".
- Expect: open grant: "No reports released yet. The India Khelo Football team publishes a report for an activity once it is written; you will see it here as soon as it is released."; closed: "No reports were released under this grant."
- Writes data: no
- Server rule: no
- Source: FE/components/client/ClientPortalPage.jsx:1312-1318

### F-74 Deliverables tab: only "Visible to funder"
- Role: funder (staff sets switch)
- Pre: contract deliverables D1 "Visible to funder" on (due Oct 2026, 3 of 10, In Progress), D2 off, D3 on with no due date and no result (Pending), D4 Not Delivered
- Steps: 1. Open "Deliverables".
- Expect: label "Deliverables (3)"; groups "Due October 2026" and "No due date"; D1 row "<title>", "Due 8 Oct 2026", "3 of 10", pill "In Progress", progress bar 30%; D3 "No result recorded yet" + pill "Pending"; D4 only pill "Not Delivered" (no "Not delivered" line); D2 absent. No contract fields.
- Writes data: no
- Server rule: yes (`deliverable_queryset` visible_to_client; serializer id/title/status/targetCount/completedCount/dueDate)
- Source: FE/components/csr/CSRDeliverableModal.jsx:119-130; BE/csr/funder_scope.py:72-76; BE/csr/client_serializers.py:174-213; FE/components/client/ClientPortalPage.jsx:131-170, 1375-1394

### F-75 Hidden deliverable refused by direct link
- Role: funder
- Pre: D2 hidden (F-74)
- Steps: 1. `GET /api/client/deliverables/<D2>/` with the funder token.
- Expect: `404 {"detail": "Not found."}`; the list never carries a visibility flag.
- Writes data: no
- Server rule: yes
- Source: BE/csr/client_views.py:152-165; BE/csr/test_deliverable_visibility.py:52-66

### F-76 Deliverables tab empty
- Role: funder
- Pre: no visible deliverables
- Steps: 1. Open "Deliverables".
- Expect: open: "No deliverables recorded yet. What this grant promises, and how much of it has been delivered, will be tracked here."; closed: "No deliverables were recorded under this grant."
- Writes data: no
- Server rule: no
- Source: FE/components/client/ClientPortalPage.jsx:1375-1381

### F-77 Certificate before the grant is Closed
- Role: funder
- Pre: Active grant ending 31 Mar 2027
- Steps: 1. Open "Certificate".
- Expect: "Your utilisation certificate is issued when this grant closes, on 31 Mar 2027. Until then expenses are still being allocated against your contribution, so the figures would keep changing after you filed them. The grant is currently Active."; no "Download PDF".
- Writes data: no
- Server rule: yes (`GET /api/client/certificate/` 200 `{available:false, reason:"not_closed", projectStatus, endDate}`)
- Source: BE/csr/funder_scope.py:93-111; FE/components/client/ClientPortalPage.jsx:1429-1453

### F-78 Certificate after the grant is Closed
- Role: staff closes grant; funder reads
- Pre: grant with agreed budget heads and tagged expenses; staff sets status Closed
- Steps: 1. Funder opens "Certificate". 2. Click "Download PDF".
- Expect: section "Agreed budget", "As set out when the grant was agreed.", heads with amounts and "Total"; then "Utilisation Certificate", "Version 1 · figures fixed on <date>"; facts "Certificate type" (only if set), "Contribution", "Total utilised", "Period" ("<start> – <end>" or "Inception to date"); sub-heading "Spent" (only when there are lines AND an agreed budget); one shared date shown once as "Spent up to <date>", otherwise a date per line; each line "<note or Expense>" and amount; no lines -> "No expenses are recorded against this grant."; PDF downloads. Never shows payment source, payment status or vendor.
- Writes data: yes (closing the grant)
- Server rule: yes (frozen snapshot only; allowlist date/note/amount)
- Source: FE/components/client/ClientPortalPage.jsx:1396-1529; BE/csr/client_serializers.py:215-282; FE/components/client/ClientPortalPage.test.jsx:402-472

### F-79 Certificate load failure
- Role: funder
- Pre: certificate request fails (non-404)
- Steps: 1. Open "Certificate". 2. Click "Try again".
- Expect: "The certificate could not be loaded just now. This is usually brief." with "Try again"; the rest of the portal stays usable; retry re-fetches only the certificate.
- Writes data: no
- Server rule: no
- Source: FE/components/client/ClientPortalPage.jsx:1433-1447, 601-615

### F-80 Portal load failure and retry
- Role: funder
- Pre: API down / 500
- Steps: 1. Open `/client`. 2. Click "Retry".
- Expect: "We couldn’t load your grant just now." "This is usually brief. Try again in a moment." and "Retry"; no raw error text.
- Writes data: no
- Server rule: no
- Source: FE/components/client/ClientPortalPage.jsx:1543-1554

### F-81 No grant linked / own grant deleted
- Role: funder
- Pre: funder whose own grant was soft-deleted (or a CSR_CLIENT without a link)
- Steps: 1. Sign in, open `/client`.
- Expect: "No grant is linked to your account yet." and "Ask your India Khelo Football programme contact to link it."
- Writes data: no
- Server rule: yes (no link: 403 `code: no_project`; deleted own grant: empty project list and nothing openable)
- Source: FE/components/client/ClientPortalPage.jsx:74-79, 1555-1560; BE/csr/client_permissions.py:17-24, 61-75

### F-82 Refocus refresh
- Role: funder
- Pre: portal open; staff changes data
- Steps: 1. Switch away from the tab for more than 30 s, change a status/amount in staff, return.
- Expect: no spinner; the page updates in place and stays on the chosen year; returning within 30 s does nothing; a failed quiet re-check leaves the page as it was.
- Writes data: no
- Server rule: no
- Source: FE/components/client/ClientPortalPage.jsx:617-645; FE/components/client/ClientPortalPage.test.jsx:783-835, 1137

### F-83 Other years: switching in the portal
- Role: funder
- Pre: login on 2026-27 grant with 2025-26 grant ticked in "Other years"
- Steps: 1. Open `/client`. 2. Click the "FY 2025-26" pill. 3. Click "FY 2026-27".
- Expect: pills "FY 2026-27" (selected) and "FY 2025-26"; switching reloads all data for that grant (h1, tabs, counts, certificate) and resets athlete search/filter; header branding is the earlier year's own active branding, else the login's own grant's look. With more than 3 years a "Past Years ▾" menu lists "FY yyyy-yy (n project(s))". Two grants in one FY show chips "<season>: <name>".
- Writes data: no
- Server rule: yes (`?project_id=` accepted only for accessible grants)
- Source: FE/components/client/ClientPortalPage.jsx:511-555, 696-716, 1569-1642; BE/csr/client_views.py:205-217; FE/components/client/ClientPortalPage.test.jsx:1043

### F-84 Own grant with nothing yet opens on the latest earlier year
- Role: funder
- Pre: own grant has no visible activities, athletes or deliverables; one earlier year ticked
- Steps: 1. Sign in.
- Expect: the portal opens directly on the earlier year (h1 = earlier grant); with something delivered on the own grant it stays on the own grant.
- Writes data: no
- Server rule: no
- Source: FE/components/client/ClientPortalPage.jsx:578-585; FE/components/client/ClientPortalPage.test.jsx:1159-1181

### F-85 Year taken away while the portal is open
- Role: admin + funder
- Pre: funder viewing earlier year B
- Steps: 1. Admin unticks B in "Other years". 2. Funder refocuses the tab (> 30 s) or switches tabs.
- Expect: server answers 404 for B; the portal falls back to the login's own grant without the failure panel.
- Writes data: yes (step 1)
- Server rule: yes (404 `{"detail": "Not found."}`)
- Source: FE/components/client/ClientPortalPage.jsx:81-84, 500-508; FE/components/client/ClientPortalPage.test.jsx:1540-1600

---

## D. Isolation and security

### F-86 `?project_id=` for another funder's grant is refused
- Role: funder
- Pre: funder L (grant A); grant Z of another funder
- Steps: 1. With L's token call each of `/api/client/activities/`, `/reports/`, `/deliverables/`, `/athletes/`, `/certificate/`, `/my-branding/` with `?project_id=<Z>`. 2. Repeat with `?project_id=abc` and with a non-existent id. 3. Call `/api/client/project/?project_id=<Z>`.
- Expect: 1-2: `404 {"detail": "Not found."}` everywhere (same for missing and non-numeric). 3: 200 with only L's accessible grants (param ignored), Z absent.
- Writes data: no
- Server rule: yes
- Source: BE/csr/client_views.py:51-68, 89-104; BE/csr/test_funder_grant_refusal.py:82-125

### F-87 Address-bar `?project_id=` on the portal does nothing
- Role: funder
- Pre: grant Z of another funder
- Steps: 1. Open `/client?project_id=<Z>`.
- Expect: the portal shows L's own grant; no request for Z is made (the page never reads a query parameter).
- Writes data: no
- Server rule: no
- Source: FE/components/client/ClientPortalPage.jsx:423-599

### F-88 Direct ids of hidden or foreign rows
- Role: funder
- Pre: hidden activity, hidden report, report of grant Z, Planned visible activity with a photo, Completed hidden activity with a photo
- Steps: 1. `GET /api/client/activities/<hidden>/`. 2. `GET /api/client/reports/<hidden>/file/`. 3. `GET /api/client/reports/<Z report>/file/`. 4. `GET /api/client/activities/<planned>/photos/<pid>/`. 5. `GET /api/client/activities/<hidden completed>/photos/<pid>/`.
- Expect: every call `404 {"detail": "Not found."}`.
- Writes data: no
- Server rule: yes
- Source: BE/csr/client_views.py:76-82, 107-149; BE/csr/test_funder_activity_rules.py:210-217

### F-89 Funder cannot open staff screens
- Role: funder
- Pre: signed-in funder
- Steps: 1. Open `/csr`, `/csr/projects`, `/csr/<A>`, `/csr/clients`, `/dashboard`, `/trials`, `/admin`. 2. Open `/csr/<A>/funder-preview`. 3. Open `/`. 4. Sign in as the funder at staff `/login` or `/csr/login`.
- Expect: 1: each lands on `/client` (no staff sidebar flashes). 2: `/unauthorized` "Access Denied" (its "Dashboard" button goes to `/` -> `/client`). 3: `/client`. 4: lands on `/client`.
- Writes data: no
- Server rule: no (route guards)
- Source: FE/components/layout/DashboardLayout.jsx:166-168; FE/auth/GrantedRoute.jsx:56-59; FE/App.js:89-97; FE/components/csr/CSRLogin.jsx:136-149

### F-90 Funder token refused by staff endpoints
- Role: funder
- Pre: funder token
- Steps: 1. `GET /api/csr/projects/`. 2. `GET /api/csr/projects/<A>/funder-view/` (own grant). 3. `GET /api/csr/activities/`. 4. `GET /api/csr/clients/`. 5. `GET /api/csr/branding/`. 6. `GET /api/trials/`.
- Expect: 1, 2, 3, 6: `403 {"detail": "You do not have permission to perform this action on this module."}`; 4, 5: `403 {"detail": "Admins only."}`.
- Writes data: no
- Server rule: yes
- Source: BE/permissions/enforcement.py:57-66; BE/csr/views.py:43-49, 803-806; BE/csr/test_funder_activity_rules.py:317

### F-91 Staff token refused by funder endpoints
- Role: admin / CSR editor
- Pre: staff token
- Steps: 1. `GET /api/client/project/`. 2. `GET /api/client/certificate/`.
- Expect: `403 {"detail": "CSR client access required."}`.
- Writes data: no
- Server rule: yes
- Source: BE/csr/client_permissions.py:10-16

### F-92 Funder API is read-only
- Role: funder
- Pre: funder token
- Steps: 1. `POST /api/client/activities/` `{}`. 2. `DELETE /api/client/reports/<id>/`.
- Expect: `405` (ReadOnlyModelViewSet).
- Writes data: no
- Server rule: yes
- Source: BE/csr/client_views.py:85-87

### F-93 Public branding endpoint leaks nothing internal
- Role: anonymous
- Pre: active branding
- Steps: 1. `GET /api/client/branding/<slug>/` without a token.
- Expect: only `slug`, `displayName`, `logoUrl`, `loginImageUrl`, `primaryColor`, `secondaryColor`, `logoVersion`, `loginImageVersion`; no project id, no is_active; a stored non-`#RRGGBB` colour is sent blank; a hostile URL scheme is blanked.
- Writes data: no
- Server rule: yes
- Source: BE/csr/client_serializers.py:22-70

### F-94 Other-funder grant reachable only through a legacy link
- Role: funder
- Pre: login L (funder X) with a legacy link to grant D (funder Y) still ticked
- Steps: 1. Sign in as L, open the year switcher.
- Expect: D IS listed and opens (server accepts any linked id); after an admin unticks D (F-24) D disappears and `?project_id=<D>` returns 404.
- Writes data: no
- Server rule: yes
- Source: BE/csr/client_permissions.py:61-75; BE/csr/views.py:967-976

---

## E. Staff "Preview as funder"

### F-95 Preview opens for any CSR viewer
- Role: CSR viewer (also editor, admin)
- Pre: grant G with data
- Steps: 1. `/csr/<G>`, click "Preview as funder".
- Expect: `/csr/<G>/funder-preview` in the portal's own shell (no CSR sidebar); panel "Preview — this is what the funder of <G> sees" with button "Back"; no "Change password", "Sign out" or "Account menu"; exactly one request `GET /api/csr/projects/<G>/funder-view/`, no `/api/client/` calls. Works even when G has no funder login.
- Writes data: no
- Server rule: yes (csr view grant)
- Source: FE/components/csr/CSRProjectDetailPage.jsx:873-878; FE/components/client/FunderPreviewPage.jsx:15-49; FE/components/client/ClientPortalPage.jsx:1709-1746; FE/components/client/FunderPreviewPage.test.jsx:68-98

### F-96 Preview matches the funder's own view
- Role: CSR viewer + funder
- Pre: grant G with hidden/visible activities, reports, deliverables, show-held-back on and off, Closed and Active
- Steps: 1. Compare every tab of the preview with the funder's portal on G (own grant).
- Expect: same lists, counts, labels, certificate state and branding (server builds both from `funder_scope`). Known differences: preview has no FY year switcher and never auto-opens an earlier year (see defect D-05; the server half is done, F-108, the page half is in progress).
- Writes data: no
- Server rule: yes
- Source: BE/csr/funder_scope.py:114-127; BE/csr/test_funder_activity_rules.py:289-335, 405; BE/csr/test_deliverable_visibility.py:68

### F-97 Preview photos and report files use staff endpoints
- Role: CSR viewer
- Pre: completed visible activity with photos; visible report with file
- Steps: 1. Preview, Overview photos. 2. Reports tab "Open".
- Expect: photos from `/api/csr/activities/<id>/photos/<pid>/`; file from `/api/csr/reports/<id>/file/`.
- Writes data: no
- Server rule: yes
- Source: FE/components/client/FunderPreviewPage.jsx:37-38; FE/components/client/FunderPreviewPage.test.jsx:99-124

### F-98 Preview Back and failure
- Role: CSR viewer
- Pre: preview open; then make funder-view fail
- Steps: 1. Click "Back". 2. Reopen with the API failing.
- Expect: 1: returns to `/csr/<G>`. 2: banner and "Back" still shown above "We couldn’t load your grant just now." with "Retry".
- Writes data: no
- Server rule: no
- Source: FE/components/client/FunderPreviewPage.jsx:46; FE/components/client/FunderPreviewPage.test.jsx:80, 133

### F-99 Preview refused without the csr grant
- Role: TTA-only staff (no csr grant), unauthenticated
- Pre: none
- Steps: 1. Open `/csr/<G>/funder-preview`. 2. `GET /api/csr/projects/<G>/funder-view/` with that token / with none. 3. Non-existent grant id.
- Expect: 1: `/unauthorized`. 2: 403 "You do not have permission to perform this action on this module." / 401. 3: 404.
- Writes data: no
- Server rule: yes
- Source: FE/App.js:378-382; BE/csr/test_funder_activity_rules.py:322-334

---

## F. Mobile (390 px)

### F-100 Login page at 390 px
- Role: funder
- Pre: branding with logo
- Steps: 1. Set viewport 390 x 844. 2. Open `/client/<slug>/login`.
- Expect: no hero panel (shown only from 1200 px); logo and funder name side by side in one row above "Sign in"; the name is never hidden.
- Writes data: no
- Server rule: no
- Source: FE/components/client/ClientLogin.jsx:253-254, 367-383; FE/components/client/ClientLogin.test.jsx:261-287

### F-101 Portal header at 390 px
- Role: funder
- Pre: branding with logo and a long funder name
- Steps: 1. 390 px viewport, open `/client`. 2. Tap "Account menu". 3. Tap "Change password", close; reopen the menu, tap "Sign out".
- Expect: logo and name in one row (long name ends with an ellipsis, never 0 px wide); "Change password"/"Sign out" buttons and "Delivered by India Khelo Football" hidden from the bar; hamburger "Account menu" with items "Change password" and "Sign out" that work as on desktop.
- Writes data: no
- Server rule: no
- Source: FE/styles/clientPortal.css:60-85, 413-419; FE/components/client/ClientPortalPage.jsx:1715-1728

### F-102 Tab row scrolls on its own at 390 px
- Role: funder
- Pre: signed in
- Steps: 1. 390 px viewport. 2. Swipe the tab row; select "Certificate".
- Expect: only the tab row scrolls horizontally; the page never scrolls sideways; the selected tab scrolls into view.
- Writes data: no
- Server rule: no
- Source: FE/styles/clientPortal.css:219-235; FE/components/client/ClientPortalPage.jsx:662-664

### F-103 Athletes table at 390 px
- Role: funder
- Pre: athletes with position, category, status
- Steps: 1. 390 px viewport, open "Athletes".
- Expect: column headings hidden visually (still read by screen readers); each athlete's name on its own line with position, category and Status as badges beneath; Status is never cut off.
- Writes data: no
- Server rule: no
- Source: FE/styles/clientPortal.css:603-614

---

## G. Fixes and rulings of 12 Dec 2026

### F-104 A grant's second branding is refused
- Role: admin
- Pre: grant G with no login and no branding
- Steps: 1. `/csr/<G>` tab "Funder": onboard a funder (F-13 steps), click "Done". 2. Read "Portal branding" below. 3. `/csr/branding`: click "New", open "Project". 4. API: POST `/api/csr/branding/` `{projectId: G, slug: <new>}`.
- Expect: 2: the section reloads with G's new row (`/client/<slug>/login`); no "No branding for this grant yet" and no "New". 3: G is not offered. 4: 400 `projectId: This grant already has portal branding.` (no 500).
- Writes data: yes
- Server rule: yes, `CSRClientBrandingSerializer.validate`; one branding per grant
- Source: FE/components/csr/CSRGrantFunderTab.jsx; FE/components/csr/CSRBrandingPage.jsx (project options); BE/csr/serializers.py (CSRClientBrandingSerializer.validate)

### F-105 A one-day activity on the Overview shows its day
- Role: funder
- Pre: grant G with one completed visible activity with only a start date, 5 Aug 2026 (no end date)
- Steps: 1. Open Overview, "From the field".
- Expect: the item reads "<type> · Jaipur, Sawai Mansingh Stadium · 5 Aug 2026": the single day, as the Activities card draws it; no "From" and no range.
- Writes data: no
- Server rule: no
- Source: FE/components/client/ClientPortalPage.jsx:880-886

### F-106 The "General" year pill comes last
- Role: funder
- Pre: login on grant FY 2026-27, with other years: a grant FY 2025-26 and a grant with no financial year and no start date ("General")
- Steps: 1. Sign in; read the "Financial Year" pills.
- Expect: pills exactly "FY 2026-27", "FY 2025-26", "General", in that order (which one is selected follows the D-027 earlier-year rule: the own grant here has nothing yet, so the portal opens FY 2025-26). "General" never takes a slot ahead of a dated year (D-10 fixed).
- Writes data: no
- Server rule: no
- Source: FE/components/client/ClientPortalPage.jsx:56-68, 704-715

### F-107 The grant's internal description is not sent to the funder
- Role: funder (API); CSR viewer (API)
- Pre: grant G with description "E2E internal note", onboarded
- Steps: 1. `GET /api/client/project/` as the funder. 2. `GET /api/csr/projects/<G>/funder-view/` as a CSR viewer.
- Expect: no `description` key on any grant in 1, nor on `project` or any of `projects` in 2; the text "E2E internal note" appears in neither answer.
- Writes data: no
- Server rule: yes, `ClientProjectSerializer` fields
- Source: BE/csr/client_serializers.py:73-92

### F-108 Preview's funder-view carries the login's year list
- Role: CSR viewer (API)
- Pre: grant G with a funder login that also opens grant P (other years); grant Z of the same funder not on the list
- Steps: 1. `GET /api/csr/projects/<G>/funder-view/`. 2. The same with `?project_id=<P>`. 3. With `?project_id=<Z>`. 4. On a grant with no login.
- Expect: 1: `projects` lists G first, then P (what `/api/client/project/` gives that login); `project` is G. 2: `project` is P. 3: 404. 4: `projects` is that grant alone.
- Writes data: no
- Server rule: yes, `funder_view` / `preview_projects`
- Source: BE/csr/funder_scope.py:59-70, 146-171

### F-109 A Planned activity with only a past `date` is held back
- Role: funder (API); super admin (API)
- Pre: grant G with show-held-back OFF; activity P3 Planned, visible, `date` 10 days ago, no start or end date (a point-in-time row as older data and the API hold it)
- Steps: 1. `GET /api/client/activities/` as G's funder. 2. Staff turn "Show cancelled and overdue activities to the funder" on; read again.
- Expect: 1: P3 absent (date passed, as for one with a start date). 2: P3 listed with `datePassed` true.
- Writes data: yes (2)
- Server rule: yes, `date_passed_q` falls back to `date` when start and end are empty
- Source: BE/csr/activity_dates.py:8-26; BE/csr/funder_scope.py (activity_queryset)

---

## Notes where the briefing and the code differ (not defects; test what the code does)

- Activities are NOT limited to Completed. The funder list includes every activity with "Visible to funder" on except Cancelled and Planned-with-date-passed (those two appear only with the grant switch on). Planned future activities show under "Upcoming". Only photos are limited to Completed + visible. BE/csr/funder_scope.py:40-61, BE/csr/activity_photos.py:60-66.
- Photo rule in code: no "one photo plus 3 small" layout exists. Activity cards show up to 4 equal photos with "See all N photos"; the Overview shows up to 4 photos for each of the latest 6 activities with photos, grouped by month; the large top photo was removed on 27 Oct (test asserts "no large photo on top"). FE/components/client/ClientPortalPage.jsx:242-250, 994-1003; FE/components/client/ClientPortalPage.test.jsx:592-613. Storage cap is 8 photos per activity (BE/csr/activity_photos.py:15).
- Reports use the label "Show to funder" on the staff form, deliverables "Visible to funder", activities "Visible to funder".

## Suspected defects

Fixed on 12 Dec 2026 (FE `csr/e2e-fixes-1212`, BE `csr/e2e-fixes-1212-be`); the cases now expect the fix. Each line keeps the original finding after "Was:".

- D-01 FIXED: every sign-in writes `last_login`, so the slug lock engages; F-32. Was: Slug lock never engages. `funder_has_signed_in` checks `user.last_login`, but the app's `LoginView` authenticates and issues tokens without ever setting `last_login` (`UPDATE_LAST_LOGIN` only applies to SimpleJWT's TokenObtainPairView, which is not routed). The slug stays editable after funders have used it, stranding invitation links. Evidence: BE/csr/serializers.py:1491-1535; BE/accounts/views.py:89-105; BE/accounts/urls.py:16-20; the only setter is a test, BE/csr/test_brand_images.py:144-145.
- D-02 FIXED: the reset dialog no longer claims open sessions end: "They sign in with this one from now on."; F-16. Was: "Reset password" and "Change password" claim open sessions end, but only refresh tokens are blacklisted; the access token stays valid for up to 24 h, so an open portal tab keeps working. Evidence: FE/components/csr/CSRClientsPage.jsx:118-119; BE/csr/views.py:1034-1037; BE/accounts/token_utils.py:7-19; BE/backend/settings.py:183. (Revoke does end it, because JWT auth rejects an inactive user.)
- D-04 FIXED: the Funder tab reloads "Portal branding" after onboarding, the Branding page offers only grants without branding, and the server answers 400 "This grant already has portal branding."; F-104. Was: Onboarding from a grant's Funder tab creates the branding row server-side, but the "Portal branding" section below is not reloaded; it still says "No branding for this grant yet" and offers "New". Saving that "New" targets a grant that already has a OneToOne branding row; `projectId` is a declared field with no unique validator, so the likely result is an unhandled IntegrityError (500 / non-JSON error) rather than a field message. Evidence: FE/components/csr/CSRClientsPage.jsx:354-362; FE/components/csr/CSRGrantFunderTab.jsx:12-17; BE/csr/views.py:849-853; BE/csr/models.py:801-803; BE/csr/serializers.py:1498. The same 500 applies to "New" on the Branding page for a grant that already has branding (the Project list is not filtered).
- D-06 FIXED: the grant description is no longer sent; F-107. Was: The grant's internal `description` (described in code as "the operator's note") is sent to the funder by `/api/client/project/` and by funder-view, even though the portal deliberately does not render it; it is readable in the browser's network tab. Evidence: BE/csr/client_serializers.py:91; FE/components/client/ClientPortalPage.jsx:737-741; FE/components/client/ClientPortalPage.test.jsx:951.
- D-07 KEPT, NOT A DEFECT TO FIX (12 Dec): the refocus call is what signs out a revoked funder (F-18: a revoked funder's next refocus gets 401 and is sent to their door); removing it broke Revoke, so the change was reverted. Was: Funder sessions call the internal `GET /api/permissions/me/` on every tab refocus, although the login path deliberately skips it for external roles ("keeps the internal permissions endpoint out of the funder's JS bundle"). Evidence: FE/auth/AuthContext.jsx:87-96 vs 136-145.
- D-08 FIXED: the dialog shows the message without the field key; F-52. Was: Server password-rule errors in the funder's Change Password dialog show the raw field key, e.g. "new_password: This password is too common.", because api.js prefixes the first array field. Evidence: FE/services/api.js:155-164; BE/accounts/serializers.py:101-105.
- D-10 FIXED: "General" sorts last; F-106. Was: FY pills sort by plain string descending, so a grant with no financial year and no start date ("General") sorts before every "FY yyyy-yy" pill and can take one of the three visible slots. Evidence: FE/components/client/ClientPortalPage.jsx:56-68, 704-713.
- D-11 FIXED: sign-out keeps the door signed in through, else the login's own grant's, never the year on screen. Was: Sign-out stores `brand.slug` of whatever year is on screen. If the funder signs out while viewing an earlier year that has its own active branding, the remembered door becomes that other grant's slug (later expiry/sign-out lands on that grant's branded login). Evidence: FE/components/client/ClientPortalPage.jsx:1683-1691; BE/csr/client_views.py:212-217.
- D-12 FIXED: the pickers read every page. Was: Onboard and Other-years pickers read `GET /api/csr/projects/` once without paging; the endpoint pages at 100, so beyond 100 grants some grants are not offered and "Other years" may misjudge `own` (no funderId -> "There are no other grants of this funder."). Evidence: FE/components/csr/CSRClientsPage.jsx:281-283, 152-157; BE/csr/views.py:122-131.
- D-13 FIXED: the backend docstring now matches the dialog. Was: Reset-password dialog tells the funder they can "change it with Change password on their portal", while the backend docstring says "the funder changes it from Profile after signing in" (portal has no Profile). Text-only inconsistency in the docstring, UI is correct. Evidence: BE/csr/views.py:997-999; FE/components/csr/CSRClientsPage.jsx:125.

Still open:

- D-03 Revoked funder sees "Invalid email or password", not "Account is disabled": `EmailBackend` returns None for inactive users (`user_can_authenticate`), so the 403 branch is unreachable. Evidence: BE/accounts/backends.py:20; BE/accounts/views.py:91-115.
- D-05 Preview does not match the funder for multi-year logins: `previewSource.data` returns no `projects`, so the preview never shows the FY year switcher and never applies the "nothing yet -> open the earlier year" rule that the funder's own portal applies. Evidence: FE/components/client/FunderPreviewPage.jsx:27-36; FE/components/client/ClientPortalPage.jsx:483-486, 578-585, 1570. Server half done 12 Dec 2026: funder-view now returns `projects` and takes `?project_id=` (F-108); the page does not use them yet.
- D-09 A grant with status Closed but no frozen snapshot (e.g. set Closed outside the transition) shows "Your utilisation certificate is issued when this grant closes ... The grant is currently Closed." Evidence: BE/csr/funder_scope.py:99-106; FE/components/client/ClientPortalPage.jsx:1448-1452.
