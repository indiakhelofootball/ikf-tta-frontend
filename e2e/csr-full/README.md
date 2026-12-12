# CSR full test suite

Every CSR screen, role and server rule, written once as test cases and used two ways:

1. **Automated**, on a throwaway local copy of the app (`run_all.py`). Never touches live.
2. **By hand on live**, from the generated checklist `CSR_Test_Checklist.xlsx`.

The cases are in `cases/md/` (grants, staff screens and roles, funder side). They were
inventoried from the code at frontend `8d2371f` / backend `ca12a49`, the versions live on
3 Dec 2026, and quote the on-screen text exactly. Each case says which login it needs,
what to set up, the steps, what you should see, whether it changes data, and whether the
server enforces it.

## Run the automated suite

Needs: the backend venv at `tta_backend/backend/venv`, Python 3 with `playwright` and
`openpyxl`, and checkouts of the code to test (defaults: `D:/tta-vendor-dup-fe` and
`D:/tta-csr-integ-be`, which hold the live versions).

```
cd e2e/csr-full
python run_all.py                    # fresh database, starts both servers, runs everything
python run_all.py --only "G-*"       # one area
python run_all.py --fe D:/other-fe --be D:/other-be   # test another branch
python run_all.py --be-port 8001 --fe-port 3001 --only "F-*"   # a second run beside the first
```

Runs side by side each need their own `--be-port` / `--fe-port` (defaults 8000 / 3000).
Each gets its own fresh database and servers, and its run folder is suffixed with its
ports. `serve.py` takes the same two options; pass the same ports to `run_all.py --reuse`.

Each run makes `runs/<stamp>/` with `report.html` (pass/fail per case, steps, a
screenshot per step), `results.json`, and the server logs. The run fails if any case
fails or if any request leaves `localhost`.

How it stays off live: the database is a new SQLite file per run
(`stack/csr_e2e_settings.py` refuses to start without one), the frontend is started with
`REACT_APP_API_URL=http://localhost:<be-port>/api` (8000 by default), and the browser aborts any
request to the live host and fails the run. A request to a local port other than the run's
own two also fails it, so one run can never write to another run's servers.

`python serve.py` starts the same seeded stack and keeps it up, for writing cases or
walking the app by hand locally. Logins: `<role>@e2e.test` / `E2e-Pass-2026` for
super, admin, editor, viewer, finance, editortta, ttaonly, certonly, adminnocsr,
trialsviewer; funders `funder.alpha@e2e.test` and `funder.beta@e2e.test`.

## Hand-test on live

`python make_checklist.py [runs/<stamp>/results.json]` writes `CSR_Test_Checklist.xlsx`
and `TEST_CASES.md`. Start with its "Read first" sheet. In short:

- every case marked **Look only** is safe on any grant: open, read, do not save;
- every case marked **Changes data** is done on one grant named `TEST - delete me`, which
  a super admin deletes afterwards, with any test funder login, partner or contact;
- cases on the **Automated only** sheet need direct API calls and are covered by the
  automated run.

Passing a results file adds the automated result beside each case, so the hand tester
knows where the local run already found a problem.

## Layout

| Path | What |
|---|---|
| `cases/md/*.md` | the test cases (source of truth) |
| `cases/md/_findings_*.md` | defects the automated run found, with evidence |
| `cases/auto_*.py` | the automated cases, one function per case ID |
| `cases/catalogue.py` | reads the Markdown into the case list |
| `cases/helpers.py` | shared helpers (fresh grant, funder sign-in, waits) |
| `harness/` | stack start-up, browser and live guard, runner and report |
| `stack/seed.py` | the seed: one login per role, grants per visibility rule |
| `AUTHORING.md` | rules for writing automated cases |

The older `e2e/csr/` suite predates the current screens and no longer matches them.
