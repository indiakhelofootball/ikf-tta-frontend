# CSR grants: test-case inventory (as the code behaves today)

Code read: frontend `D:/tta-vendor-dup-fe/src`, backend `D:/tta-csr-integ-be/backend` (`csr/`, `trials/`, `permissions/`).
All quoted UI text is copied from the source. Paths in **Source** are relative to those two roots (`FE:` / `BE:`). Line ranges point at the region; search the file for the quoted string to land on the exact line.

## How errors reach the screen (read once)

- `apiService.request` (FE: services/api.js:152-170) turns a non-2xx JSON reply into `Error(message)` where message is `data.message || data.detail`, else `"<firstFieldKey>: <first message>"` for DRF field errors (e.g. `cityIds: Pick the cities this grant funds.`). Expect that raw camelCase prefix wherever a page shows `err.message`.
- The grant form only maps server errors on `status`, `financialYear`, `funderId` onto their fields (FE: components/csr/CSRProjectFormPage.jsx:26, 281-291); every other server refusal appears as one red line above Save.
- Default permission refusal text from the server: `You do not have permission to perform this action on this module.` (BE: permissions/enforcement.py:58), HTTP 403.

## Roles used below

| Name in cases | How to set it up |
|---|---|
| super admin | role `SUPER_ADMIN` (bypasses every grant, FE GrantedRoute.jsx:23, BE enforcement.py:68) |
| admin | role `ADMIN` with `csr` can_view + can_edit (an ADMIN always has csr view from its role, D-046; edit is still a grant) |
| ADMIN without a csr row | role `ADMIN`, no `csr` grant row: csr view from the role, no edit (D-046) |
| CSR editor | role `CSR_OPS` with `csr` can_view + can_edit. Since D-045 this is also who tags, untags and issues the certificate: CSR has one kind of user |
| CSR viewer | role `CSR_OPS` with `csr` can_view only |
| leftover-certificate user | role `CSR_OPS` holding only a stored `csr_certificate` row. That permission left the registry (D-045) and gates nothing, so this is a user with no CSR grant |
| funder | role `CSR_CLIENT` (external) |
| trials editor | `trials` can_view + can_edit (TTA side, section H) |

## Shared fixtures (create once on the local copy)

- FUND-A: Admin > CSR > Funder Organisations entry "Acme Foundation" (ConfigOption `csr_funder`). FUND-B "Bharat Trust".
- TTA project name "IKF Trials" (ConfigOption `project_name`), season "Season 6" in the Admin season list.
- Trial T1: trial_type "IKF Trials", season "Season 6", cities C1 "Jaipur, Rajasthan" and C2 "Kota, Rajasthan". Trial T2: same project and season, city C3 "Ajmer, Rajasthan" (gives two trials, so the picker shows trial codes).
- Trial T9: trial_type "IKF Trials", season "Season 5", city C9 "Udaipur, Rajasthan" (a city of another season).
- Grant GA: Active, funder FUND-A, name "Khelo Girls 2026", sanctioned 1000000, start 2026-04-01, end 2027-03-31, TTA project "IKF Trials", season "Season 6", city C1.
- Grant GB: Active, funder FUND-B, name "Unlinked Grant", sanctioned 500000, no TTA link, no dates.
- Grant GC: GA's twin that has one manual expense of 5000 dated 2026-05-01 and was then edited to Closed (certificate Frozen v1).
- CSR person "Ravi Kumar" on CSR > Contacts (active), with designation "Programme Lead" and an email.
- A TTA PaymentRequest PR1 at status "Payment Done" and PR2 at "Draft", neither tagged.

## Routes in this area

| Route | Guard (FE) | Component |
|---|---|---|
| `/csr` | `GrantedRoute module="csr"` (view) | CSRDashboard (FE App.js:212-216) |
| `/csr/projects` | csr view | CSRProjectManagementPage (App.js:217-221) |
| `/csr/projects/new` | csr edit; view-only gets CSRNoEditAccess | CSRProjectFormPage (App.js:226-230) |
| `/csr/projects/:id/edit` | csr edit; view-only gets CSRNoEditAccess | CSRProjectFormPage (App.js:231-235) |
| `/csr/:id` | csr view | CSRProjectDetailPage (App.js:368-372) |
| `/csr/:id/funder-preview` | csr view | FunderPreviewPage (App.js:378-382) |
| `/csr/contacts/new?project=<id>`, `/csr/contacts/:id/edit` | csr edit; view-only gets CSRNoEditAccess | CSRContactFormPage (App.js:267-276) |
| `/csr/expenses/new?project=<id>` | csr edit (view-only gets CSRNoEditAccess; no csr grant goes to `/unauthorized`) | CSRExpenseTagFormPage (App.js:277-282) |
| `/csr/utilisation` | csr view | CSRUtilisationPage (App.js:343-347) |
| `/payments` (TTA) | payments view; no CSR tagging there since D-045 (the "Tag to CSR" door and TagToCSRProjectDialog are gone) | PaymentManagementPage / PaymentDetailDialog |
| `/trials`, `/trials/:id` (TTA) | trials view; delete buttons need trials edit | TrialManagementPage, ProjectDashboard |

Unauthenticated visitors to any `/csr...` path go to `/csr/login` (FE auth/loginDoor.js:51). A user with no csr grant goes to `/unauthorized` (GrantedRoute.jsx:56).

## Role and grant checks, and where each is enforced

| Check | Frontend | Server |
|---|---|---|
| Read any grant / list | GrantedRoute csr view | `ModulePermission` module `csr`, GET needs can_view (BE csr/views.py:128-131; permissions/rules.py:15-31) |
| Create / edit grant | route csr edit; "New Project", pencil, "Edit grant" shown only when `canEdit('csr')` | POST needs can_edit + can_create, PUT/PATCH needs can_edit |
| Delete grant | "Delete grant" only `isSuper` (CSRProjectDetailPage.jsx:888-895) | csr can_edit + `is_super_admin` else 403 `Only a super admin can delete a grant.` (views.py:234-236) |
| Deleted list + Restore | "Deleted" filter only `isSuper` (CSRProjectManagementPage.jsx:110) | `?deleted=true` honoured only for super admin (views.py:230); restore 403 `Only a super admin can restore a grant.` (views.py:254-255) |
| Funder tab on a grant | role SUPER_ADMIN/ADMIN (`isAdminRole`, CSRProjectDetailPage.jsx:288) | `/api/csr/clients/...` and `/api/csr/branding/` admin role only, 403 `Admins only.` (views.py:43-49, 505-508, 803-804) |
| See expense tags / certificate | Utilisation tab when `canView('csr')` (CSRProjectDetailPage.jsx:290, 902) | expense tags and the certificate are module `csr`: GET needs csr view (csr/views.py CSRExpenseTagViewSet, UtilisationCertificateView `permission_module = 'csr'`; D-045) |
| Tag a manual expense | "Tag Expense" only `canEdit('csr') && !grantClosed` (CSRProjectDetailPage.jsx:285, 1352-1357); route needs csr edit (App.js:277-282) | POST expense-tags needs csr edit + can_create |
| Untag (delete expense tag) | bin only `canEdit('csr') && !grantClosed`, title "Remove tag" (CSRProjectDetailPage.jsx:1406-1416) | DELETE needs csr edit + can_delete (csr can_delete is true, registry.py:32); Closed grant refused 409 |
| Expense write on Closed grant | Tag Expense hidden, bin hidden; the expense form shows "Expenses cannot be tagged" up front | 409 `This grant is Closed and its certificate is frozen. Reopen the grant to change its expenses.` (serializers.py GRANT_CLOSED_MESSAGE) |
| Tag a TTA payment | no screen since D-045 (the Payments door is gone and the CSR expense form records a typed figure only) | POST expense-tags `{projectId, paymentId}` with csr edit |
| Athlete bulk upload | buttons only `canEdit('csr')` | POST `/csr/projects/<id>/athletes/bulk/` needs csr edit (views.py:1086-1115) |
| Funder (CSR_CLIENT) | no internal grants, GrantedRoute sends to `/unauthorized` | every `/api/csr/...` refused for CSR_CLIENT (enforcement.py:64-67) |
| Remove TTA city / trial used by CSR | "Used in CSR" dialog (trials/CsrInUseDialog.jsx) | 409 `csr_in_use` until `?confirmCsr=true` (BE trials/csr_use.py:95-102; trials/views.py:177-185, 360) |

## API endpoints used

| Method | Endpoint | Used by |
|---|---|---|
| GET | `/api/csr/projects/` (`?deleted=true` super admin only; paginated 100, `?limit=` up to 1000; every CSR list reads all pages) | list, dashboard, utilisation page, funder tab |
| POST | `/api/csr/projects/` | create grant |
| GET | `/api/csr/projects/<id>/` (detail serializer adds `certificateDrift`, `staleCityIds`) | detail, edit form, expense form |
| PUT | `/api/csr/projects/<id>/` | edit grant (close / reopen) |
| PATCH | `/api/csr/projects/<id>/` `{utilisationType}` | certificate type box |
| DELETE | `/api/csr/projects/<id>/` (soft delete) | Delete grant |
| POST | `/api/csr/projects/<id>/restore/` | Restore |
| GET | `/api/csr/projects/<id>/trials/` | Overview trials section |
| GET | `/api/csr/projects/city-options/?projectRefId=&season=` | city picker |
| GET | `/api/csr/projects/<id>/funder-view/` | Preview as funder |
| GET | `/api/csr/projects/<id>/utilisation-certificate/` | Generate Certificate, dashboard, Work Utilisation |
| POST | `/api/csr/projects/<id>/athletes/bulk/` `{dryRun, rows}` | Excel upload |
| GET/POST/PUT/DELETE | `/api/csr/athletes/` (`?project=`) | Athletes tab |
| GET/POST/PUT/DELETE | `/api/csr/contacts/` (`?project=`) | Contacts tab + contact form |
| GET | `/api/csr/people/`, `/api/csr/partners/`, `/api/csr/partner-records/` | contact form pickers |
| GET/POST/PUT/DELETE | `/api/csr/work-orders/` (`?project=`) | Contracts tab |
| POST/PUT/DELETE | `/api/csr/deliverables/` | deliverables |
| GET/POST/DELETE | `/api/csr/expense-tags/` (`?project=`, `?payment=`) | Utilisation tab, expense form |
| GET | `/api/csr/activities/`, `/api/csr/reports/`, `/api/csr/activity-types/` | Activities / Reports tabs |
| GET/POST/PATCH | `/api/csr/clients/`, `/<id>/access/`, `/<id>/password/`, `/<id>/years/` | Funder tab |
| GET/POST/PUT | `/api/csr/branding/` | Funder tab, Portal branding |
| GET | `/api/config/...?category=csr_funder|project_name|season` (configAPI.getByCategory) | grant form pickers |
| DELETE | `/api/trials/<id>/[?confirmCsr=true]` | TTA trial delete |
| DELETE | `/api/trials/<id>/cities/<code>/[?confirmCsr=true]` | TTA city removal |

---

## A. Grants list (`/csr/projects`) and dashboard (`/csr`)

### G-01 Projects list shows grants with the record pane
- Role: CSR viewer
- Pre: GA, GB exist (both Active)
- Steps:
  1. Open `/csr/projects`.
  2. Read the header and the first row.
- Expect: heading "CSR Projects", sub-line "Every grant IKF holds, and what has been promised against it."; list header "All projects (2)"; each row shows the funder name in bold (e.g. "Acme Foundation"), the grant name under it, the sanctioned amount as "₹10,00,000" and a status pill ("Active"). The first row is selected and the right pane shows h3 "Acme Foundation", line "Khelo Girls 2026 · ₹10,00,000", facts "TTA Project" = "IKF Trials", "Client / Funder", "Sanctioned", "Season" = "Season 6", "Start Date" = "01 Apr 2026", "End Date" = "31 Mar 2027", "Contract" ("—" if none), "Certificate" = "Live"; blocks "About the project" (or "No description recorded yet."), "Funder", "Contract", "Status"; stamp "Created on … · Updated on …". For GB the TTA Project fact reads "Not linked yet" and no Season fact is shown.
- Writes data: no
- Server rule: yes, GET `/api/csr/projects/` needs csr view, else 403
- Source: FE components/csr/CSRProjectManagementPage.jsx:208-449; BE csr/views.py:211-232

### G-02 CSR editor sees "New Project" and the edit pencil
- Role: CSR editor
- Pre: GA exists
- Steps:
  1. Open `/csr/projects`.
  2. Click "New Project".
  3. Go back, select GA, click the pencil button (aria-label "Edit Khelo Girls 2026").
- Expect: step 2 lands on `/csr/projects/new` (breadcrumb "Projects / New Project"); step 3 lands on `/csr/projects/<GA id>/edit` (breadcrumb "Edit Project").
- Writes data: no
- Server rule: no (navigation only)
- Source: FE CSRProjectManagementPage.jsx:153-154, 215-220, 374-378

### G-03 CSR viewer has no create or edit controls on the list
- Role: CSR viewer
- Pre: GA exists
- Steps:
  1. Open `/csr/projects`.
- Expect: no "New Project" button; record pane shows only the chevron (aria-label "Open the full page for Khelo Girls 2026"), no pencil.
- Writes data: no
- Server rule: yes, POST/PUT `/api/csr/projects/` refused 403 for csr view-only
- Source: FE CSRProjectManagementPage.jsx:87-88, 215, 374; BE permissions/rules.py:24-31

### G-04 Search across grant name, funder, TTA project and season
- Role: CSR viewer
- Pre: GA, GB
- Steps:
  1. On `/csr/projects`, type "acme" into the search box (placeholder "Search by project, funder or TTA project…").
  2. Clear, type "season 6".
  3. Clear, type "zzz".
- Expect: step 1 shows only GA; step 2 shows only GA (season matches too); step 3 shows panel "No projects match" with "Clear the search or change the filter." Search is case-insensitive and resets the pager to page 1.
- Writes data: no
- Server rule: no (client-side filter)
- Source: FE CSRProjectManagementPage.jsx:167-181, 198, 251-260

### G-05 Status filter tabs All / Active / Closed
- Role: CSR viewer
- Pre: GA (Active), GC (Closed)
- Steps:
  1. On `/csr/projects` click tab "Active", then "Closed", then "All".
- Expect: "Active" lists GA only; "Closed" lists GC only, its pill reads "Closed" and its Certificate fact reads "Frozen"; "All" lists both. A non-super user sees exactly three tabs: "All", "Active", "Closed".
- Writes data: no
- Server rule: no
- Source: FE CSRProjectManagementPage.jsx:65-71, 110, 233-246, 407

### G-06 Sort cycles Latest, Name, Amount
- Role: CSR viewer
- Pre: three or more grants with different names, amounts and update times
- Steps:
  1. On `/csr/projects` read the sort button "Sort by: Latest ▾".
  2. Click it once, then again, then again.
- Expect: labels go "Sort by: Name ▾" (A to Z by grant name), "Sort by: Amount ▾" (largest sanctioned first), back to "Sort by: Latest ▾" (most recently updated first).
- Writes data: no
- Server rule: no
- Source: FE CSRProjectManagementPage.jsx:28-33, 164-165, 274-276

### G-07 Five rows a page with Previous / Next
- Role: CSR viewer
- Pre: at least 6 live grants
- Steps:
  1. Open `/csr/projects`.
  2. Click "Next", then "Previous".
- Expect: header reads "All projects · showing 1-5 of N"; pager shows "Page 1 of 2" with "Previous" disabled; after Next "Page 2 of 2", "Next" disabled. With 5 or fewer grants the pager is not shown at all.
- Writes data: no
- Server rule: no
- Source: FE CSRProjectManagementPage.jsx:24-26, 183-198, 269-273, 329-351

### G-08 Empty list
- Role: CSR viewer
- Pre: no live grants
- Steps:
  1. Open `/csr/projects`.
- Expect: "No grants yet" and "A CSR project records what a funder sanctioned and what IKF promised in return."
- Writes data: no
- Server rule: no
- Source: FE CSRProjectManagementPage.jsx:251-261

### G-09 Selecting a row and opening the full grant page
- Role: CSR viewer
- Pre: GA, GB
- Steps:
  1. On `/csr/projects` click the GB row (aria-label "Show Bharat Trust, Unlinked Grant").
  2. Click the chevron "Open the full page for Unlinked Grant".
- Expect: step 1 fills the pane with GB without leaving the page; step 2 navigates to `/csr/<GB id>`.
- Writes data: no
- Server rule: no
- Source: FE CSRProjectManagementPage.jsx:279-309, 379-383

### G-10 The "Deleted" filter is only offered to a super admin
- Role: admin (then super admin)
- Pre: one soft-deleted grant GD
- Steps:
  1. As admin open `/csr/projects`; look at the filter tabs.
  2. As super admin open `/csr/projects`.
- Expect: admin sees "All", "Active", "Closed" only and GD is not listed; super admin also sees "Deleted".
- Writes data: no
- Server rule: yes, `GET /api/csr/projects/?deleted=true` returns the live list (not the deleted one) for anyone but a super admin
- Source: FE CSRProjectManagementPage.jsx:107-110; BE csr/views.py:225-232

### G-11 Super admin restores a deleted grant
- Role: super admin
- Pre: GD soft-deleted (funder "Test Funder")
- Steps:
  1. On `/csr/projects` click tab "Deleted".
  2. Click "Restore" beside GD (aria-label "Restore Test Funder").
  3. Click tab "All".
- Expect: Deleted list shows GD with a "Restore" button and no pencil or chevron in the pane; after Restore a toast "Test Funder restored." and GD leaves the Deleted list; it is back in "All", with its activities, reports, contacts, athletes, contracts and expense tags visible again on `/csr/<GD id>`.
- Writes data: yes
- Server rule: yes, POST `/api/csr/projects/<id>/restore/`, super admin only
- Source: FE CSRProjectManagementPage.jsx:155-163, 310-324, 374-383; BE csr/views.py:252-258; BE csr/test_grant_soft_delete.py:183

### G-12 Empty Deleted list
- Role: super admin
- Pre: no deleted grants
- Steps:
  1. On `/csr/projects` click "Deleted".
- Expect: "No deleted grants" and "A grant deleted from its page is kept here until a super admin restores it."
- Writes data: no
- Server rule: no
- Source: FE CSRProjectManagementPage.jsx:254-258

### G-13 Restore or delete by a non-super admin is refused by the API
- Role: admin (csr edit)
- Pre: GD deleted; GA live
- Steps:
  1. Send `POST /api/csr/projects/<GD id>/restore/` with the admin's token.
  2. Send `DELETE /api/csr/projects/<GA id>/`.
  3. As super admin send `POST /api/csr/projects/<GA id>/restore/` (a live grant).
- Expect: 1 is 403 `{"detail": "Only a super admin can restore a grant."}`; 2 is 403 `{"detail": "Only a super admin can delete a grant."}`; 3 is 404.
- Writes data: no
- Server rule: yes (this case is the API rule itself; there is no UI path for these users)
- Source: BE csr/views.py:226-228, 234-236, 252-255; BE csr/test_grant_soft_delete.py:199-202

### G-14 Dashboard quick actions
- Role: CSR editor, then CSR viewer
- Pre: GA
- Steps:
  1. Open `/csr`.
  2. Click each quick action.
- Expect: editor sees "New Project", "Projects", "Reports", "Utilisation"; viewer sees the last three only. They go to `/csr/projects/new`, `/csr/projects`, `/csr/reports`, `/csr/utilisation`. Stat tiles "Total Sanctioned", "Utilised", "Remaining", "Not counted" cover open (non-Closed) grants only; with no open grant the three money tiles read "—".
- Writes data: no
- Server rule: no
- Source: FE components/csr/CSRDashboard.jsx:127-175, 228-232, 320-328

### G-15 No CSR grant, or a funder login, cannot open the grants list
- Role: TTA user with no csr grant; funder
- Pre: none
- Steps:
  1. Sign in as the no-grant user and open `/csr/projects`.
  2. Sign in as a funder and open `/csr/projects`.
- Expect: the no-grant user lands on `/unauthorized`; the funder is sent to their own portal, `/client`, and never sees the staff list.
- Writes data: no
- Server rule: yes, `GET /api/csr/projects/` 403 for both (funder refused before any grant lookup)
- Source: FE auth/GrantedRoute.jsx:52-63; FE components/layout/DashboardLayout.jsx:162-168; BE permissions/enforcement.py:64-67; BE csr/tests.py:131-140

---

## B. Grant create and edit (`/csr/projects/new`, `/csr/projects/:id/edit`)

### G-16 Create a grant with only the required fields
- Role: CSR editor
- Pre: FUND-A exists
- Steps:
  1. Open `/csr/projects/new`.
  2. "Project name" = "Test Grant 01".
  3. "Client / Funder": type "Acme" in the box (placeholder "Search funders") and pick "Acme Foundation".
  4. "Sanctioned amount (₹)" = 250000.
  5. Click "Save".
- Expect: button shows "Saving…" then the app goes to `/csr/projects` with toast "Project created."; the new grant is listed, Status "Active", Certificate "Live", TTA Project "Not linked yet".
- Writes data: yes
- Server rule: yes, POST `/api/csr/projects/` (csr edit + create)
- Source: FE CSRProjectFormPage.jsx:226-278, 385-449, 665-672; FE CSRProjectManagementPage.jsx:118-124; BE csr/serializers.py:221-476

### G-17 Required fields refuse a blank form
- Role: CSR editor
- Pre: none
- Steps:
  1. Open `/csr/projects/new`, click "Save" with nothing filled.
- Expect: under Project name "Required"; under Client / Funder "Pick the funder."; under Sanctioned amount "Enter an amount". No request is sent and the page stays.
- Writes data: no
- Server rule: yes for funder and amount: POST without `funderId` gives 400 `funderId: Pick the funder. Funders are added in Admin > CSR > Funder Organisations.`; without `sanctionedAmount` DRF "This field is required."; without `name` "This field is required."
- Source: FE CSRProjectFormPage.jsx:195-210, 399-401, 431-433, 446-448; BE csr/serializers.py:347-357

### G-18 A negative sanctioned amount is refused
- Role: CSR editor
- Pre: FUND-A
- Steps:
  1. On `/csr/projects/new` fill name and funder, "Sanctioned amount (₹)" = -1, click "Save".
- Expect: "The sanctioned amount can't be negative." under the amount; nothing saved.
- Writes data: no
- Server rule: yes, POST/PUT with a negative `sanctionedAmount` is 400 `sanctionedAmount: The sanctioned amount can't be negative.` (D-013)
- Source: FE CSRProjectFormPage.jsx:199-203; BE csr/serializers.py:443-447; BE csr/test_input_validation.py:34

### G-19 A ₹0 grant asks first, and "Change amount" saves nothing
- Role: CSR editor
- Pre: FUND-A
- Steps:
  1. On `/csr/projects/new` fill name, funder, amount 0, click "Save".
  2. In the dialog click "Change amount".
- Expect: dialog title "Save a ₹0 grant?", text "The sanctioned amount is ₹0. Is that right?", buttons "Change amount" and "Yes, save"; "Change amount" closes it with nothing sent.
- Writes data: no
- Server rule: no (server accepts 0)
- Source: FE CSRProjectFormPage.jsx:54-56, 229-232, 674-683; BE csr/serializers.py:443-447

### G-20 A confirmed ₹0 grant saves, and is not asked about again on edit
- Role: CSR editor
- Pre: FUND-A
- Steps:
  1. Repeat G-19 step 1 and click "Yes, save".
  2. Open the new grant's edit page, change the description, click "Save".
- Expect: step 1 saves with toast "Project created."; step 2 saves straight away ("Project updated.") with no ₹0 dialog.
- Writes data: yes
- Server rule: no (zero accepted: test_a_zero_grant_amount_is_still_accepted)
- Source: FE CSRProjectFormPage.jsx:56, 229; BE csr/test_input_validation.py:41

### G-21 End date before start date
- Role: CSR editor
- Pre: FUND-A
- Steps:
  1. On `/csr/projects/new` fill the required fields, "Start date" 2026-06-01, "End date" 2026-05-01.
  2. Click "Save".
- Expect: as soon as both dates are set, "End date must be on or after the start date." shows under End date; Save is refused. Same-day start and end is accepted.
- Writes data: no
- Server rule: yes, 400 `endDate: End date must be on or after the start date.` (a PATCH of one date is judged against the stored other)
- Source: FE CSRProjectFormPage.jsx:51-53, 191, 204, 529-539; BE csr/serializers.py:336-343

### G-22 A new grant cannot start Closed
- Role: CSR editor
- Pre: FUND-A
- Steps:
  1. On `/csr/projects/new` open the "Status" select.
  2. Via API, POST a grant with `"status": "Closed"`.
- Expect: the select offers "Active" only. The API answers 400 `status: A new grant cannot start Closed. Create it, add its expenses, then close it.` If that error ever reaches the form it shows under Status with the top line "Not saved. Fix the field marked below."
- Writes data: no
- Server rule: yes
- Source: FE CSRProjectFormPage.jsx:22-25, 188, 541-559, 283-288; BE csr/serializers.py:329-335

### G-23 The funder is picked from the Admin list, never typed
- Role: CSR editor
- Pre: FUND-A, FUND-B
- Steps:
  1. On `/csr/projects/new` type "Nobody" into "Client / Funder".
  2. Clear it and type "Bh".
- Expect: step 1 shows "No funder matches." and no way to add a new funder; step 2 offers "Bharat Trust". The help line reads "Added in Admin > CSR > Funder Organisations, by an admin."
- Writes data: no
- Server rule: yes, `clientName` is read-only: a POST/PUT sending a `clientName` that differs from the picked funder is 400 `clientName: The funder is picked from Admin > CSR > Funder Organisations; send funderId.`; a retired funder is refused unless the grant already holds it (`That funder has been removed from the catalog. Pick one that is still listed, or have it added back first.`)
- Source: FE CSRProjectFormPage.jsx:130-143, 309-315, 417-434; BE csr/serializers.py:250-256, 358-366, 184-210

### G-24 Funder list loading or failing holds Save
- Role: CSR editor
- Pre: make `GET /api/config/...category=csr_funder` slow, then failing (route intercept in Playwright)
- Steps:
  1. Open `/csr/projects/new` while the funder list loads.
  2. Make it fail; reload.
  3. Click "Retry".
- Expect: while loading the help line reads "Loading funders…", the funder box is disabled and "Save" is disabled; on failure "Could not load the funders." with a "Retry" button, Save stays disabled; Retry reloads the list and Save is enabled again.
- Writes data: no
- Server rule: no
- Source: FE CSRProjectFormPage.jsx:141-143, 420-434, 669; FE ConfigListHelp.jsx:6-18

### G-25 A failed TTA project or season list does not block an unlinked grant
- Role: CSR editor
- Pre: intercept `category=project_name` (or `season`) to fail
- Steps:
  1. Open `/csr/projects/new`, fill name, funder, amount, click "Save".
- Expect: under TTA project "Could not load the TTA projects." (or under Season "Could not load the seasons.") with "Retry"; that select is disabled; Save still works and the grant is created with no TTA link.
- Writes data: yes
- Server rule: no
- Source: FE CSRProjectFormPage.jsx:141-143, 597-643

### G-26 Financial year follows the start date on a new grant until picked
- Role: CSR editor
- Pre: FUND-A
- Steps:
  1. On `/csr/projects/new` set "Start date" 2026-05-10; read "Financial year".
  2. Change Start date to 2026-02-10.
  3. Pick "FY 2024-25" in Financial year, then change Start date to 2026-08-01.
  4. Open the Financial year list.
- Expect: step 1 shows "FY 2026-27"; step 2 changes it to "FY 2025-26"; after step 3 it stays "FY 2024-25". Options are "Not set" plus six years: three before the start date's year, that year, two after (for 2026-08-01: FY 2023-24 … FY 2028-29), plus any stored value outside the window. Help line "The funder portal groups grants by this year."
- Writes data: no
- Server rule: yes, `financialYear` must be `YYYY-YY`; a leading "FY " is stripped; anything else 400 `financialYear: Write the financial year as 2025-26.`
- Source: FE CSRProjectFormPage.jsx:172-187, 561-583; FE components/csr/financialYear.js:13-33; BE csr/serializers.py:420-426

### G-27 Edit of a grant with no stored financial year
- Role: CSR editor
- Pre: GB with start date 2026-04-05 and blank financial year (set via API)
- Steps:
  1. Open `/csr/projects/<GB id>/edit`.
- Expect: Financial year shows "Not set" and the help line reads "Funder sees FY 2026-27 (from the start date)". Changing the start date on an edit does not fill the year. A stored "FY 2025-26" loads as "FY 2025-26" (no doubled FY).
- Writes data: no
- Server rule: no
- Source: FE CSRProjectFormPage.jsx:108, 177, 577-581

### G-28 Agreed budget heads
- Role: CSR editor
- Pre: FUND-A
- Steps:
  1. On `/csr/projects/new` click "Add a budget head" twice.
  2. "Head 1" = "Kits", "Amount (₹)" = 100000; "Head 2" = "Coaching", 50000.
  3. Click "Remove" on head 2 (aria-label "Remove head 2").
  4. Fill required fields, Save, reopen edit.
- Expect: after step 2 "Total of the heads: ₹1,50,000"; after step 3 "Total of the heads: ₹1,00,000"; the saved grant reopens with one head "Kits" 100000. Help text "The budget heads the grant agreed, as the proposal states them. The funder sees them beside what was spent." Rows where both head and amount are blank are dropped on save.
- Writes data: yes
- Server rule: yes (see G-29); at most 30 heads (`max_length=30`)
- Source: FE CSRProjectFormPage.jsx:145-149, 248-250, 460-498; BE csr/serializers.py:262-264, 428-441

### G-29 Invalid budget heads are refused only by the server
- Role: CSR editor
- Pre: FUND-A
- Steps:
  1. On `/csr/projects/new` fill required fields; add a head with Amount 5000 and no name; Save.
  2. Name it "Kits", clear the amount; Save.
  3. Set the amount to -5; Save.
- Expect: no field is marked; a red line above Save reads, respectively: "agreedBudget: Line 1: the budget head needs a name of up to 120 characters.", "agreedBudget: Line 1: the amount must be a number.", "agreedBudget: Line 1: the amount can't be negative." Nothing is saved and the form keeps the typing.
- Writes data: no
- Server rule: yes, 400 from POST/PUT `/api/csr/projects/`
- Source: FE CSRProjectFormPage.jsx:248-250, 279-292, 470-479 (no client check); BE csr/serializers.py:428-441

### G-30 "Show cancelled and overdue activities to the funder" switch
- Role: CSR editor
- Pre: GA with one Cancelled activity whose "Visible to funder" switch is on
- Steps:
  1. Open `/csr/projects/<GA id>/edit`; read the switch.
  2. Open `/csr/<GA id>`, tab "Activities"; read the Cancelled row's second line.
  3. Edit GA, turn the switch on, Save; read the row again.
- Expect: switch label "Show cancelled and overdue activities to the funder", help "Off: the funder does not see cancelled activities, or planned ones whose date has passed. On: they see them, labelled with their status."; a new grant starts Off. With Off the row reads "Not visible to funder"; with On it reads "Visible to funder". Preview as funder lists the activity, on its Activities tab, only when On (its Overview lists delivered activities only).
- Writes data: yes
- Server rule: yes, the funder endpoints and funder-view hold Cancelled and date-passed Planned activities back unless `show_held_back_to_funder` (BE csr/funder_scope.py:40-62)
- Source: FE CSRProjectFormPage.jsx:500-512; FE activityVisibility.js:13-24; FE CSRProjectDetailPage.jsx:1048; BE csr/models.py:83

### G-31 Linking a TTA project opens the city picker
- Role: CSR editor
- Pre: two trials of one TTA project in one season, and a trial of the same project in another season. The suite's seed: project "E2E Trials Project"; Season 5 has E2E-TRL-001 (Jaipur, Ajmer) and E2E-TRL-002 (Udaipur, Kota); Season 6 has E2E-TRL-009 (Bikaner). All in Rajasthan.
- Steps:
  1. On `/csr/projects/new` choose "TTA project" = "E2E Trials Project", "Season" = "Season 5".
  2. Type "kot" into "Search cities".
  3. Type "xyz".
  4. Set "Season" to "None", then "TTA project" to "None".
- Expect: "Cities this grant funds *" appears with "Loading cities…", then checkboxes labelled "Ajmer, Rajasthan (E2E-TRL-001)", "Jaipur, Rajasthan (E2E-TRL-001)", "Kota, Rajasthan (E2E-TRL-002)", "Udaipur, Rajasthan (E2E-TRL-002)" (trial code shown because two trials are involved), and "0 of 4 selected" (one per city the project and season offer). Step 2 leaves exactly the offered cities whose label contains "kot", in the server's order; with the seed alone that is Kota only. Step 3 shows "No city matches “xyz”." Help "Only these cities are shown to the funder, and an activity picks its city from them." With Season "None" every season's cities of the project are listed (Bikaner, Rajasthan (E2E-TRL-009) too). With "None" as TTA project the picker is not shown.
- Writes data: no
- Server rule: yes, the options come from the same rule the save checks (GET `/api/csr/projects/city-options/`)
- Source: FE components/csr/GrantCityPicker.jsx:10-14, 28-41, 59-103; FE CSRProjectFormPage.jsx:595-660; BE csr/views.py:284-295; BE csr/grant_cities.py:13-27

### G-32 A linked grant must name at least one city
- Role: CSR editor
- Pre: as G-31
- Steps:
  1. Fill the required fields, link "IKF Trials" / "Season 6", tick nothing, click "Save".
  2. Tick "Jaipur, Rajasthan …".
  3. Click "Save".
- Expect: step 1 shows "Pick the cities this grant funds." in place of the help line and does not save; ticking a city clears it; step 3 saves ("Project created.") and the summary rail step "TTA link" reads "IKF Trials · 1 city".
- Writes data: yes
- Server rule: yes, 400 `cityIds: Pick the cities this grant funds.` when the project + season has trial cities and none are sent
- Source: FE CSRProjectFormPage.jsx:205-207, 651-654, 363-370; BE csr/serializers.py:394-397; BE csr/test_grant_cities.py:73

### G-33 A project and season with no trial cities do not block the save
- Role: CSR editor
- Pre: a TTA project/season pair with no trials (e.g. "IKF Trials" + a season no trial uses)
- Steps:
  1. Link that pair and Save.
- Expect: picker reads "This TTA project and season has no trial cities yet. Add them in TTA first, then pick them here."; Save succeeds with no cities.
- Writes data: yes
- Server rule: yes, server requires cities only when the pair has any
- Source: FE GrantCityPicker.jsx:74-78; FE CSRProjectFormPage.jsx:205; BE csr/serializers.py:394

### G-34 Changing the TTA project or season clears the cities picked
- Role: CSR editor
- Pre: as G-31
- Steps:
  1. Link IKF Trials / Season 6, tick Jaipur.
  2. Change Season to "Season 5".
- Expect: picker reloads ("Loading cities…") and shows "Udaipur, Rajasthan" with "0 of 1 selected"; Jaipur is no longer ticked or listed.
- Writes data: no
- Server rule: yes, changing project or season re-checks every held city (`Not a city of this grant's TTA project and season: Jaipur.`)
- Source: FE CSRProjectFormPage.jsx:155-171; BE csr/serializers.py:368-393; BE csr/test_grant_cities.py:90

### G-35 Server refuses a city outside the grant's project and season
- Role: CSR editor
- Pre: GA (IKF Trials / Season 6); C9 is a Season 5 city
- Steps:
  1. Send `PUT /api/csr/projects/<GA id>/` with GA's fields and `cityIds: [<C1>, <C9>]`.
- Expect: 400 `{"cityIds": ["Not a city of this grant's TTA project and season: Udaipur."]}`; GA unchanged.
- Writes data: no
- Server rule: yes (API only; the picker never offers C9)
- Source: BE csr/serializers.py:387-393; BE csr/test_grant_cities.py:83

### G-36 City picker fails to load: the server still demands cities
- Role: CSR editor
- Pre: intercept `GET /api/csr/projects/city-options/` to fail
- Steps:
  1. On `/csr/projects/new` fill required fields, link IKF Trials / Season 6.
  2. Click "Save".
- Expect: picker shows "Could not load the cities: <reason>" with "Retry". Save is attempted (client skips the city rule when options did not load) and the red line above Save reads "cityIds: Pick the cities this grant funds."; the form stays.
- Writes data: no
- Server rule: yes
- Source: FE GrantCityPicker.jsx:35-38, 67-72; FE CSRProjectFormPage.jsx:205, 279-291; BE csr/serializers.py:394-397

### G-37 A season TTA does not know is refused
- Role: CSR editor
- Pre: GA
- Steps:
  1. Send `PUT /api/csr/projects/<GA id>/` with `"season": "Banana Season 99"`.
- Expect: 400 `season: "Banana Season 99" is not a season in TTA. Pick one from the Admin season list.` Accepted: legacy SEASON_CHOICES, an active Admin season, a season any trial holds, or the season the grant already stores.
- Writes data: no
- Server rule: yes (API only; the form offers only the Admin season list plus the stored value)
- Source: BE csr/serializers.py:449-464; FE CSRProjectFormPage.jsx:619-643; BE csr/test_grant_season.py:94

### G-38 Edit loads the stored grant and saves it back
- Role: CSR editor
- Pre: GA
- Steps:
  1. Open `/csr/projects/<GA id>/edit`.
  2. Change "Description", click "Save".
- Expect: "Loading grant…" then the form filled from GA (name, funder "Acme Foundation", amount, dates, status "Active", TTA project, season, Jaipur ticked "1 of 3 selected"); breadcrumb "Projects / Edit Project"; save goes to `/csr/projects` with toast "Project updated.".
- Writes data: yes
- Server rule: yes, PUT needs csr edit
- Source: FE CSRProjectFormPage.jsx:82-123, 275-277, 317-323, 378-382

### G-39 Edit of a grant that does not exist
- Role: CSR editor
- Pre: none
- Steps:
  1. Open `/csr/projects/999999/edit` (or the id of a soft-deleted grant).
- Expect: "Grant not found" and "No CSR project could be loaded for reference 999999. It may have been deleted, or you may not have access to it." with button "Back to projects" leading to `/csr/projects`. No empty form is offered.
- Writes data: no
- Server rule: yes, GET of a missing or deleted grant is 404
- Source: FE CSRProjectFormPage.jsx:117-121, 325-340; BE csr/views.py:232

### G-40 A CSR viewer opening a form URL gets the no-edit page
- Role: CSR viewer
- Pre: GA
- Steps:
  1. Type `/csr/projects/new` in the address bar.
  2. Type `/csr/projects/<GA id>/edit`.
  3. Click "Go back".
- Expect: both show "You can view CSR, but not change it" and "Ask an admin for edit access to make this change." inside the CSR shell; "Go back" returns to the previous page.
- Writes data: no
- Server rule: yes, POST/PUT refused 403 for csr view-only
- Source: FE App.js:226-235; FE auth/GrantedRoute.jsx:53-55; FE components/csr/CSRNoEditAccess.jsx:6-18

### G-41 Closing a grant freezes its certificate as v1
- Role: CSR editor
- Pre: GA with one manual expense tag (see G-99)
- Steps:
  1. Open `/csr/projects/<GA id>/edit`, set "Status" = "Closed", click "Save".
  2. On `/csr/projects` select GA; open `/csr/<GA id>`; open tab "Utilisation".
- Expect: list Certificate fact "Frozen", pill "Closed"; Overview Certificate pill "Frozen · v1" (lock icon; hover title "Figures were locked on <date time> and no longer change."); Utilisation tab chip "Frozen · v1", caption "This grant is Closed. Reopen it to change its expenses.", button "Download Frozen Certificate", no "Tag Expense".
- Writes data: yes
- Server rule: yes, the snapshot is written on the Active to Closed transition in `CSRProject.save` (any csr edit holder can close)
- Source: FE CSRProjectFormPage.jsx:24, 188, 541-555; FE csrContractRules.js:92-115; BE csr/models.py:149-187

### G-42 Reopening makes the certificate live; closing again issues v2
- Role: CSR editor
- Pre: GC (Closed, Frozen v1)
- Steps:
  1. Edit GC, set Status "Active", Save; open `/csr/<GC id>` Utilisation tab.
  2. Edit again, set Status "Closed", Save; reload the tab.
- Expect: step 1: chip "Live", alert text "Reopened: figures are live again. Last frozen as v1 on <date time>; closing again issues v2.", "Tag Expense" back (for a csr edit holder), button "Generate Certificate"; the funder no longer receives a certificate. Step 2: chip "Frozen · v2".
- Writes data: yes
- Server rule: yes (reopen keeps the old snapshot; re-close recomputes and bumps the version; funder certificate only when Closed + snapshot)
- Source: FE csrContractRules.js:92-115; FE CSRProjectDetailPage.jsx:1305-1324; BE csr/models.py:111-116, 160-172; BE csr/funder_scope.py:93-100; BE csr/test_closed_grant_expenses.py:137

### G-43 A held city that left its project or season in TTA (stale city)
- Role: CSR editor
- Pre: GA holds C1; then, outside CSR, change trial T1's season to "Season 5" (Django admin or API PATCH of the trial; the TTA screens cannot change a trial's season)
- Steps:
  1. Open `/csr/<GA id>`, Overview.
  2. Open `/csr/projects/<GA id>/edit`; read the city list; click "Save".
  3. Edit again, untick "Jaipur, Rajasthan … (no longer in this project/season)", Save; edit again and look for Jaipur.
- Expect: step 1 note "Cities this grant funds: Jaipur (no longer in this project/season)". Step 2: Jaipur is listed, ticked, labelled with "(no longer in this project/season)"; Save succeeds and keeps it. Step 3: after saving without it, Jaipur is no longer listed and cannot be ticked again. Changing the grant's own season drops it from the list.
- Writes data: yes
- Server rule: yes, held cities are kept while project + season are unchanged and reported in `staleCityIds`; re-adding a dropped stale city is refused (`Not a city of this grant's TTA project and season: Jaipur.`)
- Source: FE GrantCityPicker.jsx:8-14, 44-48; FE CSRProjectFormPage.jsx:166-171, 657-658; FE CSRProjectDetailPage.jsx:204-212; BE csr/serializers.py:368-413; BE csr/test_grant_stale_cities.py

### G-44 A funder removed in Admin still shows on its grant
- Role: CSR editor
- Pre: GA's funder FUND-A soft-deleted in Admin > CSR > Funder Organisations
- Steps:
  1. Open `/csr/projects/<GA id>/edit`; click "Save" without touching the funder.
  2. On a new grant, look for "Acme Foundation" in the funder list.
- Expect: step 1 shows "Acme Foundation" in the funder box and saves ("Project updated."); step 2 does not offer it.
- Writes data: yes
- Server rule: yes, a retired funder is accepted only when it is the one already stored
- Source: FE CSRProjectFormPage.jsx:309-315; BE csr/serializers.py:364-366, 184-210

### G-45 A failed save keeps the operator on the form
- Role: CSR editor
- Pre: intercept PUT/POST `/api/csr/projects/` to return 500 (non-JSON) or a network error
- Steps:
  1. Fill the form, click "Save".
- Expect: the page stays with everything typed; a red line above Save shows the error message (fallback "Could not save this grant. Please try again."); Save is enabled again.
- Writes data: no
- Server rule: no
- Source: FE CSRProjectFormPage.jsx:278-293, 663

### G-46 Setup progress rail
- Role: CSR editor
- Pre: FUND-A
- Steps:
  1. Open `/csr/projects/new`; fill name, funder, amount 1200000, start and end dates one by one.
- Expect: rail "Setup progress" with steps "Project details" (hint "Name & description"), "Funder & grant" ("Who pays, and how much"), "Term & status" ("When it runs"), "TTA link" ("Optional"); each ticked step shows what was entered (e.g. "₹12,00,000 · Acme Foundation", "2026-04-01 → 2027-03-31"). Ring text goes "0% complete" … "100% complete" in steps of 20; note "A complete grant links faster to funders and reports." until all five are filled, then "Everything a funder report needs is recorded." A non-numeric or negative amount does not count.
- Writes data: no
- Server rule: no
- Source: FE CSRProjectFormPage.jsx:36-49, 190-193, 342-371, 685-727

### G-47 Cancel and the breadcrumb leave without writing
- Role: CSR editor
- Pre: GA
- Steps:
  1. On `/csr/projects/new` type a name, click "Cancel".
  2. Open `/csr/<GA id>`, click "Edit grant", change the name, click "Cancel".
  3. Click "Edit grant" again, click the breadcrumb "Projects".
- Expect: step 1 goes to `/csr/projects`, nothing created; step 2 returns to `/csr/<GA id>` unchanged; step 3 also returns to `/csr/<GA id>` (returnTo is honoured only for paths starting `/csr/`).
- Writes data: no
- Server rule: no
- Source: FE CSRProjectFormPage.jsx:217-224, 378-380, 665-668

### G-48 The API refuses the retired work-order link and writes without the csr edit grant
- Role: CSR viewer, CSR editor
- Pre: GA
- Steps:
  1. As CSR viewer send `PUT /api/csr/projects/<GA id>/` and `POST /api/csr/projects/`.
  2. As CSR editor send `PUT` with `"workOrderId": 1`.
- Expect: 1: both 403 `You do not have permission to perform this action on this module.`; 2: 400 `workOrderId: A CSR grant no longer links to a TTA work order. …`
- Writes data: no
- Server rule: yes (API only)
- Source: BE csr/serializers.py:313-327; BE permissions/rules.py:24-31

---

## C. Grant contacts (Contacts tab, `/csr/contacts/new?project=<id>`)

### G-49 Add an IKF representative picked from CSR > Contacts
- Role: CSR editor
- Pre: GA; person "Ravi Kumar" on CSR > Contacts
- Steps:
  1. Open `/csr/<GA id>`, tab "Contacts (0)", click "Add Contact".
  2. "Contact Type" = "IKF representative".
  3. In "Person" (placeholder "Search people by name, designation or email") pick "Ravi Kumar".
  4. Click "Save".
- Expect: breadcrumb "Grant / New Contact"; after the pick a "Contact details" section "From CSR > Contacts. Changing them there updates every grant." with read-only Designation, Email, Phone; save returns to the grant's Contacts tab with toast "Contact added." and a row Phone / "Ravi Kumar" / "Programme Lead" / "IKF" / email.
- Writes data: yes
- Server rule: yes, POST `/api/csr/contacts/` with `personId`; person must be on the list and active
- Source: FE CSRContactFormPage.jsx:27-31, 242-273, 351-381, 452-475; FE CSRProjectDetailPage.jsx:916-996; BE csr/serializers.py:1397-1416

### G-50 Add a client representative typed on the grant
- Role: CSR editor
- Pre: GA
- Steps:
  1. "Add Contact"; "Contact Type" = "Client representative".
  2. "Name" = "Meera Shah", "Designation" = "CSR Head", "Email", "Phone".
  3. Save.
- Expect: no Person picker; section "Contact details" / "Typed for this grant only."; row type "Client". The person is not added to CSR > Contacts.
- Writes data: yes
- Server rule: yes, typed details are kept on a private person (`on_contacts_list=False`)
- Source: FE CSRContactFormPage.jsx:38-41, 257-259, 417-450; BE csr/serializers.py:1373-1395, 1468-1472

### G-51 Partner representative with a partner organisation
- Role: CSR editor
- Pre: a CSR partner "A1 Classes" (Admin vendor name typed Partner, added on CSR Partners)
- Steps:
  1. "Add Contact"; "Contact Type" = "Partner representative"; type a Name.
  2. "Partner organisation" = "A1 Classes"; Save.
  3. Edit it, switch Contact Type to "Client representative", Save.
- Expect: step 2 shows a help line "Partner type: <types> (set on the partner)" (or "Partner type: not set on the partner yet"); row type "Partner · A1 Classes · <type>". Step 3 hides and clears the organisation; row type "Client".
- Writes data: yes
- Server rule: yes, a partner organisation on a non-partner contact is 400 `partnerId: A partner organisation applies only to a partner representative. …`; a non-partner vendor name is `This vendor is not a CSR partner. Add it on the CSR Partners page first.`
- Source: FE CSRContactFormPage.jsx:200-222, 253-256, 386-414; FE CSRProjectDetailPage.jsx:81-92; BE csr/serializers.py:1366-1368, 1444-1449, 169-181

### G-52 Contact form validation
- Role: CSR editor
- Pre: GA
- Steps:
  1. "Add Contact", leave type "—" and no person, Save.
  2. Type "Client representative", leave Name blank, Save.
- Expect: step 1 "Pick a person" under Person; step 2 "Enter the name." under Name. Nothing saved.
- Writes data: no
- Server rule: yes, `personId: Pick a person from CSR > Contacts.` / `name: Enter the name.`
- Source: FE CSRContactFormPage.jsx:244-246, 375-379, 429-431; BE csr/serializers.py:1387-1388, 1405-1409

### G-53 The same person cannot be added twice with the same type
- Role: CSR editor
- Pre: GA already has Ravi Kumar as IKF representative
- Steps:
  1. "Add Contact", type "IKF representative", pick "Ravi Kumar", Save.
- Expect: page stays; under Person "Ravi Kumar is already a contact of this type on this grant."
- Writes data: no
- Server rule: yes, 400 on `personId`
- Source: FE CSRContactFormPage.jsx:279-287; BE csr/serializers.py:1454-1465

### G-54 Delete a contact from the grant
- Role: CSR editor
- Pre: GA with a contact
- Steps:
  1. On the Contacts tab click the bin (aria-label "Delete contact <name>").
  2. Click "Delete".
- Expect: dialog title "Delete contact", text `Delete contact "<name>"?`, buttons "Cancel" / "Delete" ("Working…" while busy); toast "Contact deleted."; tab count drops. A typed (client/partner) person is removed with it; a CSR > Contacts person stays on the list.
- Writes data: yes
- Server rule: yes, DELETE `/api/csr/contacts/<id>/` needs csr edit
- Source: FE CSRProjectDetailPage.jsx:474-487, 973-979; BE csr/views.py:745-748

### G-55 Contacts tab read-only for a CSR viewer
- Role: CSR viewer
- Pre: GA with contacts
- Steps:
  1. Open `/csr/<GA id>`, tab "Contacts (n)"; click a row.
- Expect: columns "Phone", "Contact", "Role", "Type", "Email", "Manage"; no "Add Contact", no pencil or bin, clicking a row does nothing; footer "Showing n of n contacts on this grant". With none: "No contacts yet".
- Writes data: no
- Server rule: yes, writes to `/api/csr/contacts/` 403
- Source: FE CSRProjectDetailPage.jsx:916-996

---

## D. Grant detail page (`/csr/:id`)

### G-56 Header buttons and tabs by role
- Role: super admin, admin, CSR editor, CSR viewer
- Pre: GA
- Steps:
  1. Open `/csr/<GA id>` as each role.
- Expect: all roles: back button "All Projects", overline "IKF Trials · Season 6", headline "Acme Foundation", sub-line "Khelo Girls 2026", button "Preview as funder"; tabs "Overview", "Contacts (n)", "Activities (n)", "Reports (n)", "Contracts", "Athletes (n)", "Utilisation". CSR editor and admin also get "Edit grant". Only super admin gets "Delete grant". Only super admin and admin (by role, not grant) get a "Funder" tab, last. CSR viewer: no "Edit grant", no "Delete grant", no "Funder".
- Writes data: no
- Server rule: yes for the actions behind them (see G-13, G-62, G-88)
- Source: FE CSRProjectDetailPage.jsx:284-295, 849-908; FE grantTabs.js

### G-57 Overview fact strip
- Role: CSR viewer
- Pre: GA (with a description) and GB (unlinked, no dates)
- Steps:
  1. Open `/csr/<GA id>`; then `/csr/<GB id>`.
- Expect: strip labels "TTA Project", "Client / Funder", "Sanctioned", "Status", "Start", "End", "Certificate". GA: "IKF Trials · Season 6", "Acme Foundation", "₹10,00,000", pill "Active", "01 Apr 2026", "31 Mar 2027", pill "Live" (hover "Figures update as expenses are tagged and payments complete."); section "Description" with the text. GB: TTA Project "Not linked yet", Start/End "—", no Description section.
- Writes data: no
- Server rule: no
- Source: FE CSRProjectDetailView.jsx; FE csrContractRules.js:92-115

### G-58 Overview trials section
- Role: CSR viewer
- Pre: GA (linked, Season 6, holds C1, end date in the future); GB (unlinked); a grant linked with blank season; a grant linked to a project/season with no trials
- Steps:
  1. Open each grant's Overview.
- Expect: GA heading "Following trials will be conducted on this project" (a Closed grant or one whose end date has passed reads "Trials conducted on this project"); note "Cities this grant funds: Jaipur"; table "Code", "Trial", "Cities", "Season", "Dates", "Status" with T1 "1 of 2 cities" and T2 "0 of 1 city"; footer "Showing 2 of 2 trials on this project". Blank season: note "This grant has no season set, so trials from every season of IKF Trials are listed." GB: "Link this grant to a TTA project to list its trials" (no trials request). No trials: "No trials found for IKF Trials · <season>". A linked grant with no cities: "No cities recorded for this grant." Loading "Loading trials…"; a failed load "Could not load the trials for this grant: <reason>" with "Retry", never "no trials".
- Writes data: no
- Server rule: yes, GET `/api/csr/projects/<id>/trials/` (csr view; funder refused)
- Source: FE CSRProjectDetailPage.jsx:151-278; BE csr/views.py:260-282; BE csr/test_grant_trials.py

### G-59 Grant not found and load failure
- Role: CSR viewer
- Pre: none
- Steps:
  1. Open `/csr/999999`.
  2. Open `/csr/<GA id>` with `GET /api/csr/projects/<id>/` intercepted to return 500.
  3. Click "Retry".
- Expect: step 1 "Project not found." with button "Back" (to `/csr`), no Retry. Step 2 "Could not load this grant." with "Retry" and "Back". Step 3 reloads. A soft-deleted grant's URL also reads "Project not found." for every role, super admin included.
- Writes data: no
- Server rule: yes, retrieve uses live grants only (404 for deleted)
- Source: FE CSRProjectDetailPage.jsx:815-837; BE csr/views.py:225-232

### G-60 One failed list does not hide the grant
- Role: CSR viewer
- Pre: GA; intercept `GET /api/csr/activities/?project=…` to fail
- Steps:
  1. Open `/csr/<GA id>`; open tab "Activities".
- Expect: the grant loads; the tab label reads "Activities" with no count; tab body "Could not load activities." with "Retry". Same pattern for reports, contacts ("Could not load contacts."), athletes. Lists that load empty keep their count ("Activities (0)", "No activities yet").
- Writes data: no
- Server rule: no
- Source: FE CSRProjectDetailPage.jsx:386-419, 839-847

### G-61 "Edit grant" round trip from the grant page
- Role: CSR editor
- Pre: GA
- Steps:
  1. On `/csr/<GA id>` click "Edit grant".
  2. Change the description, click "Save".
- Expect: lands on `/csr/projects/<GA id>/edit`; after Save returns to `/csr/<GA id>` (not the list) with toast "Project updated." and the new description on the Overview.
- Writes data: yes
- Server rule: yes, PUT csr edit
- Source: FE CSRProjectDetailPage.jsx:880-887; FE CSRProjectFormPage.jsx:217-224, 277

### G-62 Super admin deletes a grant (soft delete)
- Role: super admin
- Pre: GA with 2 activities, 1 report, 1 manual expense, 0 contacts, 1 athlete, no tagged TTA payment
- Steps:
  1. On `/csr/<GA id>` click "Delete grant".
  2. Read the dialog; click "Delete grant".
- Expect: dialog title "Delete grant"; text "Acme Foundation leaves every list, for staff and the funder. These stay attached to it and are hidden with it:" then bullets "2 activities", "1 report", "1 expense line", "its contracts", "0 contacts", "1 athlete", then "Nothing is lost; a super admin can restore it from Projects > Deleted."; buttons "Cancel" / "Delete grant". Confirming goes to `/csr/projects` with toast "Grant deleted. It is in Projects > Deleted."; GA is gone from Projects, Work Utilisation, the dashboard and the funder portal, and appears under "Deleted".
- Writes data: yes
- Server rule: yes, DELETE `/api/csr/projects/<id>/` sets is_deleted only (204)
- Source: FE CSRProjectDetailPage.jsx:489-528, 888-895; BE csr/views.py:234-250; BE csr/test_grant_soft_delete.py

### G-63 Delete refused while TTA payments are tagged
- Role: super admin
- Pre: GA with PR1 tagged to it (see G-105)
- Steps:
  1. "Delete grant", confirm.
- Expect: page stays on the grant; error toast "This grant has 1 tagged TTA payment. Untag them on the grant's Utilisation tab first." ("payments" for 2+). Manual expenses alone do not block. (Since D-045 the untag is on the grant, not in TTA Payments.)
- Writes data: no
- Server rule: yes, 409
- Source: FE CSRProjectDetailPage.jsx:519-526; BE csr/views.py:237-244

### G-64 Activities tab shows funder visibility per row
- Role: CSR viewer, then CSR editor
- Pre: GA with a Completed visible activity, a Cancelled activity, an activity with "Visible to funder" off
- Steps:
  1. Open tab "Activities (3)"; click a row.
- Expect: columns "When", "Activity", "Location", "Type", "Status"; the second line of each title reads "Visible to funder" or "Not visible to funder" (Cancelled reads "Not visible to funder" unless the grant switch of G-30 is on). Viewer: no "Add Activity", no pencil or bin. Editor: "Add Activity" and row edit/delete.
- Writes data: no
- Server rule: no
- Source: FE CSRProjectDetailPage.jsx:1000-1137; FE activityVisibility.js:13-24

### G-65 Reports tab pills and sort
- Role: CSR viewer
- Pre: GA with one report visible to funder, one not
- Steps:
  1. Open tab "Reports (2)"; change the "Sort reports" select.
- Expect: columns "Added", "Report", "Type", "Activity", "Funder"; pills "Visible" and "Not visible"; order changes with the select. Viewer gets no "Add Report", pencil or bin.
- Writes data: no
- Server rule: no
- Source: FE CSRProjectDetailPage.jsx:1139-1259

---

## E. Contracts and deliverables (Contracts tab)

### G-66 Record a grant contract
- Role: CSR editor
- Pre: GA with no contract
- Steps:
  1. Open tab "Contracts"; read the empty state.
  2. Click "Record Contract".
  3. "Reference" = "ACME-2026-01", "Title" = "Grant agreement", "Contract Amount (₹)" = 1000000, "Start Date", "End Date", "Document Name" = "Signed.pdf", "Document Link" = "https://drive.google.com/x".
  4. Click "Save".
- Expect: empty state "No grant contracts recorded for this project."; dialog title "Record the grant contract"; toast "Grant contract added."; a card "ACME-2026-01" with "Grant agreement · ₹10,00,000" and no deliverables. On `/csr/projects` GA's Contract fact reads "ACME-2026-01" and the Contract block shows "Open contract".
- Writes data: yes
- Server rule: yes, POST `/api/csr/work-orders/` csr edit
- Source: FE CSRContractManagementPage.jsx; FE CSRContractModal.jsx; FE CSRContractCard.jsx; FE CSRProjectManagementPage.jsx:126-139

### G-67 Contract form validation
- Role: CSR editor
- Pre: GA
- Steps:
  1. "Record Contract", leave Reference, Title and Amount blank, Save.
  2. Amount -1, Save.
  3. Reference "X", Amount 0, Start 2026-06-01, End 2026-05-01, Save.
- Expect: step 1 "Give the contract a reference or a title" under Reference and "Enter an amount" under the amount; step 2 "The amount can't be negative."; step 3 "End date is before the start date" under End Date. Amount 0 with valid dates is accepted.
- Writes data: no
- Server rule: partly: negative amount 400 `amount: The amount can't be negative.`; reference/title and end-before-start are not checked by the server (Suspected defect 6)
- Source: FE CSRContractModal.jsx:44-59; BE csr/serializers.py:1171-1215

### G-68 Contract document link must be http or https
- Role: CSR editor
- Pre: GA
- Steps:
  1. "Record Contract", Reference "X", Amount 1, "Document Link" = "javascript:alert(1)", Save.
- Expect: dialog stays open; under Document Link "Enter a valid http:// or https:// link." (helper otherwise "Link to the signed contract. Must be an http or https address.").
- Writes data: no
- Server rule: yes, 400 on the link field
- Source: FE CSRContractModal.jsx; BE csr/serializers.py:1171-1215

### G-69 Edit and delete a contract
- Role: CSR editor
- Pre: GA with contract ACME-2026-01 holding one deliverable
- Steps:
  1. Click "Edit contract", change the title, Save.
  2. Click "Delete contract", then "Delete".
- Expect: dialog title "Edit grant contract", toast "Grant contract updated."; delete dialog "Delete grant contract" with text `Delete grant contract "ACME-2026-01"? Its deliverables go with it.`, toast "Grant contract deleted.", card and deliverables gone.
- Writes data: yes
- Server rule: yes, PUT/DELETE `/api/csr/work-orders/<id>/` csr edit
- Source: FE CSRContractManagementPage.jsx; FE CSRContractCard.jsx

### G-70 Contract search and the Deliverables filter
- Role: CSR viewer
- Pre: GA with two contracts, one with all deliverables Completed, one with none
- Steps:
  1. Type part of a reference into "Search by reference, title or note…".
  2. Set "Deliverables" to "Completed", then "No deliverables", then "Pending".
- Expect: search narrows to the matching card; filter options "All", "No deliverables", "Pending", "In Progress", "Completed"; a filter with no match reads "No contracts match the current filters."
- Writes data: no
- Server rule: no
- Source: FE CSRContractManagementPage.jsx; FE csrContractRules.js:9-27

### G-71 Add a deliverable: "Visible to funder" starts on
- Role: CSR editor
- Pre: GA with contract ACME-2026-01
- Steps:
  1. Expand the card ("Toggle contract details"), click "Add Deliverable".
  2. "Title" = "200 girls trained", "Target Count" 200, "Completed Count" 50, "Due Date", Status "In Progress"; leave the switch; Save.
- Expect: dialog title "New Deliverable — ACME-2026-01"; switch "Visible to funder" on, help "The funder sees this deliverable's title, status, counts and due date on their portal, unless you switch this off. The description stays internal."; status options "Pending", "In Progress", "Completed", "Not Delivered". Toast "Deliverable added."; row pill "Visible" plus chip "In Progress"; header "Deliverables (0 of 1 completed)".
- Writes data: yes
- Server rule: yes, POST `/api/csr/deliverables/`; `visible_to_client` defaults true
- Source: FE CSRDeliverableModal.jsx; FE CSRContractDetailView.jsx; BE csr/models.py:578

### G-72 A deliverable switched off is hidden from the funder
- Role: CSR editor
- Pre: deliverable from G-71
- Steps:
  1. Click "Edit deliverable 200 girls trained", turn "Visible to funder" off, Save.
  2. Click "Preview as funder"; open its "Deliverables (n)" tab.
- Expect: toast "Deliverable updated."; row pill "Not visible"; the preview does not list it. Turning it back on makes it appear.
- Writes data: yes
- Server rule: yes, funder endpoints and funder-view list only `visible_to_client=True` deliverables
- Source: FE CSRDeliverableModal.jsx; BE csr/funder_scope.py; BE csr/test_deliverable_visibility.py

### G-73 Deliverable form validation
- Role: CSR editor
- Pre: a contract
- Steps:
  1. "Add Deliverable", blank Title, Save.
  2. Target -1, Save.
  3. Target 10, Completed -1, Save.
  4. Target 10, Completed 11, Save.
- Expect: "Required" under Title; "Cannot be negative" under Target Count / Completed Count; "More than the target" under Completed Count. Nothing saved.
- Writes data: no
- Server rule: no (Suspected defect 5)
- Source: FE CSRDeliverableModal.jsx:49-58; BE csr/serializers.py:1153-1158

### G-74 Delete a deliverable
- Role: CSR editor
- Pre: a deliverable
- Steps:
  1. Click "Delete deliverable <title>", then "Delete".
- Expect: dialog "Delete deliverable", text `Delete deliverable "<title>"?`; toast "Deliverable deleted."
- Writes data: yes
- Server rule: yes, DELETE csr edit
- Source: FE CSRContractManagementPage.jsx

### G-75 Contract roll-up label
- Role: CSR viewer
- Pre: three contracts: all deliverables Completed; all Pending; one Completed and one Pending
- Steps:
  1. Open tab "Contracts".
- Expect: roll-up chips "Completed", "Pending", "In Progress"; subtitles "1/1 deliverables", "0/1 deliverables", "1/2 deliverables".
- Writes data: no
- Server rule: no
- Source: FE csrContractRules.js:20-28; FE CSRContractCard.jsx

### G-76 Contracts tab read-only for a CSR viewer
- Role: CSR viewer
- Pre: GA with a contract and a deliverable
- Steps:
  1. Open tab "Contracts", expand the card.
- Expect: no "Record Contract", "Edit contract", "Delete contract", "Add Deliverable", nor deliverable pencil or bin; fields "Reference", "Title", "Amount", "Start", "End", "Document" ("Open contract"), "Notes" readable.
- Writes data: no
- Server rule: yes, writes 403
- Source: FE CSRContractManagementPage.jsx; FE CSRContractDetailView.jsx

### G-77 Preview as funder
- Role: CSR viewer
- Pre: GA
- Steps:
  1. On `/csr/<GA id>` click "Preview as funder".
  2. Click "Back".
- Expect: `/csr/<GA id>/funder-preview` shows the funder portal for GA under the banner "Preview — this is what the funder of Khelo Girls 2026 sees" with a "Back" button; Back returns to `/csr/<GA id>`. Content follows funder rules (visible activities, reports, deliverables only; certificate only when Closed).
- Writes data: no
- Server rule: yes, GET `/api/csr/projects/<id>/funder-view/` (csr view; CSR_CLIENT refused)
- Source: FE CSRProjectDetailPage.jsx:874-879; FE components/client/FunderPreviewPage.jsx; BE csr/views.py:297-303

---

## F. Athletes tab

### G-78 Add an athlete by hand
- Role: CSR editor
- Pre: GA
- Steps:
  1. Tab "Athletes (0)", read the empty state, click "Add Athlete".
  2. Click "Add Athlete" in the dialog with "Full Name" blank; then again with only spaces in it.
  3. "Full Name" = "Manpreet Singh", "Date of Birth (DOB)" = 2010-06-15, "Category" = "U17", "Status" = "Participated".
  4. Click "Add Athlete".
- Expect: empty state "No athletes added yet"; dialog title "Add Athlete" with fields "Full Name", "Jersey Number", "Date of Birth (DOB)", "Age", "Category", "Gender", "Position", "City", "Status", "School / Club / Academy", "Notes"; step 2 blank: the browser's own required-field prompt on the field (the input is `required`, so the app's message is never reached); only spaces: "Full name is required."; nothing is sent either way; step 4 toast "Athlete added successfully."; row appears with pill "Participated"; footer "Showing 1 of 1 athlete scouted on this project". Columns "#", "Athlete", "Category / Age / Gender", "Position", "City / Club", "Status", "Manage".
- Writes data: yes
- Server rule: yes, POST `/api/csr/athletes/` csr edit
- Source: FE CSRProjectDetailPage.jsx:545-621, 1444-1723

### G-79 Duplicate athlete refused
- Role: CSR editor
- Pre: Manpreet Singh with DOB 2010-06-15 on GA
- Steps:
  1. "Add Athlete" with the same name and DOB; Save.
- Expect: dialog stays with "fullName: Manpreet Singh is already registered for this project with this date of birth."
- Writes data: no
- Server rule: yes, 400
- Source: FE CSRProjectDetailPage.jsx:616-618; BE csr/serializers.py (CSRAthleteSerializer validate)

### G-80 Edit and delete an athlete
- Role: CSR editor
- Pre: an athlete
- Steps:
  1. Open the athlete for edit, change Status to "Shortlisted", click "Update Athlete".
  2. Click its delete button, then "Delete".
- Expect: dialog title "Edit Athlete"; button "Saving..." then toast "Athlete updated successfully."; pill "Shortlisted"; delete dialog "Delete athlete" / `Delete athlete "<name>"?`; toast "Athlete deleted.".
- Writes data: yes
- Server rule: yes, PUT/DELETE csr edit
- Source: FE CSRProjectDetailPage.jsx:565-582, 693-706

### G-81 Download the Excel template
- Role: CSR editor
- Pre: GA
- Steps:
  1. Tab "Athletes", click "Download template".
- Expect: file `athletes-template.xlsx` with sheets "Athletes" and "Allowed values".
- Writes data: no
- Server rule: no
- Source: FE utils athleteImport.js; FE CSRProjectDetailPage.jsx:654-660

### G-82 Upload a clean Excel file and add the athletes
- Role: CSR editor
- Pre: GA with Manpreet Singh listed; a file with 3 rows: 2 new players and Manpreet Singh again (same DOB)
- Steps:
  1. Click "Upload Excel", choose the file.
  2. Click "Add 2 athletes".
- Expect: button "Checking…" while checking; dialog "Check the athletes before adding", line "Ready to add 2 · Already on this grant or repeated in the file 1 · Need fixing 0"; table "Row", "Name", "Date of birth", "Category", "Result" ("Ready" / "Already listed"), "Problems". After Add ("Adding…"): dialog closes, toast "Added 2 athletes. Skipped 1 already listed.", the list grows by 2.
- Writes data: yes (only on Add; the check is a dry run)
- Server rule: yes, POST `/api/csr/projects/<id>/athletes/bulk/` `dryRun: true` (200) then `false` (201); all or nothing
- Source: FE CSRProjectDetailPage.jsx:623-691, 1725-1793; BE csr/athlete_bulk.py; BE csr/views.py:1086-1115

### G-83 A preview with bad rows cannot be added
- Role: CSR editor
- Pre: a file with one row Category "U99", one row with no name, one good row
- Steps:
  1. "Upload Excel" with that file.
- Expect: count "Need fixing 2"; the U99 row's Problems include "Use one of U11, U13, U15, U17, U19, U21 or Senior, or leave it blank."; Result "Needs fixing"; rows needing fixes are listed first; "Add 1 athlete" is disabled. "Cancel" closes with nothing saved. A preview with 0 ready rows also keeps Add disabled.
- Writes data: no
- Server rule: yes (dry run)
- Source: FE CSRProjectDetailPage.jsx:1737-1789; BE csr/athlete_bulk.py

### G-84 File-level refusals before any upload
- Role: CSR editor
- Pre: files: one over 5 MB; one with no Full Name header; one with only a header row; one with 2001 data rows; a damaged .xlsx (cut short); a text file renamed .xlsx
- Steps:
  1. Upload each via "Upload Excel".
- Expect: an error, no request sent, respectively: "This file is larger than 5 MB. Upload a smaller file."; "No Full Name column was found. Use the template's header row."; "The file has no athlete rows."; "The file has 2001 athlete rows. Upload at most 2000 at a time."; "This file could not be read as an Excel workbook."; "No Full Name column was found. Use the template's header row." (the spreadsheet library reads plain text as a one-column sheet, so a text file gets the header message).
- Writes data: no
- Server rule: yes for row count if bypassed (400 "Send between 1 and 2000 rows.")
- Source: FE CSRProjectDetailPage.jsx:623-640; FE athleteImport.js; BE csr/athlete_bulk.py:10; BE csr/views.py:1100-1104

### G-85 The real run is refused after a clean preview
- Role: CSR editor
- Pre: a clean dry run open (G-82 step 1); intercept the `dryRun:false` call with a 400 body carrying per-row errors
- Steps:
  1. Click "Add N athletes".
- Expect: dialog stays; error "Nothing was saved. Fix the rows marked below and upload again."; rows re-marked from the reply. A 500 shows "Nothing was saved: the database refused the upload. Try again."
- Writes data: no
- Server rule: yes, nothing saved on refusal
- Source: FE CSRProjectDetailPage.jsx:679-690; BE csr/views.py:1093-1115

### G-86 More than 100 athletes are all listed
- Role: CSR viewer
- Pre: GA with 252 athletes (load by Excel upload)
- Steps:
  1. Open tab "Athletes (252)".
- Expect: tab "Athletes (252)" and footer "Showing 252 of 252 athletes scouted on this project". If any page fails the tab shows the load error, not a partial list.
- Writes data: no
- Server rule: yes, pagination 100 per page, `limit` up to 1000
- Source: FE services/allPages.js; BE csr/views.py:122-125

### G-87 Athletes tab read-only for a CSR viewer
- Role: CSR viewer
- Pre: GA with athletes
- Steps:
  1. Open tab "Athletes"; click a row.
- Expect: text "Beneficiaries and scouted football players supported under this grant."; no "Download template", "Upload Excel", "Add Athlete", edit or delete.
- Writes data: no
- Server rule: yes, athlete writes and bulk POST 403 for csr view
- Source: FE CSRProjectDetailPage.jsx:1446-1499

---

## G. Funder tab (admin roles only)

### G-88 Funder tab is offered by role, not by grant
- Role: admin, super admin, CSR editor, CSR viewer
- Pre: GA
- Steps:
  1. Open `/csr/<GA id>` as each role.
- Expect: "Funder" tab present for admin and super admin only.
- Writes data: no
- Server rule: yes, `/api/csr/clients/` and `/api/csr/branding/` answer 403 to other roles
- Source: FE CSRProjectDetailPage.jsx:286-288, 897-908; BE csr/views.py:43-49

### G-89 Funder tab content for one grant
- Role: admin
- Pre: GA with one funder login; a login of another grant that has GA added under "Other years"; branding for GA
- Steps:
  1. Open tab "Funder".
- Expect: heading "Funder logins", text "The read-only logins that sign in to this grant.", button "Onboard Funder"; only GA's logins, each a stacked card with the onboarded date, name, email, grant and portal link (the column headings are hidden here: the table stacks when its box is under 1010px wide), and "Copy link" (aria "Copy portal link for <email>"), "Other years", "Reset password", "Revoke". Section "Also open this grant as another year" lists the other login read-only as "Signs in to <grant>". Below, "Portal branding" for GA only. With no login: "No funder login on this grant yet". With no branding: "No branding for this grant yet" and "New". Onboarding the first login creates the branding by itself; with a login whose branding was deleted: "No portal link. Set it up under Portal branding below."
- Writes data: no
- Server rule: yes (admin role)
- Source: FE CSRGrantFunderTab.jsx; FE CSRClientsPage.jsx; FE CSRBrandingPage.jsx

### G-90 Onboard a funder from the grant's Funder tab
- Role: admin
- Pre: GA
- Steps:
  1. Tab "Funder", click "Onboard Funder".
  2. Open the project select; pick the only option (GA).
  3. Fill email and an initial password; create.
- Expect: the project list offers only this grant; the new login appears in the table.
- Writes data: yes
- Server rule: yes, POST `/api/csr/clients/` admin only; duplicate email refused
- Source: FE CSRClientsPage.jsx; FE CSRProjectDetailPage.funderTab.test.jsx

### G-91 Revoke and restore a funder's access from the tab
- Role: admin
- Pre: GA with an active login
- Steps:
  1. Click "Revoke", confirm.
  2. Click "Restore", confirm.
- Expect: dialog "Revoke portal access"; row shows pill "Revoked" and a "Restore" button; after restore the pill is gone.
- Writes data: yes
- Server rule: yes, PATCH `/api/csr/clients/<id>/access/` admin only
- Source: FE CSRClientsPage.jsx; BE csr/views.py




## Extra fixtures for sections H and I

- PR3 at status "Sent to Accounts", PR4 at "Payment Bounced", both untagged. PR1 ("Payment Done") has payment_date 2026-06-10; PR5 at "Payment Done" with payment_date 2026-03-15 (before GA starts). PR2, PR3, PR4 have no payment_date and invoice_date 2026-06-01 (inside GA's period), because a payment-linked tag is dated payment_date, then invoice_date (BE csr/certificate_rules.py:87-96).
- Role "leftover-certificate user": CSR_OPS holding only a stored `csr_certificate` row and NO `csr` grant. Since D-045 that row gates nothing (it was the "finance" user before).
- Role "trials viewer": `trials` can_view only.
- Unless a case says otherwise, no CSR activity or athlete points at C1, C2 or C3, and no REP is assigned to them.
- Expense-form messages reach the screen through `apiService.request` (FE services/api.js:152-170): a DRF field error reads `<field>: <text>`, a `validate()` error reads `non_field_errors: <text>`, a 409 with `detail` reads the detail alone.

---

## H. Utilisation, expenses and certificate

Since D-045 (12 Dec 2026) tagging and untagging happen only on the grant, by users with the `csr` edit grant, and the separate `csr_certificate` permission gates nothing; reading the tab, Work Utilisation and the certificate needs csr view. No screen tags a TTA payment any more: a payment tag is made through the API (the CSR expense form records a typed figure only).

### G-92 Utilisation tab on a Live grant with no expenses
- Role: CSR editor
- Pre: GA (Active), no expense tags
- Steps:
  1. Open `/csr/<GA id>`; click tab "Utilisation".
- Expect: box labelled "Certificate type" with help "Optional. For example Final / Closure. Printed on the Utilisation Certificate."; green alert "Figures update as expenses are tagged and payments complete." with chip "Live"; line "Sanctioned: ₹10,00,000 · Utilised: ₹0"; buttons "Tag Expense" and "Generate Certificate" (disabled); table header "Amount", "Payment", "Note", "Counted"; empty state "No expenses tagged yet"; no footer count.
- Writes data: no
- Server rule: yes, GET `/api/csr/expense-tags/?project=<id>` needs csr view (module `csr` since D-045)
- Source: FE components/csr/CSRProjectDetailPage.jsx:285-290, 903, 1262-1430; FE csrContractRules.js:92-115; BE csr/views.py (CSRExpenseTagViewSet)

### G-93 What a CSR viewer and a CSR editor see on the Utilisation tab
- Role: CSR viewer, then CSR editor
- Pre: GA with one manual expense tag of 5000 (G-99)
- Steps:
  1. Open `/csr/<GA id>`, tab "Utilisation".
  2. Click "Generate Certificate".
  3. As the CSR viewer, API: POST a manual tag to GA, and DELETE the existing tag.
- Expect: tab "Utilisation" is present for both; the tag row is listed ("₹5,000", "Manual", note, pill "Counted"). CSR viewer: NO "Tag Expense" button and NO bin on the row; the certificate type shows as text (the saved value or "Not set"). CSR editor: "Tag Expense" and a bin on the row (aria-label "Remove tag Manual", title "Remove tag"), and the editable certificate type box. "Generate Certificate" is enabled and downloads the PDF for both. Step 3: both 403 `You do not have permission to perform this action on this module.`; the tag stays.
- Writes data: no
- Server rule: yes, GET expense-tags and GET `/api/csr/projects/<id>/utilisation-certificate/` 200 with csr view; POST and DELETE expense-tags need csr edit (D-045)
- Source: FE CSRProjectDetailPage.jsx:285-290, 1279-1297, 1352-1357, 1406-1416; BE csr/views.py (CSRExpenseTagViewSet; UtilisationCertificateView `permission_module = 'csr'`); BE permissions/registry.py:28-32

### G-94 Certificate type saves when the box is left
- Role: CSR editor
- Pre: GA (Active), certificate type empty
- Steps:
  1. Tab "Utilisation"; type "Final" in "Certificate type"; press Enter (or click elsewhere).
  2. Clear the box; leave it.
  3. Close GA (G-41), reopen the tab.
- Expect: step 1 toast "Certificate type saved."; step 2 toast "Certificate type cleared."; nothing else on the grant changes (PATCH only). Step 3: label reads "Certificate type for the next issue", help "Changing this does not alter the issued version; it applies when the certificate is issued again."; editing it still saves, and the frozen PDF keeps the type it was frozen with. A CSR viewer sees plain text, "Not set" when empty.
- Writes data: yes
- Server rule: yes, PATCH `/api/csr/projects/<id>/` `{utilisationType}` needs csr edit; max 255 chars; allowed on a Closed grant, snapshot untouched
- Source: FE CSRProjectDetailPage.jsx:771-805, 1274-1303; BE csr/serializers.py:244-245; BE csr/certificate.py:83-91

### G-95 Work Utilisation page lists every grant with both figures
- Role: CSR viewer
- Pre: GA (Active) with a 5000 manual tag and PR2 (Draft) tagged; GB (Active, no tags); GC (Closed, Frozen v1)
- Steps:
  1. Open `/csr/utilisation` (dashboard button "Utilisation").
- Expect: heading "Work Utilisation", text "Every grant, with what has actually been spent against it. Only expenses whose payment has completed are counted — anything tagged but still in flight is shown separately, never folded into the total."; strip "Utilised" (sum of server totals) with note "of ₹<sum> sanctioned across 3 grants", "Sanctioned" with "across every grant in view", and "Not counted" "₹<PR2 gross>" with "1 expense tagged, payment not yet complete" (the "Not counted" stat is absent when nothing is excluded). Table columns "Funder", "Utilised", "Not counted", "Grant", "Certificate". GA row: "Acme Foundation", "₹5,000", PR2's gross, "Khelo Girls 2026", pill "Live". GC row pill "Frozen · v1" and its figures are the frozen snapshot. Closed grants are included (unlike the dashboard tiles).
- Writes data: no
- Server rule: yes, one GET `/api/csr/projects/<id>/utilisation-certificate/` per grant; Closed grant answers its snapshot
- Source: FE components/csr/CSRUtilisationPage.jsx:80-101, 111-120, 141-238, 247-301; BE csr/views.py:1062-1074

### G-96 Work Utilisation row detail and opening the grant
- Role: CSR viewer
- Pre: as G-95; GA also has PR5 tagged (Payment Done, dated before GA starts)
- Steps:
  1. On GA's row click the chevron (aria-label "Show certificate figures for Khelo Girls 2026").
  2. Click the chevron again (aria-label now "Hide certificate figures for Khelo Girls 2026").
  3. Click the row itself.
- Expect: step 1 opens "Sanctioned" "₹10,00,000", "Against sanction" "0.5%" (utilised / sanctioned, one decimal; " — over sanction" appended above 100%; "No sanctioned amount recorded" when 0), "Not counted" "₹<x> across 1 expense", "Line items on the certificate" "1", "TTA project" "IKF Trials · Season 6" ("Not linked yet" for GB), "Outside the grant period" "1 tagged expense is not included (2026-04-01 to 2027-03-31)" ("None" when zero). Several rows can be open at once. Step 3 goes to `/csr/<GA id>` on tab "Utilisation".
- Writes data: no
- Server rule: no
- Source: FE CSRUtilisationPage.jsx:248-366; BE csr/certificate.py:54-61, 100-102

### G-97 Work Utilisation search, paging and failure states
- Role: CSR viewer
- Pre: 7 grants; one grant whose certificate request fails (intercept its utilisation-certificate GET with 500)
- Steps:
  1. Open `/csr/utilisation`; read the footer; click "Next", then "Previous".
  2. Type "Acme" in "Search grant or funder".
  3. Type "zzz".
  4. Open the failing grant's row detail.
- Expect: 5 rows a page; footer "Showing 1-5 of 7 grants", "Page 1 of 2", "Showing 6-7 of 7 grants" on page 2. Search matches grant name, funder or TTA project and resets to page 1; footer reads "Showing 1 of 1 matching, of 7 grants". Step 3: "No grants match" / "Clear the search." (With no grants at all: "No grants yet" / "A utilisation certificate is drawn from the payments tagged to a grant.") Step 4: the failing row shows "Unavailable" and "—", detail "Figures are unavailable for this grant."; the rest of the page still loads. Strip totals cover the whole filtered set, not only the page.
- Writes data: no
- Server rule: no
- Source: FE CSRUtilisationPage.jsx:52-55, 84-91, 103-135, 240-246, 280-285, 306-310, 371-406

### G-98 Tag Expense opens the form; the form needs a grant
- Role: CSR editor
- Pre: GA (Active)
- Steps:
  1. On `/csr/<GA id>` tab "Utilisation" click "Tag Expense".
  2. Click the breadcrumb "Grant".
  3. Open `/csr/expenses/new` with no `project` parameter; click "Back to projects".
- Expect: step 1 lands on `/csr/expenses/new?project=<GA id>`: breadcrumb "Grant / Tag an Expense", heading "Tag an expense", text "This records a typed figure."; fields "Amount (₹) *", "Expense Date *" (help "When the money was spent. The certificate files it under this date."), "Note (optional)"; buttons "Cancel" and "Tag". There is no way to pick a payment here, and no text sends the user to TTA Payments (D-045). Step 2 returns to `/csr/<GA id>` on tab "Utilisation". Step 3: "No grant selected", "An expense tag has to belong to a grant. Open it from the grant's Utilisation tab."; the button goes to `/csr/projects`.
- Writes data: no
- Server rule: no
- Source: FE CSRProjectDetailPage.jsx:1352-1357; FE CSRExpenseTagFormPage.jsx:84-90, 129-141, 157-200; FE App.js:277-282

### G-99 Tag a manual expense
- Role: CSR editor
- Pre: GA (Active, 2026-04-01 to 2027-03-31), no tags
- Steps:
  1. Open `/csr/expenses/new?project=<GA id>`.
  2. "Amount (₹)" = 5000, "Expense Date" = 2026-05-01, "Note (optional)" = "Kit for Jaipur camp"; click "Tag".
- Expect: button reads "Saving…" while the request runs; lands on `/csr/<GA id>` tab "Utilisation" with toast "Expense tagged."; row "₹5,000", "Manual", "Kit for Jaipur camp", pill "Counted"; line "Sanctioned: ₹10,00,000 · Utilised: ₹5,000"; footer "Showing 1 of 1 expense tagged to this grant"; "Generate Certificate" now enabled. Work Utilisation shows ₹5,000 for GA.
- Writes data: yes (CSRExpenseTag with manual_amount 5000, expense_date 2026-05-01, tagged_by = user)
- Server rule: yes, POST `/api/csr/expense-tags/` `{paymentId: null, manualAmount, expenseDate, note, projectId}` needs csr edit; 201
- Source: FE CSRExpenseTagFormPage.jsx:92-128; FE CSRProjectDetailPage.jsx:1330-1333, 1381-1430; BE csr/views.py (CSRExpenseTagViewSet); BE csr/certificate_rules.py:21-23

### G-100 Expense form refuses a missing amount, a zero or negative amount, and a missing date
- Role: CSR editor
- Pre: GA
- Steps:
  1. On `/csr/expenses/new?project=<GA id>` click "Tag" with everything blank.
  2. Amount = 0, click "Tag". Then Amount = -500, click "Tag".
  3. Amount = 500, leave "Expense Date" blank, click "Tag".
- Expect: step 1 under Amount "Enter an amount"; step 2 "The expense amount must be more than ₹0." for both; step 3 under the date "Enter the date this expense was incurred". No request is sent in any step; typing in the field clears its message.
- Writes data: no
- Server rule: yes (API only): POST with `manualAmount` 0 or negative answers 400 `manualAmount: The expense amount must be more than ₹0.`; more than 12 digits or 2 decimals refused by the DecimalField
- Source: FE CSRExpenseTagFormPage.jsx:88-103, 156-181; BE csr/serializers.py:973-976, 1114-1117

### G-101 Expense date outside the grant period
- Role: CSR editor
- Pre: GA (2026-04-01 to 2027-03-31); GB (no dates)
- Steps:
  1. On `/csr/expenses/new?project=<GA id>` set Amount 500, Expense Date 2026-03-31.
  2. Click "Tag".
  3. Change the date to 2027-03-31; click "Tag".
  4. On `/csr/expenses/new?project=<GB id>` tag 500 dated 2020-01-01.
- Expect: step 1 the date help turns red: "The expense date must fall within the grant period (2026-04-01 to 2027-03-31)."; step 2 sends nothing. Step 3 saves (both bounds inclusive). Step 4 saves (an undated grant accepts any date).
- Writes data: yes (steps 3, 4)
- Server rule: yes, the same rule server-side: 400 `expenseDate: The expense date must fall within the grant period (2026-04-01 to 2027-03-31).` (an unset bound prints "open")
- Source: FE CSRExpenseTagFormPage.jsx:16-25, 72-78, 103; BE csr/serializers.py:1086-1112; BE csr/tests.py:2755-2801 (ExpenseDateWithinGrantTests)

### G-102 Only csr edit reaches the expense form
- Role: CSR editor; CSR viewer; leftover-certificate user
- Pre: GA
- Steps:
  1. As CSR editor type `/csr/expenses/new?project=<GA id>`.
  2. As CSR viewer, same URL.
  3. As the leftover-certificate user, same URL.
- Expect: step 1 the form opens (heading "Tag an expense"): csr edit is the whole requirement since D-045. Step 2 shows the CSR no-edit page "You can view CSR, but not change it" / "Ask an admin for edit access to make this change." with "Go back". Step 3 goes to `/unauthorized` (no csr view; the stored csr_certificate row gates nothing).
- Writes data: no
- Server rule: yes, POST expense-tags is 403 `You do not have permission to perform this action on this module.` for the CSR viewer and the leftover-certificate user
- Source: FE App.js:277-282; FE auth/GrantedRoute.jsx:52-56; FE CSRNoEditAccess.jsx:7-18; BE permissions/registry.py:28-32

### G-103 API: exactly one funding source, and no typed date beside a payment
- Role: CSR editor (API)
- Pre: GA; PR3 untagged
- Steps:
  1. POST `/api/csr/expense-tags/` `{projectId: GA, paymentId: PR3, manualAmount: "100"}`.
  2. POST `{projectId: GA}` (neither source).
  3. POST `{projectId: GA, paymentId: PR3, expenseDate: "2026-05-01"}`.
  4. POST `{projectId: <deleted grant id>, manualAmount: "100"}`.
- Expect: 1 and 2: 400 `non_field_errors: Provide exactly one funding source: a linked payment OR a manual amount.` 3: 400 `non_field_errors: A tagged payment already carries its own date, so an expense date cannot be set here. Clear it, or tag a manual amount instead.` 4: 400 `projectId: Invalid pk "<id>" - object does not exist.` (deleted grants are not offered). Nothing is written.
- Writes data: no
- Server rule: yes (API only)
- Source: BE csr/serializers.py:968, 1056-1081; BE csr/live.py:11-12

### G-104 REMOVED (D-045): Tag to CSR from TTA Payments warns on an unpaid payment
- Role: none
- Pre: none
- Steps:
  1. Nothing to do: skip this case.
- Expect: nothing. Removed because D-045 (12 Dec 2026) took the "Tag to CSR" door out of TTA Payments, so there is no dialog to warn; how an unpaid tag reads on the grant is G-107 and G-133. The ID is kept so it is not reused.
- Writes data: no
- Server rule: no
- Source: .ai/DECISIONS.md D-045; FE components/payments/PaymentDetailDialog.jsx (button removed); FE components/payments/TagToCSRProjectDialog.jsx (deleted)

### G-105 A tagged TTA payment on the grant's Utilisation tab
- Role: CSR editor (the tag through the API: since D-045 no screen picks a payment)
- Pre: PR1 ("Payment Done", payment_date 2026-06-10) untagged; GA
- Steps:
  1. POST `/api/csr/expense-tags/` `{projectId: GA, paymentId: PR1, note: "Coach fees June"}`.
  2. Open `/csr/<GA id>` tab "Utilisation".
- Expect: step 1 201. Step 2: row with PR1's gross amount, "Payment", "Coach fees June", pill "Counted"; the vendor name and request number are NOT shown on the CSR side; Utilised includes PR1. The tag is stored with the payment, no manual amount and no expense date.
- Writes data: yes (CSRExpenseTag with payment = PR1, no manual_amount, no expense_date)
- Server rule: yes, POST `/api/csr/expense-tags/` `{projectId, paymentId, note}` needs csr edit; 201
- Source: BE csr/serializers.py (CSRExpenseTagSerializer); BE csr/certificate_rules.py:21-26; FE CSRProjectDetailPage.jsx:1381-1420

### G-106 A payment can be tagged to only one grant
- Role: CSR editor (API)
- Pre: PR1 tagged to GA (G-105); GB Active
- Steps:
  1. POST `/api/csr/expense-tags/` `{projectId: GB, paymentId: PR1}`.
- Expect: 400 `paymentId: This payment is already tagged to "Khelo Girls 2026". A payment may be tagged to only one CSR project.` (no 500). The TTA Payments "Already tagged to ..." dialog step was removed with the door (D-045).
- Writes data: no
- Server rule: yes, 400 (also a OneToOne unique index on the payment)
- Source: BE csr/serializers.py (CSRExpenseTagSerializer, already-tagged check)

### G-107 Only "Payment Done" counts; other statuses are listed, not counted
- Role: CSR editor
- Pre: GA with tags: manual 5000 (in period), PR1 ("Payment Done"), PR2 ("Draft"), PR3 ("Sent to Accounts"), PR4 ("Payment Bounced")
- Steps:
  1. Open `/csr/<GA id>` tab "Utilisation".
  2. In TTA, move PR2 to "Payment Done"; come back to the tab (reload).
- Expect: pills: manual "Counted", PR1 "Counted", PR2 "Draft", PR3 "Sent to Accounts", PR4 "Payment Bounced"; amounts show the face value even when not counted. "Utilised" = 5000 + PR1 gross. Caption "3 tagged expenses are not counted — 3 where the payment has not completed." Step 2: PR2 reads "Counted", Utilised grows by PR2's gross, caption "2 tagged expenses are not counted — …". The certificate and Work Utilisation agree with the tab ("Not counted" lists PR2, PR3, PR4 in step 1).
- Writes data: no (step 2 is a TTA write outside this case)
- Server rule: yes, `counts_toward_certificate`: manual always; payment only at "Payment Done"; others go to `excludedItems` with their status, whatever their date (D-047, G-133)
- Source: FE CSRProjectDetailPage.jsx:94-99, 721-739, 1349-1354, 1403-1408; BE csr/certificate_rules.py:13-35; BE csr/certificate.py:74-81; BE csr/tests.py:1011-1066 (CertificatePaymentStatusTests)

### G-108 A tagged expense dated outside the grant period
- Role: CSR editor
- Pre: GA (2026-04-01 to 2027-03-31) with PR5 tagged ("Payment Done", payment_date 2026-03-15) and the 5000 manual tag
- Steps:
  1. Open `/csr/<GA id>` tab "Utilisation"; hover PR5's pill.
  2. Click "Generate Certificate".
- Expect: PR5's pill "Outside period", hover title "Dated 2026-03-15, outside the grant period (2026-04-01 to 2027-03-31), so it is not on the Utilisation Certificate."; caption "1 tagged expense is not counted — 1 dated outside the grant period."; Utilised = 5000 only. PDF: line "1 tagged expense(s) fall outside this period and are not included." and PR5 is not a line. The payment could still be tagged (the period rule does not refuse a payment tag). The period test applies to paid tags only; an unpaid one outside the period is G-133 (D-047).
- Writes data: no
- Server rule: yes, a payment tag is dated payment_date, else invoice_date, else the tag's creation date; outside the period counts in `outOfPeriodCount`
- Source: FE CSRProjectDetailPage.jsx:101-111, 728-739, 1403-1408; FE utils/certificatePdf.js:195-197; BE csr/certificate_rules.py:87-118; BE csr/certificate.py:54-61; BE csr/tests.py:2807 (payment outside period still tags)

### G-109 A CSR editor removes an expense tag
- Role: CSR editor
- Pre: GA (Active) with the 5000 manual tag and PR1 tagged
- Steps:
  1. Tab "Utilisation"; on the manual row click the bin (aria-label "Remove tag Manual", title "Remove tag").
  2. Read the dialog; click "Cancel"; click the bin again and click "Remove".
  3. Repeat on PR1's row (aria-label "Remove tag Payment").
  4. API: tag PR1 to GA again.
- Expect: dialog "Remove expense tag", text "Remove this expense tag?", buttons "Cancel" / "Remove"; Cancel leaves the row; after Remove a toast "Expense tag removed." and the list reloads without the row; Utilised drops. Step 4: 201, PR1 is free to tag again.
- Writes data: yes (hard delete of the tag row)
- Server rule: yes, DELETE `/api/csr/expense-tags/<id>/` 204 with csr edit (D-045; before it, super admin only)
- Source: FE CSRProjectDetailPage.jsx:285, 527-540, 1406-1416; BE permissions/registry.py:32

### G-110 Csr view alone cannot remove a tag
- Role: CSR viewer; ADMIN without a csr row (csr view from the role, D-046)
- Pre: GA with a manual tag
- Steps:
  1. Open tab "Utilisation".
  2. API: DELETE `/api/csr/expense-tags/<id>/`.
- Expect: both see the tab and the row, with no bin on any row and no "Tag Expense"; the API answers 403 `You do not have permission to perform this action on this module.` and the tag stays.
- Writes data: no
- Server rule: yes, DELETE needs csr edit + can_delete
- Source: FE CSRProjectDetailPage.jsx:285, 1406-1416; BE permissions/rules.py:29-30; BE permissions/enforcement.py (ROLE_IMPLIED_VIEW)

### G-111 Generate Certificate is disabled until there is an expense
- Role: CSR editor
- Pre: GA with no tags
- Steps:
  1. Tab "Utilisation"; try "Generate Certificate".
  2. Tag one manual expense (G-99); come back.
- Expect: step 1 the button is disabled; step 2 it is enabled. The rule is "any tag exists", not "any counted tag": a grant whose only tag is PR2 (Draft) also enables it and the PDF shows Total Utilised "INR 0.00" with no line rows except the placeholder "No expenses are recorded against this grant.". A Closed grant's frozen certificate downloads even with no tags (G-134).
- Writes data: yes (step 2)
- Server rule: no (client-side enablement)
- Source: FE CSRProjectDetailPage.jsx:1362-1367; FE utils/certificatePdf.js:139-145

### G-112 Generate Certificate downloads the server's figures as a PDF
- Role: CSR editor
- Pre: GA (Active) with certificate type "Final", manual 5000 dated 2026-05-01 note "Kit", PR1 tagged (Payment Done), PR2 tagged (Draft)
- Steps:
  1. Tab "Utilisation"; click "Generate Certificate".
  2. Intercept the certificate GET and change `totalUtilised` to "1"; click again.
- Expect: one GET `/api/csr/projects/<GA id>/utilisation-certificate/`; file `utilisation_certificate_Khelo_Girls_2026_<GA id>_v0.pdf`; lines "Utilisation Certificate", "Certificate type: Final", "Project: Khelo Girls 2026", "Client / Funder: Acme Foundation", "Sanctioned: INR 10,00,000.00", "Total Utilised: INR <5000 + PR1>", "Period: 2026-04-01 to 2027-03-31", "Live — figures may still change"; table "Date", "Source", "Note", "Amount" with rows for the manual ("2026-05-01", "Manual", "Kit") and PR1 ("2026-06-10", "Payment"); PR2 is not a line; no vendor name, no request number. Step 2: the PDF prints "INR 1.00", proving the browser does not re-sum. If the GET fails: error toast with the message, fallback "Could not generate certificate.". Typing a certificate type and clicking Generate straight away waits for the type save first.
- Writes data: no
- Server rule: yes, totals computed server-side by `build_certificate`; GET needs csr view
- Source: FE CSRProjectDetailPage.jsx:757-769; FE utils/certificatePdf.js:28-35, 86-97, 114-205; BE csr/views.py:1058-1074; BE csr/certificate.py:32-106

### G-113 Closed grant: Utilisation tab is frozen
- Role: CSR editor; then super admin
- Pre: GC (Closed, Frozen v1, manual 5000 dated 2026-05-01)
- Steps:
  1. Open `/csr/<GC id>` tab "Utilisation".
  2. Click "Download Frozen Certificate".
  3. As super admin, open the same tab.
- Expect: info alert with lock icon "Figures were locked on <d Mon yyyy, hh:mm> and no longer change." and caption "This grant is Closed. Reopen it to change its expenses."; chip "Frozen · v1"; caption under the totals "Live totals. The frozen certificate reports the figures as at <same date time>."; NO "Tag Expense"; button reads "Download Frozen Certificate". Step 2: file ends `_v1.pdf`, stamp "Frozen v1 — figures as at <date time>". Step 3: super admin also gets no bin on any row. Work Utilisation shows pill "Frozen · v1" for GC.
- Writes data: no
- Server rule: yes, a Closed grant with a snapshot is served verbatim
- Source: FE CSRProjectDetailPage.jsx:741-743, 1305-1324, 1339-1343, 1357-1367, 1417; FE csrContractRules.js:89-115; FE utils/certificatePdf.js:183-190; BE csr/views.py:1066-1067

### G-114 Closed grant: the API refuses every expense write
- Role: CSR editor; super admin for the delete
- Pre: GC (Closed) with a manual tag; GA (Active) with a manual tag; PR3 untagged
- Steps:
  1. POST `/api/csr/expense-tags/` `{projectId: GC, manualAmount: "100"}`.
  2. POST `{projectId: GC, paymentId: PR3}`.
  3. PATCH GC's tag `{note: "changed"}`; PATCH GC's tag `{projectId: GA}`; PATCH GA's tag `{projectId: GC}`.
  4. As super admin DELETE GC's tag.
- Expect: every call 409 with body `{"detail": "This grant is Closed and its certificate is frozen. Reopen the grant to change its expenses.", "code": "grant_closed"}`; nothing changes; the closed check runs before any other validation.
- Writes data: no
- Server rule: yes, 409 `grant_closed`
- Source: BE csr/serializers.py:949-964, 1050-1055; BE csr/views.py:653-655; BE csr/test_closed_grant_expenses.py:70-112

### G-115 Expense form opened by URL on a Closed grant
- Role: CSR editor
- Pre: GC (Closed)
- Steps:
  1. Type `/csr/expenses/new?project=<GC id>`.
  2. Click "Back to grant".
- Expect: step 1 shows no form: heading "Expenses cannot be tagged", text "This grant is Closed and its certificate is frozen. Reopen the grant to change its expenses." and the button "Back to grant"; nothing is sent. Step 2 returns to `/csr/<GC id>` on tab "Utilisation". (The server still refuses a POST with 409 `grant_closed`, G-114.)
- Writes data: no
- Server rule: yes, 409 `grant_closed`
- Source: FE CSRExpenseTagFormPage.jsx:16-18, 84-90, 143-155; BE csr/serializers.py (GRANT_CLOSED_MESSAGE)

### G-116 Reopen takes expenses again; closing again issues v2 with them
- Role: CSR editor (to change status and to tag)
- Pre: GC (Closed, Frozen v1, total 5000)
- Steps:
  1. Edit GC, set Status "Active", Save; open tab "Utilisation".
  2. "Tag Expense": 2000 dated 2026-06-01, "Tag".
  3. Edit GC, set Status "Closed", Save; open tab "Utilisation"; "Download Frozen Certificate".
- Expect: step 1 chip "Live", alert "Reopened: figures are live again. Last frozen as v1 on <date time>; closing again issues v2.", "Tag Expense" back, button "Generate Certificate". Step 2 saves (toast "Expense tagged."). Step 3: chip "Frozen · v2", file `_v2.pdf`, Total Utilised "INR 7,000.00". (Lifecycle wording also in G-42.)
- Writes data: yes
- Server rule: yes, reopen keeps the old snapshot; re-close rebuilds it and bumps `certificate_version`
- Source: FE csrContractRules.js:92-115; BE csr/models.py:149-186; BE csr/test_closed_grant_expenses.py:137-143; BE csr/tests.py:1818-1840

### G-117 Certificate drift warning after a tagged payment bounces
- Role: CSR editor
- Pre: GA with PR1 tagged (Payment Done); close GA (Frozen v1 includes PR1); then in TTA mark PR1 "Payment Bounced"
- Steps:
  1. Open `/csr/<GA id>` tab "Utilisation".
  2. Reopen GA and close it again; reload the tab.
- Expect: step 1 a warning under the frozen alert: "Since this certificate was frozen, the grant's expenses have changed (for example a payment bounced). Reopen and close the grant to issue a corrected certificate."; the frozen PDF still shows PR1 (v1 unchanged); live line "Utilised" no longer includes PR1 and PR1's pill reads "Payment Bounced". Step 2: chip "Frozen · v2" and the warning is gone. Not shown on an Active grant, nor on the grants list payload.
- Writes data: yes (step 2)
- Server rule: yes, detail serializer `certificateDrift` = Closed AND live total differs from the snapshot total
- Source: FE CSRProjectDetailPage.jsx:1325-1330; BE csr/serializers.py:479-487; BE csr/certificate.py:109-121; BE csr/test_closed_grant_expenses.py:146-181

### G-118 Drift also appears when a Draft payment completes after close
- Role: CSR editor
- Pre: GA with PR2 tagged (Draft); close GA (v1 total excludes PR2); then in TTA move PR2 to "Payment Done"
- Steps:
  1. Open `/csr/<GA id>` tab "Utilisation".
- Expect: the same drift warning as G-117; PR2's pill now "Counted"; the frozen certificate still excludes PR2 until reopen and close.
- Writes data: no
- Server rule: yes, any difference in total sets `certificateDrift`
- Source: BE csr/certificate.py:109-121; FE CSRProjectDetailPage.jsx:1325-1330

### G-119 A leftover csr_certificate row gives no CSR access
- Role: leftover-certificate user (CSR_OPS holding only a stored `csr_certificate` row)
- Pre: GA; PR1 untagged
- Steps:
  1. Open `/csr/utilisation` and `/csr/<GA id>`.
  2. API: GET `/api/csr/expense-tags/?project=<GA id>`, GET `/api/csr/projects/<GA id>/utilisation-certificate/`, POST `/api/csr/expense-tags/` `{projectId: GA, paymentId: PR1}`.
  3. API: GET `/api/permissions/me/`.
- Expect: step 1 both go to `/unauthorized`. Step 2: all three 403 `You do not have permission to perform this action on this module.`; nothing is written. Step 3: `grants` has no `csr_certificate` key.
- Writes data: no
- Server rule: yes, `csr_certificate` left the registry (D-045): a stored row gates nothing and is not reported
- Source: BE permissions/registry.py:28-32; BE permissions/views.py:83-90; FE App.js:277-282, 335-339

### G-120 Funder and unauthorised callers cannot reach expenses or the internal certificate
- Role: funder (CSR_CLIENT); a user with no csr grant
- Pre: GA with tags
- Steps:
  1. GET `/api/csr/expense-tags/?project=<GA id>` and `/api/csr/projects/<GA id>/utilisation-certificate/` as each.
- Expect: 403 for both users on both endpoints (the funder reads only its own frozen certificate through the client portal, G-42).
- Writes data: no
- Server rule: yes, `ModulePermission` refuses external clients before any grant lookup
- Source: BE permissions/enforcement.py:58-70; BE csr/views.py:1058-1060

### G-133 An unpaid tag dated outside the grant period reads as not paid
- Role: CSR editor
- Pre: GA (2026-04-01 to 2027-03-31); PR6 at "Draft" with no payment_date and invoice_date 2026-03-01 (before GA starts), tagged to GA through the API
- Steps:
  1. Open `/csr/<GA id>` tab "Utilisation".
  2. Open `/csr/utilisation`; open GA's row detail. Read the certificate API.
  3. In TTA move PR6 to "Payment Done"; reload the tab.
- Expect: step 1 PR6's pill reads "Draft" (not "Outside period"); caption "1 tagged expense is not counted — 1 where the payment has not completed."; "Utilised: ₹0". Step 2: "Not counted" "₹<PR6> across 1 expense", "Outside the grant period" "None"; the certificate lists PR6 in `excludedItems` with status "Draft" and `outOfPeriodCount` is 0. Step 3: once paid, the period applies: pill "Outside period" with the title "Dated 2026-03-01, outside the grant period (2026-04-01 to 2027-03-31), so it is not on the Utilisation Certificate.", caption "1 tagged expense is not counted — 1 dated outside the grant period.", `excludedItems` empty and `outOfPeriodCount` 1.
- Writes data: yes (step 3 is a TTA write)
- Server rule: yes, `build_certificate` tests the payment status before the period (D-047), so the tab and the certificate give the same reason
- Source: BE csr/certificate.py:54-82; FE CSRProjectDetailPage.jsx:94-111, 720-737; FE CSRUtilisationPage.jsx:325-356

### G-134 A Closed grant with no expenses downloads its frozen certificate
- Role: CSR editor
- Pre: a grant with no expense tags, then Closed (frozen v1 with a ₹0 total)
- Steps:
  1. Open `/csr/<id>` tab "Utilisation".
  2. Click "Download Frozen Certificate".
- Expect: "No expenses tagged yet"; the button "Download Frozen Certificate" is enabled; the file ends `_v1.pdf` and reads "Total Utilised: INR 0.00".
- Writes data: no
- Server rule: yes, the snapshot is served while the grant is Closed
- Source: FE CSRProjectDetailPage.jsx:1358-1363; BE csr/models.py (CSRProject.save freezes on close)

### G-135 Utilisation tab when the expense list fails to load
- Role: CSR editor
- Pre: GA with a 5000 manual tag; the browser answers GET `/api/csr/expense-tags/?project=<GA id>` with 500
- Steps:
  1. Open `/csr/<GA id>` tab "Utilisation".
  2. Let the request through again; click "Retry".
- Expect: step 1 a red alert "Could not load expense tags." with "Retry"; the line reads "Sanctioned: ₹10,00,000" with no "Utilised"; no "No expenses tagged yet"; "Generate Certificate" stays enabled (the certificate is the server's figures, not this list). Step 2: the row "₹5,000" and "Utilised: ₹5,000".
- Writes data: no
- Server rule: no
- Source: FE CSRProjectDetailPage.jsx:413-425, 836-843, 1328-1333, 1358-1367

---

## I. TTA side: removing a trial city or trial that CSR uses

Rule in one line: CSR never blocks TTA (D-022). A removal that would take a city off CSR records answers 409 `csr_in_use` and is only asked about; resending with `confirmCsr=true` removes it exactly as before. CSR use = a live (not deleted) grant holding the city, or a live grant's activity or athlete pointing at it (BE trials/csr_use.py:30-58).

### G-121 Removing a city CSR uses asks first, in plain words
- Role: trials editor
- Pre: GA holds C1 ("Jaipur, Rajasthan"); no CSR activity or athlete on C1; no REP assigned to Jaipur
- Steps:
  1. Open `/trials/<T1 id>`; on Jaipur's row click the bin (tooltip "Remove", aria-label "Remove city").
  2. In "Remove Region?" read the text; click "Remove".
- Expect: step 2 first dialog text "Remove Jaipur from this project? This does not affect other projects." with "Cancel" / "Remove" (button reads "Removing..." while sending). The server answers 409; that dialog closes and a second dialog opens: title "Used in CSR", message "This city is used in CSR: 1 grant (Khelo Girls 2026), 0 activities, 0 athletes. Removing it takes it off those records.", buttons "Cancel" / "Remove anyway". Jaipur is still listed.
- Writes data: no
- Server rule: yes, DELETE `/api/trials/<id>/cities/<code>/` 409 `{code: "csr_in_use", detail: "...", csrUse: {grants: [{id, name}], activities: 0, athletes: 0}}`
- Source: FE components/trials/ProjectDashboard.jsx:415-434, 904-920, 1165-1201; FE components/trials/CsrInUseDialog.jsx:7-28; BE trials/views.py:316-361; BE trials/csr_use.py:61-102

### G-122 Cancel in "Used in CSR" keeps the city
- Role: trials editor
- Pre: as G-121, the "Used in CSR" dialog open
- Steps:
  1. Click "Cancel".
- Expect: both dialogs are closed; no further request is sent; Jaipur stays on the trial; GA still lists Jaipur under "Cities this grant funds: Jaipur".
- Writes data: no
- Server rule: no
- Source: FE ProjectDashboard.jsx:205-208, 1196-1201; FE ProjectDashboard.csrInUse.test.jsx:76

### G-123 "Remove anyway" removes the city and CSR loses it
- Role: trials editor, then CSR editor
- Pre: GA holds C1 and C2; a GA activity with city C1 and venue "Sawai Mansingh Stadium"; as G-121 up to the "Used in CSR" dialog
- Steps:
  1. Click "Remove anyway".
  2. As CSR editor open `/csr/<GA id>` (Overview) and tab "Activities".
  3. Open `/csr/projects/<GA id>/edit` and read the city list.
- Expect: step 1 sends the DELETE again with `?confirmCsr=true`; buttons are busy while it runs; toast "Region removed"; Jaipur leaves the trial. Step 2: "Cities this grant funds: Kota" (Jaipur is gone; it is NOT shown with "(no longer in this project/season)"; that marker is only for a city whose trial changed project or season, G-43); the activity's Location reads "Sawai Mansingh Stadium" (its city link is cleared). Step 3: Jaipur is not in the picker.
- Writes data: yes (TrialCity row deleted; grant-city link deleted; activity/athlete `trial_city` set to null)
- Server rule: yes, DELETE `...?confirmCsr=true` 200
- Source: FE ProjectDashboard.jsx:210-220, 415-423; FE api.js:473-478; FE CSRProjectDetailPage.jsx:204-212; FE activityLocation.js:3-9; BE trials/csr_use.py:20-27; BE csr/test_trial_city_removal.py:103-116

### G-124 An activity or athlete alone is enough to ask
- Role: trials editor
- Pre: a live grant "G" with no cities but one activity whose `trial_city` is Kota (C2); C3 Ajmer referenced only by one athlete of a live grant (set both up by API or shell; the CSR screens offer only the grant's own cities)
- Steps:
  1. Remove Kota from T1.
  2. Remove Ajmer from T2.
- Expect: step 1 "Used in CSR" message "This city is used in CSR: 0 grants, 1 activity, 0 athletes. Removing it takes it off those records." Step 2 message counts "0 grants, 0 activities, 1 athlete".
- Writes data: no
- Server rule: yes, 409 `csr_in_use`
- Source: BE trials/csr_use.py:48-58, 61-80; BE csr/test_trial_city_removal.py:124-139

### G-125 Several grants, plural wording, and deleted grants do not count
- Role: trials editor
- Pre: grants "Apex 2026" and "Vardhman 2026" both hold Kota; Vardhman has 1 activity and 2 athletes on Kota. Separately, a soft-deleted grant "Gone" holds Ajmer with an activity and an athlete there.
- Steps:
  1. Remove Kota.
  2. Remove Ajmer.
- Expect: step 1 "This city is used in CSR: 2 grants (Apex 2026, Vardhman 2026), 1 activity, 2 athletes. Removing it takes it off those records." (grant names sorted by name). Step 2: no question, the city is removed at once (toast "Region removed").
- Writes data: yes (step 2)
- Server rule: yes, only live grants and their children count
- Source: BE trials/csr_use.py:37-45, 51-52; BE csr/test_trial_city_removal.py:78-101, 141-146

### G-126 A city CSR does not use is removed without asking
- Role: trials editor
- Pre: GA holds C1 only; C2 Kota unused by CSR
- Steps:
  1. Remove Kota: "Remove" in "Remove Region?".
- Expect: no "Used in CSR" dialog; toast "Region removed"; Kota gone.
- Writes data: yes
- Server rule: yes, DELETE 200 without confirmCsr
- Source: BE trials/csr_use.py:95-102; BE csr/test_trial_city_removal.py:118-122

### G-127 A REP assignment still refuses outright; "Remove anyway" is not offered
- Role: trials editor
- Pre: GA holds C1; a REP "Kota United" assigned to Jaipur on T1
- Steps:
  1. Remove Jaipur.
  2. API: DELETE `/api/trials/<T1 id>/cities/<C1 code>/?confirmCsr=true`.
- Expect: step 1 no "Used in CSR" dialog; error toast "Cannot remove Jaipur — Kota United still assigned there. Reassign or remove the REP first."; Jaipur stays. Step 2: 409 with the same `error` text and no `code`; confirmCsr does not pass the REP guard.
- Writes data: no
- Server rule: yes, 409 REP guard runs before the CSR question
- Source: BE trials/views.py:351-360; FE ProjectDashboard.jsx:423-430; FE CsrInUseDialog.jsx:7-11; BE csr/test_trial_city_removal.py:156-167

### G-128 Deleting a trial from the Trials list asks the same way
- Role: trials editor
- Pre: GA holds C1 and C2 (both on T1)
- Steps:
  1. On `/trials` click the red bin on T1's card.
  2. In "Delete Trial?" type "DELETE", click "Delete Trial".
  3. In "Used in CSR" click "Cancel".
  4. Repeat steps 1-2; click "Remove anyway".
- Expect: step 2 the delete dialog closes and "Used in CSR" shows "These cities are used in CSR: 1 grant (Khelo Girls 2026), 0 activities, 0 athletes. Removing them takes them off those records." Step 3 closes it; T1 stays. Step 4: toast "Project deleted"; T1 gone from the list; GA now has no cities ("No cities recorded for this grant." on its Overview). "Delete Trial" stays disabled until the text is exactly "DELETE".
- Writes data: yes (step 4)
- Server rule: yes, DELETE `/api/trials/<id>/` 409 `csr_in_use` until `?confirmCsr=true`, then 200 `Trial deleted successfully`
- Source: FE components/trials/TrialManagementPage.jsx:118, 132-158, 358-371; FE components/trials/TrialCard.jsx:126-138; FE components/trials/TrialDeleteDialog.jsx:37-45, 88-117; BE trials/views.py:177-185; BE csr/test_trial_city_removal.py:220-231

### G-129 Deleting a trial from its project page asks the same way
- Role: trials editor
- Pre: GA holds C1
- Steps:
  1. On `/trials/<T1 id>` click "Delete" (top right); type "DELETE"; click "Delete Trial".
  2. Click "Remove anyway".
- Expect: step 1 "Used in CSR" with "This city is used in CSR: 1 grant (Khelo Girls 2026), 0 activities, 0 athletes. Removing it takes it off those records."; step 2 lands on `/trials` and T1 is gone. If the confirmed delete fails, an error toast shows the message (fallback "Failed to remove").
- Writes data: yes
- Server rule: yes, as G-128
- Source: FE ProjectDashboard.jsx:191-220, 471-482, 1188-1201; FE ProjectDashboard.csrInUse.test.jsx:113

### G-130 A grant whose only city was removed must pick a city on its next save
- Role: CSR editor
- Pre: GA held only C1; C1 removed with "Remove anyway" (G-123); T1 still has C2
- Steps:
  1. Open `/csr/<GA id>` Overview.
  2. Open `/csr/projects/<GA id>/edit`; change only the description; click "Save".
  3. Tick "Kota, Rajasthan"; click "Save".
- Expect: step 1 "No cities recorded for this grant."; step 2 is refused on the form with "Pick the cities this grant funds." under the city picker and nothing is sent; step 3 saves ("Project updated."). If T1 and T2 had no cities left at all, step 2 would save.
- Writes data: yes (step 3)
- Server rule: yes, PUT with `cityIds: []` on a linked grant whose project+season has cities answers 400 `cityIds: Pick the cities this grant funds.`
- Source: FE CSRProjectDetailPage.jsx:204-212; FE CSRProjectFormPage.jsx:205-206, 270; BE csr/serializers.py:394-397

### G-131 Who can remove trial cities and trials
- Role: trials viewer; CSR editor (no trials grant); trials editor; super admin
- Pre: T1 with cities
- Steps:
  1. As trials viewer open `/trials` and `/trials/<T1 id>`.
  2. As trials viewer: DELETE `/api/trials/<T1 id>/cities/<code>/` and DELETE `/api/trials/<T1 id>/`.
  3. As CSR editor open `/trials`.
- Expect: step 1 no bin on the trial cards, no "Delete" on the project page, no Edit/Remove icons on city rows. Step 2: both 403 `You do not have permission to perform this action on this module.` Step 3: `/unauthorized`. Trials editor and super admin get all the controls. A CSR grant gives no right to remove or keep a TTA city.
- Writes data: no
- Server rule: yes, module `trials`, DELETE needs can_edit (trials can_delete is true)
- Source: FE App.js:120-128; FE ProjectDashboard.jsx:79-80, 471, 904; FE TrialCard.jsx:25, 126; BE trials/views.py:27-28; BE permissions/registry.py:23; BE permissions/rules.py:29-30

### G-132 API: confirmCsr in the query or the body, and the bulk city replace
- Role: trials editor (API)
- Pre: GA holds C1 and C2 of T1
- Steps:
  1. DELETE `/api/trials/<T1 id>/cities/<C1 code>/` with JSON body `{"confirmCsr": true}`.
  2. PUT `/api/trials/<T1 id>/` with `expectedUpdatedAt`, `assignedCities` = [] and `comment` "x", without confirmCsr.
  3. Same PUT with `"confirmCsr": true`.
- Expect: 1: 200, C1 removed (body is accepted as well as `?confirmCsr=true`). 2: 409 `csr_in_use`, detail starting "These cities are used in CSR: 1 grant (Khelo Girls 2026)" when two used cities are dropped ("This city is" for one), and NOTHING written: cities and comment unchanged (rolled back). 3: 200, cities dropped, GA has 0 cities. No TTA screen sends this PUT today (the edit modal sends only tier type and comment).
- Writes data: yes (1, 3)
- Server rule: yes (API only)
- Source: BE trials/csr_use.py:20-27, 83-92; BE trials/serializers.py:375-381; BE csr/test_trial_city_removal.py:148-154, 170-195; FE api.js:425-438; FE components/trials/TrialEditModal.jsx:48-55

---

## Suspected defects (sections H and I)

Fixed on 12 Dec 2026 (FE `csr/e2e-fixes-1212`, BE `csr/e2e-fixes-1212-be`); the cases now expect the fix. Each line keeps the original finding after "Was:".

- D-H1 FIXED: every CSR list reads all pages (getAllPages); the Tag to CSR picker is gone with the door (D-045). Was: Work Utilisation shows at most the first 100 grants. `csrAPI.projects.getAll()` is called without paging and only `data.results` is read, while the list endpoint pages at 100. Grants past 100 are missing from the table and from the "Utilised", "Sanctioned" and "Not counted" totals. FE components/csr/CSRUtilisationPage.jsx:47, 83; BE csr/views.py:121-124. Same first-page read in the Tag to CSR project picker: FE components/payments/TagToCSRProjectDialog.jsx:50, 57.
- D-H2 FIXED: a failed tag list shows "Could not load expense tags." with Retry; G-135. Was: If the expense-tag list fails to load, the Utilisation tab looks empty instead of showing an error. The error is swallowed, so the tab says "No expenses tagged yet", "Utilised: ₹0" and disables "Generate Certificate". FE components/csr/CSRProjectDetailPage.jsx:422-427, 1364, 1385-1386.
- D-H3 FIXED: the grant delete message now reads "Untag them on the grant's Utilisation tab first.", and the untag is there for csr edit (D-045); G-63, G-109. Was: Two messages send users to an untag control in TTA Payments that does not exist. Grant delete says "Untag them in TTA Payments first." and Tag to CSR says "untag it there first to move it". The only untag control is the super admin's bin on the CSR Utilisation tab, and nothing under components/payments calls `expenseTags.delete`. BE csr/views.py:242; FE TagToCSRProjectDialog.jsx:116; FE CSRProjectDetailPage.jsx:536, 1417.
- D-H4 FIXED: moot: csr edit is the whole requirement for the expense form since D-045; G-102. Was: A CSR editor without `csr_certificate` gets the wrong reason on the expense form. The page says "You can view CSR, but not change it" and "Ask an admin for edit access", but the user can already edit CSR. What they lack is the Utilisation Certificate grant. FE App.js:282; FE components/csr/CSRNoEditAccess.jsx:12-13.
- D-H5 FIXED: moot: the Payments door is gone and csr_certificate gates nothing (D-045); G-119. Was: A finance user with `csr_certificate` edit but no `csr` view cannot tag from the screen, and the error names the wrong permission. GET `/api/csr/projects/` needs csr view, and `csr_certificate` does not unlock reading `csr`. The dialog still says "You may not have the Utilisation Certificate permission.", although the server accepts that user's POST. FE TagToCSRProjectDialog.jsx:49-67; BE permissions/registry.py:110, 114-119.
- D-H6 FIXED: the certificate tests payment status before the period (D-047); G-133. Was: For an unpaid payment dated outside the grant period, the Utilisation tab and the certificate give different reasons. The tab counts it as "where the payment has not completed" and shows its status pill. The certificate tests the period first, so the tag lands in `outOfPeriodCount` and never in `excludedItems`. Work Utilisation then shows it under "Outside the grant period" and not under "Not counted". FE CSRProjectDetailPage.jsx:96-98, 732-737; BE csr/certificate.py:59-61, 77-81.
- D-H7 FIXED: moot: the Payments door is gone (D-045). Was: Tagging a payment from TTA Payments gives no confirmation. PaymentDetailDialog does not pass `onTagged`, so the dialog just closes with no toast and the payment view is not updated. FE components/payments/PaymentDetailDialog.jsx:327-331; FE TagToCSRProjectDialog.jsx:80-83.
- D-H8 FIXED: "Download Frozen Certificate" is enabled by the snapshot as well; G-134. Was: A Closed grant with no expense tags cannot download its frozen certificate. The grant still freezes (a ₹0 snapshot, served to the funder), but "Download Frozen Certificate" stays disabled because the button is enabled by `expenses.length`, not by the snapshot. FE CSRProjectDetailPage.jsx:1364; BE csr/models.py:160-178.
- D-H9 FIXED: the expense form refuses a Closed grant up front ("Expenses cannot be tagged"); G-115. Was: The expense form opens for a Closed grant. CSRExpenseTagFormPage loads the grant but never checks its status, so the user fills the form in and is only refused on save (409). FE components/csr/CSRExpenseTagFormPage.jsx:63-70, 113-123.

Still open:

- D-I1 On the project page, a trial delete that fails for any reason other than CSR use shows nothing. `handleDeleteProject` re-throws any error that is not `csr_in_use`. TrialDeleteDialog calls `onConfirmDelete(trial)` without awaiting or catching it, so the rejection goes unhandled: no toast, and the dialog stays open. The Trials list page handles the same failure with a toast. FE components/trials/ProjectDashboard.jsx:194-196, 1189-1194; FE components/trials/TrialDeleteDialog.jsx:37-45; compare FE TrialManagementPage.jsx:139-148.
- D-I2 Removing a grant's only city blocks every later save of that grant until a new city is picked (G-130). This works against the D-022 intent the stale-city rule was written for. "Remove anyway" also deletes the grant-city link outright, so the grant shows no "(no longer in this project/season)" marker and gives no sign that a city was taken away. FE CSRProjectFormPage.jsx:205-206; BE csr/serializers.py:375-379, 394-397; BE trials/views.py:361; BE csr/test_trial_city_removal.py:112.
