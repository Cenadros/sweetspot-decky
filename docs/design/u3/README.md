# U3 screens: optional AI research (revision 5; implemented, see ui/)

Design for the owner's decision of 21-Dec-2026 (docs/PLAN_OPTIMIZACION.es.md, U3): AI research is optional,
experimental, off by default, turned on in Advanced settings after an informed and revocable consent, run only on
demand per game, and its result goes through the same checks and the same explicit "Optimize" as any other proposal.
Static mockups in the panel's style with fictional games. Codex's technical review of rev. 5 cleared the panel; it is
implemented in `src/research.ts` (what each screen shows, tested in `tests/frontend/research.test.ts`) and
`src/researchui.tsx`, on the backend (`py_modules/advisor/aiprovider.py`, `get_research_settings`, `set_research`,
`research_preview`, `research_game` (needs the preview's digest), `cancel_research`, `discard_research`,
`delete_research_results`, `close_research_notice`, `get_install_info`). `ui/` holds screenshots of the real
components rendered with simulated backend answers (fictional game, ES and EN). Differences from the mockups:
- 04 and 27 scroll inside the dialog. Each part is a stop for the pad, the first one takes the focus, so the start is
  what shows on an 800-pixel-high screen (`04-consent-start-800`, `27-preview-start-800`). A fixed line under the list
  says the rest and the button are below until the end is reached (`04b`, `27b`). "Turn on" is enabled only once the
  last part was reached; "Not now" is first in its row.
- 27's research button is only after the last value and the note; "Back" is the last button.
- Codex review of 82c9a37: a game whose checked bundled profile wins offers no research (`22c`) and the backend
  refuses its preview and start (`not_used`); a stored proposal is always shown and discardable, as unused (`12u`),
  kept with the research off (`12k`), or with the last failed or cancelled attempt apart from it (`12c`, `12q`,
  `11p`); Advanced settings counts and deletes proposals without consent or Claude Code (`02k`, `03k`); the table
  marks the AI's values and the game's header names the proposal with the research off too (`24`). The game reloads
  when another game's research ends, the running time moves, Advanced settings reloads on every change and drops
  late answers.
- V1 on the ROG Ally X ([V1.md](V1.md)): Steam mounts these dialogs in the main window's document, without the
  panel's stylesheet. Every U3 dialog now carries its own styles and inline sizes; "Turn on" and "Research" enable,
  and their handlers act, only once the last part was really on screen inside a styled box that fits the screen
  (pad, touch or wheel). Regression in a separate document at 800 px, Ally size and the window V1 measured, ES/EN:
  `tests/frontend/modaldoc/run.sh` (CI), screenshots `ui/sepdoc-*`.
- V2 on the ROG Ally X ([V2.md](V2.md)): Steam disables its buttons with a class, not the attribute, and draws its
  bottom bar over the window. "Turn on" and "Research" now have their own locked look (also focused), the dialogs end
  above the bar, 06 opens on Cancel, and the end only counts once the scrolling stood still (a fling that passes it
  and bounces back unlocks nothing).
- V3 on the ROG Ally X ([V3.md](V3.md)): locked look, hint above the bar and the settled-end gate held on the device.
  Fixed after it: the lock is drawn inside the button (Steam hides `::before`), the box keeps the reader's position
  when a touch read unlocks (Steam scrolled back to the first part), and 06 opens on Cancel through the buttons' row.
- V4 on the ROG Ally X ([V4.md](V4.md)): the padlock, the settled-end gate, the hold and a kept finger held on the
  device; 06 still opened on its toggle, and after a touch read the first pad press went back near the start. Fixed
  after it: the dialog hands its first focus to Cancel itself, after a touch the pad continues from the part on
  screen, and in 27 "Back" comes before "Research". The panel's DOWN towards "Turn on…" with the old notice is
  recorded, cause not found.
- V5 on the ROG Ally X ([V5.md](V5.md)): 06 and 23 open on Cancel (pad and document) and keep a player's moves; 04 and
  27 go from touch to pad without a jump or a focus on the spending action, "Back" first in 27. The panel's DOWN
  skip was reproduced in EN: opening Advanced settings drew nothing until the backend answered. Fixed after it: a
  waiting row holds the pad, the first option takes it when the state arrives (never from a player who moved on),
  the card comes only from this opening's answer, and an error or no answer ends in Retry.
- Codex review of 8328fdd: the panel loads a game through `src/loads.ts` (`perGame`/`loadGame`): per game, only the
  newest load shows, so an older answer arriving late (a research that ended, a discard, switching games and back)
  never brings back a previous state, and a load of another game never invalidates it. A research event makes one
  reload, from the panel; the card only redraws (`tests/frontend/loads.test.ts`, answers resolved in reverse order).

A white button is the one with gamepad focus. Dialogs default to the safe choice and B cancels. A button that spends
the player's quota is never where focus lands.

| # | Screen |
|---|---|
| 01 | [List, Advanced settings collapsed (focused)](01-list-advanced-closed.png) |
| 02 | [Advanced: Claude Code not found (read-only look at the notice)](02-advanced-no-claude.png) |
| 03 | [Advanced: research off (default)](03-advanced-off.png) |
| 04 | [Consent notice (ES), focus on "Ahora no"](04-consent.png) |
| 05 | [Advanced: research on](05-advanced-on.png) |
| 06 | [Turn off: stops a research in progress; optional delete of proposals](06-revoke.png) |
| 07 | [Old `ia_local` switch present: notice only, focus on close](07-advanced-legacy-marker.png) |
| 08 | [On, but Claude Code is gone](08-advanced-on-claude-missing.png) |
| 09 | [No Ludusavi index bundled](09-advanced-no-index.png) |
| 10 | [Game: research offer (never the focus landing)](10-game-research-offer.png) |
| 11 | [Game: researching, elapsed time, cancel](11-game-research-running.png) |
| 12 | [Game: proposal ready, nothing applied; discard; research again](12-game-research-result.png) |
| 13 | [Game: answer with no valid change](13-game-research-failed.png) |
| 14 | [Game: research off, nothing about AI](14-game-research-off.png) |
| 15 | [Consent notice (EN)](15-consent-en.png) |
| 16 | [Game: provider error mapped to what to do (not signed in; quota and offline texts)](16-game-research-provider-error.png) |
| 17 | [Game: no answer in 10 min](17-game-research-no-answer.png) |
| 18 | [Game: another game being researched (one at a time)](18-game-research-busy.png) |
| 19 | [Game: after cancelling](19-game-research-cancelled.png) |
| 20 | [Advanced: on (EN)](20-advanced-on-en.png) |
| 21 | [Game: research on, Claude Code gone](21-game-on-claude-missing.png) |
| 22 | [Game: no settings file, no AI card](22-game-no-settings-file.png) |
| 23 | [Delete AI proposals: confirmation](23-delete-proposals.png) |
| 24 | [Settings table: AI values marked, backup and restore](24-settings-table-ai-rows.png) |
| 25 | [AI proposal over an applied configuration](25-proposal-over-applied.png) |
| 26 | [Game: offer (EN)](26-game-offer-en.png) |
| 27 | [Game: what is sent (preview, no request)](27-preview-what-is-sent.png) |
| 28 | [Game: proposal ready (EN)](28-game-result-en.png) |
| 29 | [Game: settings changed since the preview, nothing sent](29-game-research-changed.png) |
| 30 | [Advanced: delete refused while a research runs](30-delete-while-running.png) |

## Reviews

Two independent blind reviews with no context (agents given only the requirements and the images).

- **Rev. 1 → 2** (20 findings, 6 high): the consent now names who receives the data (Anthropic, under the player's
  account, and the websites visited), the cost with an API key, that personal-looking values are removed (backend
  filter added), where results are kept and how to delete them, and that what was sent can't be recalled. Safe default
  focus in dialogs. New states: provider error, no answer, another game in progress, cancelled. The unapplied proposal
  has its own colour; "Experimental" is neutral; amber only for problems.
- **Rev. 2 → 3** (14 findings, 2 high): the consent no longer promises what SweetSpot can't guarantee ("not sent by
  SweetSpot"; Claude Code may add data of its own; retention and training follow the Anthropic account). Paid buttons
  are never the focus landing (10, 13, 17, 19). Known provider errors say what to do (backend `classify_error`).
  Per-game discard (backend `discard_research`, which brings back a profile of the player's own it replaced). "What is
  sent" preview (backend `research_preview`, no request). New screens 21–28.

- **Codex review of 77264cd → rev. 4**: the consent and 10/26/27 promise only what the backend guarantees (recognised
  graphics settings by short name, simple values, no free text). 27 is the request itself and only counts what is
  left out, never names it; 29 is the research refused because the file changed since the preview. 23 says copies go
  too and the player's newest own profile comes back, as `delete_research_results` now does; 30 shows it refused
  while a research runs.

- **Codex review of af8f6e8 → rev. 5**: "Research" exists only at the end of the full list on 27, which shows every
  value that will be sent (no "…"); 10, 18, 19 and 26 lead to it ("What is sent…"). The consent names the allowed
  values: numbers, on/off, registry numbers and known graphics options.

## For the owner to decide

1. Wording of the consent (04/15): it is the informed-consent text; any change raises `CONSENT_VERSION` later.
2. Where Advanced settings lives: proposed as a collapsible section at the end of "Your games".
3. Whether "Research again" should ask for confirmation (today: quota note below the button, no dialog).
