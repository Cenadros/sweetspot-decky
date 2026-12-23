# Block 05, second part · The graphics to start with

**Status: read only.** `rendering.py` and `candidates.py` (pure) and `_graphics_start` work on the game's own file. Nothing shows them
and Optimize writes what it did: connecting them changes what's proposed, and needs the decisions below.

## How the image is drawn (`rendering.py`)

| | From | |
|---|---|---|
| Internal resolution | the game's resolution and its render scale | how many pixels are drawn |
| Upscaling | its switch, its mode, or which one is used | while it's on, its mode says how many, whatever the scale says |
| Frame generation | its switch | frames nobody drew: `rendered()` gives no FPS while it's on or not known to be off |

What isn't said isn't assumed: a bare number that may be a menu's position, a scale written twice that doesn't agree, two upscalers
and nobody says which, or nothing at all, give no internal resolution and say why. An upscaler's mode is told by its words, never by
its number.

## What there is to choose from (`candidates.py`)

`now`; the priority's `own`; each lighter priority's, that's already a set chosen to go together and has its own reference; and
`richer`, one setting one step up. Every value is one the file takes: the one it has, one its menu lists or one on its known scale.
What isn't is left out and says why. Hidden settings aren't touched, the two places of an Unreal group move together, textures never
go up (nobody knows how much memory is left), and a lighter set raises nothing.

## The same game at 30, 40, 45, 60 and 90 FPS

Quality, a made-up game with references of 45 (documented), 60 at 25 W and 60 at 17 W (measured), on the Ally X:

| FPS | Starts from | Why | Drawn |
|---|---|---|---|
| 30, 40 | its own | more image needs room nobody has measured | 1280×720 |
| 45 | its own | its reference | 1280×720 |
| 60 | Balanced's | the least that is known to reach it (measured) | 1129×635 |
| 90 | Battery's | the closest there is; it may not be enough | 960×540 |

With no reference of this very console (the Deck, or a game nobody knows) they're the same at any FPS: there's no reason to lower
them that isn't a guess. A way of playing already applied or played keeps its own: sessions change that, one setting at a time.

## To be decided by the owner

1. **More FPS than the priority's graphics are known to give, in a game not in use at that target**: start from the lighter set, and
   its watts with it (Quality at 60: Balanced's graphics at 25 W, measured, instead of its own at 30 W, that may not reach it).
   Proposed: yes, and it says so under the state.
2. **Fewer FPS in Quality**: the image isn't raised till there's measured room (block 06). Proposed: yes.
3. **Frame generation on, or not known to be off**: a session says how it went and never verifies a target of rendered FPS, nor
   spends margin. Proposed: yes. SweetSpot never turns it on.

## Not known

- How much each step gives on each console: nothing here is measured, that's block 06.
- The ratios of each upscaling mode are the published ones; a game may use its own.
- Upscaling or frame generation set outside the game's file (Steam, the driver, a mod) isn't seen.
