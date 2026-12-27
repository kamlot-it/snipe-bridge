# Snipe Bridge Constitution

## Core Principles

### I. The Terminal Works on Legacy Browsers

- Terminal views MUST keep the fixed narrow layout (320 px) without horizontal document scrolling.
- Terminal views MUST be rendered on the server, use minimal JavaScript and memory, and MUST NOT
  depend on a modern JavaScript framework.
- Automatic scan-field focus, submission only after a complete scan, and the green and red hardware
  keys MUST keep working.
- Where old engines are unstable with partial updates, terminal views MUST use an ordinary document
  refresh.
- A change that affects the terminal MUST state which device and browser it was checked on, or say
  plainly that no real device was used. A desktop emulator does not count as a device check.

Rationale: the bridge exists because Windows CE and Windows Mobile scanners cannot run current
Snipe-IT. A change that is harmless in a modern browser can stop work at the counter.

### II. Secrets Stay on the Server

- All Snipe-IT calls MUST be made by the server. The Snipe-IT API token MUST NOT reach a terminal
  or an operator browser, and stored secrets MUST be masked in Settings.
- Pairing QR tokens MUST be single-use and short-lived, and MUST NOT contain credentials.
- State-changing operator forms MUST be protected against CSRF. Sign-in and pairing MUST be
  rate limited.
- TLS verification MUST be on by default.
- The repository MUST NOT contain `.env` files, credentials, databases, production logs, personal
  data, or organization-specific branding.

Rationale: the bridge is the security boundary between an outdated device and the asset register.

### III. Asset Operations Are Safe and Traceable

- A checkout or return MUST be confirmed on the terminal before it is sent to Snipe-IT.
- An ambiguous, unknown, or changed asset MUST stop the operation with a clear message. The bridge
  MUST NOT guess.
- The same operation MUST NOT run twice at the same time.
- Every checkout and return, including failures, MUST be recorded in the activity history with
  its operator.
- Operators MUST see only their own records. Administrators see all records.

Rationale: the history must answer who gave which asset to whom, and Snipe-IT must stay correct.

### IV. Polish and English Are Equal

- Every new user-facing message MUST exist in Polish and English, in the localization catalog.
- Dynamic data MUST NOT be translated: status labels, Asset Tag, serial numbers, names, e-mail
  addresses, stored settings, and raw user input.
- New user-facing text MUST have a test that renders the affected view in both languages.

Rationale: the catalog replaces phrases in finished HTML, so unprotected data can be changed on
screen and then saved in its changed form.

### V. Tests Accompany Behavior Changes

- A behavior change MUST add or update tests, and a bug fix MUST add a regression test where the
  suite can reproduce the bug. Otherwise the change MUST describe how the fix was verified.
- The complete `pytest` suite MUST pass before merge. Tests MUST NOT be skipped or weakened to get
  a passing result.
- Tests MUST NOT contact a production Snipe-IT instance or use real credentials.

Rationale: most faults appear only in combinations of device, scan type, mode, and language that
nobody repeats by hand.

## Technical and Operational Constraints

- The server targets Python 3.12 and runs in Linux containers. Changes MUST pass the CI matrix:
  Python 3.12 and 3.14 on `linux/amd64` and `linux/arm64`.
- Persistent state MUST live under `/data` and use SQLite. Code MUST work with several Gunicorn
  workers sharing that database.
- Environment variables bootstrap a fresh installation. Settings saved in the administrator panel
  take precedence, except local administrator credentials and runtime safety controls, which
  remain environment-only.
- Snipe-IT status names are specific to each installation and MUST be configurable.
- `/healthz` MUST NOT depend on Snipe-IT. `/readyz` MUST include Snipe-IT only when configured to.

## Development Workflow and Quality Gates

- Work happens on a focused branch from `main`. Unrelated formatting or refactoring MUST stay out.
- User-visible changes MUST update `CHANGELOG.md` and the affected documentation.
- UI changes MUST include before and after images with private data removed.
- Before merge, the items in `.github/PULL_REQUEST_TEMPLATE.md` MUST be checked or explained.
- Suspected vulnerabilities MUST be reported privately, as described in `SECURITY.md`.

## Governance

This constitution takes precedence over other development guidance in the repository. Where
`CONTRIBUTING.md`, `SECURITY.md`, or `docs/` disagree with it, the conflict MUST be resolved in
the same change that discovers it.

- Amendments: propose them in a pull request that explains the reason and the effect on existing
  work. A maintainer MUST approve the amendment.
- Versioning: MAJOR for removing or redefining a principle, MINOR for a new principle or section
  or materially expanded guidance, PATCH for clarifications.
- Compliance: every implementation plan MUST pass its Constitution Check before design and again
  after it. Reviewers MUST check changes against these principles. An exception MUST be recorded in
  the plan with its reason and the simpler alternative that was rejected.

**Version**: 1.0.0 | **Ratified**: 2026-12-25 | **Last Amended**: 2026-12-25
