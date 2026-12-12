# Writing automated cases

The cases are written in `cases/md/*.md`. An automated case is a Python function in
`cases/auto_<slice>.py`, registered with `@auto('<ID>')` (see `cases/auto_funder.py`
for two worked examples). `cases/automated.py` imports every `auto_*.py`.

## Rules

1. **Assert what the case's "Expect" says the screen shows.** Use the exact on-screen
   text. Wait for content (`wait_text`, `locator.wait_for()`), never on a fixed sleep.
2. **Never weaken an assertion to make a case pass.** If the app does not do what
   "Expect" says:
   - if the case text is wrong about the code (the inventory misread it), correct the
     case text in `cases/md/` and say so in your findings file;
   - if the app is wrong (a real defect), leave the case failing, and record it in
     `cases/md/_findings_<slice>.md`: case ID, what was expected, what happened,
     screenshot name, and the file:line cause if you can find it.
3. **Do not change the seeded records other cases read** (`seed.json`: the grants
   `main`, `prev`, `beta`, `closed`, `to_close`, `binned`; the funder logins
   `funder_alpha`, `funder_beta`; seeded activities, reports and deliverables). A case
   that needs to change something creates its own record first with `unique()`, via
   the API (`helpers.new_grant`, or `run.api('super').call(...)`), and changes that.
   Read-only checks may use the seeded records.
4. **One case, one function, independent.** A case must pass when run alone
   (`--only <ID>`) and in any order. No case relies on what another case created.
5. **Record steps.** Call `run.step('what was checked', page)` after each meaningful
   check so the report has a screenshot trail.
6. **Server rules:** where the case says the API enforces it, check the API too
   (`run.api(role).call(method, path, body)` returns `(status, body)`).
7. **Cannot automate?** Leave it unregistered (it is reported as "manual only"), or
   raise `Skip('reason')` if it needs something this local stack cannot provide
   (SMS for one-time codes, a real email). Do not fake it.
8. **No comments** unless the logic is genuinely non-obvious. No emojis.
9. **Never contact the live site.** The harness blocks it and fails the run anyway.

## Running

```
python serve.py                                   # keep a seeded stack up
python run_all.py --reuse --seed runs/serve-<stamp>/seed.json --only "S-0*" S-12
python run_all.py                                  # full run on a fresh database
```

Roles in `seed.json["users"]`: `super`, `admin` (ADMIN + csr edit),
`editor` (csr edit), `viewer` (csr view), `finance` (csr edit, a second CSR editor),
`editor_tta` (csr edit + trials view), `tta_only` (no csr), `cert_only` (only a leftover
`csr_certificate` row, which gates nothing since D-045: no CSR access), `admin_nocsr`
(ADMIN, no csr row: csr view from the role by D-046), `funder_alpha`, `funder_beta`.
Password for all: `E2e-Pass-2026`. Record IDs are in `seed.json["ids"]`, grants in
`["grants"]`, cities in `["cities"]`.
