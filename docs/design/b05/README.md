# Block 05 · The first recommendation fits the game and the device: technical design

**Status: preparation.** `firstguess.py` and its tests exist; nothing reads them, nothing changes for the player.

## What's wrong today

A profile says what was measured: some watts *at* some FPS. `_load_profile` keeps the watts and puts them over the priority's
automatic FPS, whatever they were measured at, and scales from there. So 28 W measured at 45 FPS are proposed for 60, and 17 W
measured at 60 for 40; asked for 60, that one gets more than what was measured at 60. `test_firstguess.py` pins it.

## Four numbers, each its own

| | |
|---|---|
| Asked | the player's FPS: always kept |
| Reference | the profile's FPS and watts, together or not at all, on the device it says |
| Automatic | the priority's, from the device's ladder: with no compatible reference |
| Observed | what sessions gave: learning's, never here |

Watts are scaled from the FPS they were measured at. `sure` goes with them: `measured` (the reference, as it is), `estimate`
(another target, or the device's own values), `seed` (another device's, cut to this one's range: not validated here), none
(a device that isn't known: no number is made up). They feed block 04's `profile` source.

## What would change on an Ally X with Automatic FPS

In the bundled profiles, nine of the priorities' first targets: most Quality ones from 60 to 45 FPS at the same watts, a few of
Battery and Balanced. A game verified at the old target would have to be played again at the new one. The game's state would say
why: "From this game's reference: 45 FPS".

## To be decided by the owner

1. **Automatic FPS follows a compatible reference** (the plan says so): Quality at 45 where that was measured, instead of 60. Also
   for games already in use, or only for those not optimized yet? Proposed: only those not optimized yet; the others keep their
   target until the player changes it.
2. **A Battery reference at 60 FPS** (17 W): kept at 60, as the plan says, though it isn't the priority's 40. Proposed: yes, and 40 is
   offered as an estimate below it.
3. **A device that isn't known**: no watts proposed, where today there are some. Proposed: yes.

## Next, each on its own

1. `_load_profile` takes FPS and watts from here; `_fit_device` only cuts.
2. Candidates for the graphics from the file's legal values: what it has now, the compatible profile, a conservative one. Going up
   in FPS, first what's cheapest to look at; never up in textures when the memory isn't known. With its reason.
3. Internal resolution, upscaling mode and frame generation told apart where they can be; generated FPS aren't rendered ones.
