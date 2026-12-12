# Findings: funder cases F-53 to F-103 (cases/auto_funder_2.py)

`FE/` = `D:/tta-vendor-dup-fe/src/`, `BE/` = `D:/tta-csr-integ-be/backend/`.

## Suspected app defects seen while automating

Both were fixed on 12 Dec 2026 and now have cases: 1 is F-109, 2 is F-105.

### 1. A Planned activity that has only `date` never becomes overdue for the funder
- Seen on: the seeded grant `main`. "E2E Planned Overdue Training" is Planned with `date` 10 days ago and no start or end date.
- Expected (D-018, and the grant's "Show cancelled and overdue activities to the funder" switch being off): the funder does not see it.
- Happened: `GET /api/client/activities/` returns it with `datePassed: false`, and the portal counts it under "Upcoming".
- Cause: `BE/csr/activity_dates.py:13` and `:23` read only `end_date` and `start_date`, never `date`. The model comment at `BE/csr/models.py:307-308` says point-in-time activities use `date` and leave the other two empty.
- Reach: the staff form sends `date` and `startDate` together (`FE/components/csr/CSRActivityFormPage.jsx:285-286`), so it affects only rows saved without a start date (older rows, API, imports). Whether live has such rows was not checked.
- Screenshot: `F-54_01.png` (tab label on the seeded grant).
- Effect on the suite: the seeded "overdue" row does not exercise the overdue rule. F-63, F-64 and F-96 therefore create their own activities with a start date.

### 2. A one-day activity reads "From 5 Aug 2026" on the Overview
- Seen on: Overview, "From the field", activities with a start date and no end date (the form's end date is optional).
- Happened: "Trial · Jaipur, Sawai Mansingh Stadium · From 5 Aug 2026", which reads as still running. The same activity's card on the Activities tab shows one day.
- Cause: `FE/components/client/ClientPortalPage.jsx:878` passes the empty end date to `formatRange`, which writes "From ..." for a one-sided range (`FE/components/client/clientFormat.js`, `formatRange`).
- Screenshot: `runs/20261209-033626/shots/F-59_FAIL.png` (that failure was a spacing mistake in the test, since fixed; the screen itself is what the case expects).
- F-61 uses activities with both dates, as its text says "date range".

## Observation, not a defect

- Certificate lines are listed by when the expense was tagged, newest first (`BE/csr/certificate.py:48`), not by expense date. F-78 does not specify an order, so it compares the lines without order.

## Case text corrected (the text misdescribed the code)

- F-55: "Closed/ended grant -> Duration". The code goes by the dates only (`FE/components/client/ClientPortalPage.jsx:731-733`): a Closed grant still inside its dates keeps "Progress".
- F-59: "With no dated/placed activity the whole section is absent". A running grant still lists its months ahead (`ClientPortalPage.jsx:720-721, 799`); the section is absent only when no month is ahead either.
- F-66 step 5: the buttons alone cannot reach "Nothing of this kind in <Month>". Picking a month clears the kind (`ClientPortalPage.jsx:1074`) and only kinds in that month are offered (`:1036`). It is reached when staff hide the only match while the funder has the filter on; the step now says so and the case does it.

## How some cases are exercised

- F-66, F-82, F-85: "away for more than 30 s" is simulated by moving the page's `Date.now` forward and firing a window `focus` event. No real 30 s wait and no real tab switch.
- F-60, F-72, F-79, F-80, F-82, F-98: the failing request is answered 500 in the browser; the backend itself is not broken.
- F-71, F-88, F-97: the uploaded report is a PNG. Headless Chromium cannot display a PDF tab; the portal opens both types through the same code. Opening a PDF is not covered.
- F-71: the link-only report is checked by its address and new-tab target, not followed, so the run stays local.
- F-78: expenses are manual amounts. No payment was tagged, to leave the seeded payments alone, so "never shows vendor or payment status" is checked by the API's line fields and the absence of those words, not with a real payment behind a line.
- F-81, F-93, F-94: a login with no grant, invalid stored branding values and the legacy other-funder link are set through the Django shell on the case's own new records, because the API refuses to create them.
- F-102: the swipe is a scroll of the tab row set by script, not a touch gesture.

## Harness note: SQLite locks when several runs share one stack

With several agents on one stack, writes were answered 500 `OperationalError: database is locked` (in the serve run's `backend.log`). That is the throwaway SQLite file, not the app. `auto_funder_2.py` sends a setup call, API call or sign-in again only when the answer is that error, and each resend is a step in the report. A run on its own stack should show none.
