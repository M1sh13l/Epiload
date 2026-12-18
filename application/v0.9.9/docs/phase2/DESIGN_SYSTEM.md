# Design system

## Colour (tokens in `frontend/src/styles.css`)
| Token | Light | Dark | Use |
|---|---|---|---|
| `--side` | navy #0B1F3A | #071426 | Sidebar, sign-in brand panel, accent tiles |
| `--primary` | teal #0F766E (white text, 5.5:1) | #2DD4BF (dark text) | Primary actions, links, active states, charts |
| `--bg` / `--card` | #F3F6F9 / #FFFFFF | #0F141B / #161C25 | Page / surfaces |
| `--good` `--warn` `--orange` `--bad` `--info` | green, amber, orange, red, blue | lighter equivalents | Status — always paired with a text label |
| AI chip | violet #6D28D9 | same | Marks every AI-derived value ("AI · Model 1/2/3") |
| Triage levels | L1 red, L2 orange, L3 amber, L4 green, L5 blue | same | Standard five-level colours, always with "L3 · Urgent" text |

No decorative gradients. Colour is never the only signal: tags carry words, triage shows the number and name.

## Typography and layout
Inter, 14 px base, 1.45 line height; page title 20–22 px; uppercase 11 px eyebrows for field labels.
Desktop-first (1280–1440 px workstations), tablet down to 768 px, phone usable for reading. Cards only where content is a
unit of work; tables for lists; one primary action per form, right-aligned.

## Components
Card · Metric · Table (dense) · Tabs with counts · Tag (status with words) · Level / TriageBadge · Stepper (stage done /
current / pending) · Checklist (requirements before an action) · Action form (inline, explains consequence before the
button) · Confirm dialog for irreversible actions · Toast for success and errors · Loading / empty / error states.

## Writing
* Clinical and operational words, not technical ones: "Confirm bed and reserve", not "accept"; "Forecast unavailable",
  not "model error". No raw JSON, endpoints, file names, stack traces or optimisation scores for normal users.
* Every action says what it does before you press it (what is reserved or released, who is notified).
* AI language: "suggests", "decision support", "the physician confirms" — never "decides" or "authorises".

## Localisation readiness
Text is in components (not images); layout uses flex/grid with logical alignment so a right-to-left stylesheet can be
added. Arabic translation and RTL are scheduled with Phase 3 (shell) and verified per page afterwards.
