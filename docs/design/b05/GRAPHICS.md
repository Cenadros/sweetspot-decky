# Block 05, second part · The graphics to start with

`rendering.py` and `candidates.py` (pure), `_start_lighter` and `_fg_now` in `main.py`. No new screen: a few more lines under the
state, and more reasons in Measure and in the comparison. **Simulation only.**

## Decided by the owner (Dec 23)

1. **More FPS than a priority's graphics are known to give**: it starts from a lighter priority's graphics and watts if that one was
   measured in this same game, on this very device, at that very target, and the whole set can be written. The priority and the
   target stay as chosen. What's edited, captured, applied, waiting or validly learned stays too. It says where it comes from, and
   anything adapted is an estimate.
2. **Fewer FPS in Quality**: the image stays as it is until there's measured room (block 06).
3. **Frames shown aren't frames drawn.** With frame generation on, or hinted at and not known, the measurement is shown and verifies
   nothing nor spends margin. A game with no hint of it goes on as always, and nobody says it's off. SweetSpot never turns it on.

## The graphics to start with

| Quality, on the Ally X, a made-up game (references: 45 documented; 60 at 25 W and at 17 W, measured) | Graphics | Watts |
|---|---|---|
| 30, 40 | its own | 22, 26: an estimate |
| 45 | its own | 28, documented |
| 60 | Balanced's | 25, measured |
| 90 | its own: nothing was measured there | 30, the most |

- **Only a measurement at that target**: 60 says nothing of 50 nor of 90. Of the lighter ones, the least light.
- **The whole set or none**: a value the file doesn't take, a setting that isn't there or that its menu hides, and it isn't that set.
- **Nothing goes up**: a value of the lighter set that costs more than the priority's own is held back, and then it's an estimate.
  So it is with an edit of the player's, with something learned on top, or with frame generation on.
- **Nor over what the file has, in what nobody can answer for**: textures and the memory they take never go above what's there now,
  and frame generation stays as the file has it, by its switch or by an option that comes with it ("FSR 3 + Frame Generation"). Then
  it's an estimate too. No priority writes it on, whoever made the profile, nor does anything learned, here or elsewhere, in any of
  the places a setting is kept: it's looked at where it's kept and again once everything is put together. Only what the player sets
  or captures. What an option is called (`menus`) is kept apart from what's written, so a file that has it on is read as such.
- **A set that comes with frame generation wasn't measured**: its FPS aren't the ones the game drew, so nothing starts from it.
- **In use, it doesn't move.** What a priority was applied or played with at each target is noted as it's written (`gfx_from`, with
  its console); what waits says it itself. It stays though the profile says another thing later. A failed write or a queue called
  off notes nothing, and a Restore forgets it. What an earlier version applied is noted before anything that says it changes: at the
  limits SweetSpot left (never where the player moved Steam's slider), or at any target if nothing says at which.
- With no reference of this very console, nothing changes at any FPS.
- What's shown, what Optimize writes, the table and what learning moves are the same set.

Among the shipped profiles this changes one case today: Forza's Quality at 60 FPS on an Ally X, in games not in use there.

## Frame generation: four states, from every setting in the game's file

| | | What a session says |
|---|---|---|
| No hint | nothing in the file names it | as always. It isn't said to be off: it may be set elsewhere |
| Off | its switch, in its own words or 0 | as always, apart from sessions of which it isn't known |
| On | | shown; no verdict, vote, proof, comparison nor average with the others |
| Ambiguous | "Auto", a number that isn't 0 or 1, only "supported" or how many frames, the same setting twice and not the same, a file that can't be read, or the two ends of a session don't agree | the same as on |

A setting's own name says it; its section only when the name says nothing by itself (`[FrameGeneration] Enabled`). Physics and the
network interpolate frames too: that alone is no hint. A switch off covers its own mode, and the general one all that don't say
otherwise; one of them on is on. A mode says which one, never whether, but for 0. Names written all together
(`framegenerationenabled`) count when they're made of known words and nothing else. Every place the file says it in is looked at:
which one the game goes by when there are two isn't known, and no other switch settles it. Which file is the game's doesn't change.
The file is read once each time it's written.

Verified with it off and with no hint are two different ways of playing: neither proves the other. Nothing reads rendered frames
today; `rendered()` has a place for it.

### Sessions and proofs from before

Older sessions don't say anything of frame generation. Nothing is rewritten, removed nor judged again: the history, its averages and
`evidence.json` stay as they are. What changes is whether they're about how the game is set up **now**:

| The game's file now | What was verified before | What was learned before |
|---|---|---|
| No hint | still verified: it's told apart exactly as it was | the same |
| Off | "not checked" until two new sessions agree: nobody noted whether it was off then | goes on being used |
| On, or ambiguous | "not checked", and it says why | goes on being used; nothing new is learned |

Back to how it was (the setting gone, or an earlier version), they count again. An earlier version reads
the history without the note, and doesn't recognise what was verified with it off in `evidence.json`.

## How the image is drawn

Internal resolution (the game's own times its render scale), upscaling (while it's on, its mode decides) and frame generation, each
told apart and by whole words in the names. What isn't said isn't assumed: a bare number that may be a menu's position, a scale
written twice that doesn't agree, two upscalers and nobody says which, a selector in words nobody knows, dynamic resolution, or
XeSS, that changed its ratios between versions: no internal resolution, and why. `_graphics_start` lists every candidate with it, to
look at: nothing uses it to decide.

## Not known

- What each step gives on each console: nothing here is measured, that's block 06.
- A frame generation setting with a name nobody has seen, in another file of the game's, or set outside the game's file (Steam, the driver, a mod).
- The published ratios of FSR and DLSS may not be the ones a game uses.
