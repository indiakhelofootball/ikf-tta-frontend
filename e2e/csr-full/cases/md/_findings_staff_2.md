# Findings: staff cases S-76 to S-154

Code under test: FE `D:/tta-vendor-dup-fe` @ 8d2371f, BE `D:/tta-csr-integ-be` @ ca12a49.

## Real defects (the case is left failing)

Fixed on 12 Dec 2026: every sign-in now writes `last_login` (BE `accounts/views.py`, `otp/views.py`), so S-151 is expected to pass.

### S-151 The portal slug never locks after a funder signs in with a password
- Expected: once a funder of the grant has signed in, "Slug (URL key)" is disabled with "Locked: a funder has already signed in at /client/<slug>/login.", and the API refuses a new slug.
- Happened: a new funder signed in through their portal login page with email and password and reached the portal. `GET /api/csr/branding/` still answered `slugLocked: false` for that grant, so an admin can change the slug and break the link in invitations already sent.
- Screenshot: `runs/20261209-034937/shots/S-151_03.png` (the second funder signed in). `S-151_01.png` shows the lock working when `last_login` is written straight into the database.
- Cause: BE `csr/serializers.py:1491-1492` (`funder_has_signed_in`) reads `user.last_login`. Nothing in the sign-in path writes it. `LoginView.post` (BE `accounts/views.py:73-94`) builds the tokens with `RefreshToken.for_user(user)`, and `UPDATE_LAST_LOGIN: True` (BE `backend/settings.py:187`) only acts inside simplejwt's own token serializers, which this view does not use. No other backend code sets `last_login` (grep).
- The backend unit test does not catch it because it sets `last_login` by hand (BE `csr/test_brand_images.py:144-145`).
- What the case proves separately: the screen lock and the API refusal both work once `last_login` is set (first part of the case, set through the Django shell).

## Case text corrected (the case misread the code)

- S-118: a rename onto a name the page already lists is stopped in the browser with '"X2" already exists.' and nothing is sent (FE `AdminPage.jsx`, `handleSaveEdit`). The server text "Use merge to combine two names." appears only when the other name was added after the page loaded. Both are checked.
- S-132: an uploaded PDF or image opens in a new tab; only other types download (FE `utils/reportFile.js:32-51`). Both are checked.
- S-140: the refused save reads "Nothing was saved. The file does not match its .<ext> extension.", with no "file:" prefix. A multipart save goes through `rawFetch`, which takes the first message without its field name (FE `services/api.js:214-223`).

## How some preconditions are made

- The stack's lists are shared with other cases, so an "only 2 rows" list is not possible. S-76, S-77, S-98, S-126 and S-137 narrow to their own rows with the page's search or filter, and compare totals with the API read at the same moment. S-137 checks that the gate count rose by at least 1, not exactly 1.
- States that need an empty, slow or failing list are made by answering, holding or failing that one request in the browser: S-77, S-80, S-81, S-99, S-110, S-115, S-133, S-134. The screen text is real; the empty or failed answer is not produced by the server. In S-83 and S-94 the real request is held for a moment, to see "Saving…" and "Working…", and then sent.
- S-87 (a TTA vendor linked to the partner's name) and the first part of S-151 use the Django shell on records the case made itself.
- S-103 runs as the seeded ADMIN, who holds csr edit, not csr view only. "Delete" depends on the role, so the check is the same, but an ADMIN with view only is not covered.

## Harness note: "database is locked"

With several runs writing to the one SQLite file, the backend sometimes answers 500 `OperationalError: database is locked`, most often on sign-in. This comes from the local SQLite stack, not from the app. `_unlocked` in `auto_staff_2.py` repeats a direct API call only for that exact answer, and `_page` repeats a staff browser sign-in that timed out. Saves made by the page itself are never repeated, so such a case can still fail when runs overlap. The sign is "Request failed (500)" or "Server error (500)" on the screenshot, with the lock error in `backend.log`.
