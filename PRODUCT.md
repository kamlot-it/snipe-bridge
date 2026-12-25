# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

- **Operators (primary):** various employees who use the panel occasionally and do not remember it
  between uses. They sit at a computer with a handheld scanner and hand out or take back equipment.
- **Administrators:** maintain the installation, the Snipe-IT connection, sign-in, and branding, and
  review the activity history of all operators.

Both typical situations are equally common: one recipient waiting nearby for a few devices, and a
large batch of equipment processed at once.

## Product Purpose

Snipe Bridge lets people check equipment out and in with old handheld barcode terminals whose
browsers cannot run current Snipe-IT. The operator chooses the operation and recipient on a
computer; the scanning and confirmation happen on the terminal.

Success means that the right asset is recorded against the right person, by someone who may not have
used the panel for weeks, without help.

## Positioning

The terminal never signs in to Snipe-IT and never receives its API token. It gets only a short-lived
paired session and a 320 px interface made for legacy browsers, while the bridge server makes every
Snipe-IT call.

## Operating Context

- One task spans two devices: a computer with the operator panel and a paired handheld terminal,
  including Windows CE and Windows Mobile models.
- The flow is: sign in, pair the terminal by QR or six-digit code, choose checkout or return, single
  or batch, choose a recipient for checkout, then scan and confirm on the terminal.
- Operators sign in through the organization's identity provider. A local administrator account is
  the fallback.
- The panel must work in a closed network without internet access.
- It is self-hosted with Docker, next to an existing Snipe-IT installation.

## Capabilities and Constraints

- Lookup by Asset Tag, serial number, one configurable field, or a Snipe-IT asset QR code.
- Single and batch checkout and return, with undo after a mode change on the panel.
- Activity history with filters and CSV and XLSX export. Operators see their own records.
- Binding engineering rules are in `.specify/memory/constitution.md`: legacy terminal
  compatibility, secrets on the server, traceable operations, equal Polish and English, and tests.
- Known gap: the operator panel loads its fonts from Google Fonts, which conflicts with working
  without internet access.

Terminology:

| English | Polish |
|---|---|
| Checkout | Wydanie |
| Return | Zwrot |
| Recipient | Odbiorca |
| Asset | Sprzęt |

Snipe-IT status names and the term Asset Tag are never translated.

## Brand Commitments

- The name Snipe Bridge and the hedgehog, bridge, and barcode logo
  (`server/static/logo-default.png`) remain the default brand.
- Each installation can set its own logo, application and organization name, sign-in description,
  primary color, and header color. The panel must stay usable with any of them.

## Evidence on Hand

- Current screenshots with fictional data: `docs/images/`.
- User guides in both languages: `docs/user-guide.md`, `docs/user-guide-pl.md`.
- There are no testimonials, usage figures, customer names, or user research. Do not invent them.

## Product Principles

1. **Usable without memory.** Every screen explains the next step to someone who has forgotten it.
2. **The right person before speed.** Make a wrong recipient or asset easy to notice and reverse.
3. **One recipient and a full batch count equally.** Neither flow is improved at the other's expense.
4. **Self-contained.** Nothing the operator needs comes from outside the installation.
5. **The installation owns the brand.** Meaning never depends on the default colors or logo.

## Accessibility & Inclusion

No formal standard has been set. WCAG AA was offered as a requirement and not selected, so the
target level is an open decision.
