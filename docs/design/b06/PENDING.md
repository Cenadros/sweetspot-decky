# Block 06 · A test, with today's step still waiting

**Status: a proposal, tried on a bench (`tests/test_offer_pending.py`). Nothing of it is in the plugin, connected nor kept.** Made-up games, with the plugin's own learning at work.

Two agreeing sessions, and today's learning has its step recommended: it waits for the player to accept it. [INTEGRATION](INTEGRATION.md) says that a test that's only offered doesn't hold learning, and that stays. What it didn't say is what happens to a test of **another** setting meanwhile.

## What to offer and what may be applied are two questions

| | Goes by | With the shadows waiting, and the player asking for the reflections |
|---|---|---|
| What to try (`proposals.choose`) | what was measured, and the file as it is | are offered |
| How the file would be left (`prints`) | all that Optimize would write | can't be told by themselves (`others_pending`), so with real files they aren't offered |

The second one is right about Optimize, that writes both. It's wrong for a test, that has to write one.

## Side by side

| | Taken back while something waits, and worked out again | Reserved only when it's accepted |
|---|---|---|
| Another setting's test | not there in any session, till the player answers the other. The one that's waiting can be offered | offered, and concluded by itself |
| Today's learning while it's offered | the same in both: with a step waiting it learns from no session, with a test or without. A bad one may still take back a raise or fewer watts (`_reconsider`), as today | |
| From accepted to its end | the same in both: it waits | |
| Two changes put down to one | no | no: only the test's keys are written |
| What may last for ever | the test's wait | nothing of the test: it's over after 14 days without a session that counts |

What was waiting waits for its answer in both, as today. Offering the test and letting Optimize write both, as a control: no session with the change ever counts (`other_graphics`).

## Proposed

**Reserved when it's accepted, and the offer taken back only if what it was made for is no longer so.**

1. **Offered**: nothing waits for it. The values are worked out as if Optimize's own were what the file has, only to look. Not just how the file would be left: also what can still go up, that otherwise counts a raise that's waiting as done.
2. **Accepted**: it's looked at as it is **right now**, and not as the last session said: there may have been none since. Then it's worked out again. The same change, from the same values, whole print and context: it goes on, with the last sessions there are. If not, it's gone, and another one has to be accepted by itself. Why it was proposed doesn't count, nor what's waiting.
3. **Applied**: right before writing, all of that is looked at again, in the same turn. Only its own keys, all or none, and never by the button that writes all that's recommended.
4. **Till its end**, learning waits. What was waiting isn't moved nor copied, its check too: nothing to put back, and nothing to lose if the plugin stops half way.
5. **Over**, learning is free, and only the entry of that way of playing is touched:

| The player | What was waiting |
|---|---|
| Goes back | as it was |
| Goes back, and it's the very step that was tried, known for sure | answered: taken back |
| Keeps it, or makes it their own | taken back, for learning to work it out from sessions played as it is now: the shadows may not be needed any more, or the room for them may be gone. The limit in force stays |
| Any of them, and it was undoing what didn't hold or didn't help | still there: it's what was learned of that one by itself. Only a test of that very setting, kept, answers it |

Taken back is all that it noted, not only the value: a raise leaves `raised` and `spent` too, and with them there, the next bad sessions would undo a raise that never was, to under where it began. A test that's kept notes its own as learning would: raised if it went up, with the ones that go with it, and no longer raised if it went down.

### Known to be another, and not known

What's looked at both times, with no session needed: the build, whose each of its keys is (the player's, the game's), which ones go together, the print of all the graphics, and how it'd be played (limit, target, charger, screen).

| | When it's accepted | Right before writing |
|---|---|---|
| **Any of it is known to be another** | the offer is gone, and nothing's reserved | the test is over with nothing written, and learning is free at once |
| **It can't be told for once** (a file that can't be read, a limit that's pending) | nothing's reserved, and the offer is still there | nothing's written, and it waits: 14 days at the most, as any other |

What's known to be another counts though the rest can't be told: each is read apart. A limit that isn't there any more, with nothing pending, is another limit. Graphics that were read well and can't be compared are others too: one more setting is the game's by now, two places that said the same don't, or something nobody knows by its name is another. That last one may be put back by itself, and the test is over all the same: with it, no session would have counted. What was waiting is as it was in all of them.

**This departs from [INTEGRATION](INTEGRATION.md) in one thing.** There, another limit, charger or screen pauses the test till it's back. So it is here between sessions, and if it's asked for before its reference is complete. But when it's about to be written, it's over: nothing's been written, two sessions are all there is to lose, and learning isn't held for a way of playing that isn't the one there is.

### Answered late

The test is over and its change is in the file. The player may answer the next day: going back, keeping it or making it theirs. So all of it is looked at again right as they answer, in the same turn as it's written, and it's all of its keys or none (`tests/test_late_answer.py`):

| Since it was over | Any of the three answers |
|---|---|
| Any of its keys has another value, or is the player's or the game's by now | nothing's written, noted nor made theirs, not even for the others that go with it. It's as they have it, for good: with the test's value there again, it was still somebody else who put it |
| All of them are as before the test | going back is done, with nothing to write. The other two aren't followed |
| It can't be told for once: whose they are, what's learned, the file, or any of its keys in it | nothing's written, and the same answer may be given again |
| Something else changed: another setting, the limit, the build | followed: only its own keys are written, and the rest stays as they have it |
| It's played another way: priority, FPS target, screen, resolution or charger | nothing's written: each has its own learned, and the value may be that one's by now. Back in its own, it may be answered |
| It can't be written | all of it is put back as it was, the game's file, what's learned and what's theirs, and it may be answered again |
| It was answered already | nothing: neither the same answer nor another |

In all where nothing's done, what was waiting stays, and learning is free: the test was over. What it gave is remembered all the same, once.

Graphics that were waiting and are taken back are noted as they were before the test, whatever the file says by now. If what's learned was started over meanwhile, there's nothing to take back.

What nobody can see: a value that was changed and put back before anybody answered.

### Cut short

An answer is up to two changes: what's learned, and the settings or whose they are. There may be no plugin any more between one and the other. Provisional, and only in the bench (`tests/test_answer_cut.py`):

- **The test's kept in one file** with what there was before it, what it gave, how it was answered, or why it won't be followed. It's changed in one go: what there was or what there'll be, never half.
- **What's going to be done is noted there first**: each field of what's learned, as it was and as it'll be, and a print of the file to write last, that says which one it is too: put back to the letter by somebody, it's another. No file is kept whole, nor put back whole: what others changed in it isn't ours to undo.
- **What's learned goes first and the settings last.** So if it isn't there, nothing had been written; and to put it back, only what's learned has to be. That it's being put back is noted before doing it: from then on it's only put back, and what's learned being as before says nothing any more.
- **It's over in one go too**: "answered" and the end of the note are the same write.
- **It's read whole before any of it is taken**: its own fields and no other, each what it should be, agreeing with one another, and with its seal. The test by `experiment.read`, and what's learned by the shapes the plugin keeps it in. If it isn't so, it's as if it couldn't be read: no file is touched, not even what may have been left halfway, and neither an answer nor another test is taken ("unread"). What was halfway stays that way. That's why one that couldn't be read back is never written: then nothing's begun.

There's plugin again, or it couldn't be written, and all of it is looked at as it is right now, with the same checks as an answer:

| What there is | What's done |
|---|---|
| All of it, but saying so | it's said, and nothing's written again |
| Part of it or none, and all is as it was left | it's carried through |
| One of its keys has another value, or is somebody else's | no setting's written, and it's closed. What had been learned from the answer stays |
| What's learned was started over, or went on | it isn't touched. Going back, or making it theirs, is carried through; keeping it isn't, and it's closed |
| It's played another way, or it can't be written now | what was begun is put back, and it may be answered again |
| It had begun, or there was nothing to note as learned, and somebody wrote in the file that was left | it can't be told from having been done, and undone by them. No setting's written, what was begun is put back, and it may be answered again |
| It can't be told, nor put back | it stays noted and learning waits, 14 days at the most. Then it's left as it is, for good; but if that can't be written either, it's only till there's another restart |

Another answer given before anything was written, or once it's been put back, takes the first one's place. With part of it written it's too late: the first one is carried through.

What's learned that has gone on by itself is never put back.

What can't be told: that all of "mine" was done and somebody deleted the whole file of what's theirs, when there was none before. It's made theirs again. SweetSpot's own button to take it back leaves the file there, so that is told.

### Silence isn't an answer

A test's over, its change is in the file, and nobody's said anything. If it's the very step that was waiting, today's learning sees it in place and takes it as accepted (`_confirm_new`): with one session, and also with none, by only opening the panel (`game_state`, `set_panel_state`), even while it's still being tried. Its check begins, and gone back from after that, it isn't taken back: it's recommended again.

There's another way in. Where the game has nothing learned of its own (another target, screen or charger), it starts from what's learned here (`_tune_inherit`), the step on offer too, and not as an offer. The file has it because of the test, so the sessions there count, and a lesson is written over it that going back doesn't reach.

Provisional, and only in the bench (`tests/test_silent_accept.py`):

| | Learning waits, 14 days at the most | The same, and the panel waits too | That step isn't learned from |
|---|---|---|---|
| A session in the silence | not accepted | not accepted | not accepted |
| The panel's opened | **accepted** | not accepted | not accepted |
| Past the 14 days | **accepted**, by silence | **accepted**, by silence | not accepted |
| Another way of playing, with its own learned | **nothing's learned** | **nothing's learned** | it's learned as ever |
| Another way of playing, that starts from here | nothing's learned | nothing's learned | nothing's learned |

**Proposed: the third.** It's looked at in two places, `_confirm_new` and where a session is learned from (`_learn_from`), the second for what's inherited:
- **From when the test's change is written till it's answered**, there's no noting as in place what's on offer if it's of any of the test's keys, nor learning over the test's value where it's only inherited. In whatever way it's played: the file is one for all. The offer goes on being there, and its check with nothing counted.
- **It's only while it's still for them to say**: all of its keys at the test's value, and nobody else's. Another value, or the player's or the game's now, and it's over as if they had answered then ("changed", "the player's", "the game's"): it holds nothing more, though nobody ever answers, and what the test gave is noted all the same. As it was before the test, it holds nothing either, and going back may still be answered. If it can't be told for once, it's as it was.
- **It doesn't run out.** Where the step's on offer nothing's learned meanwhile, as today with any that hasn't been taken. Each answer does what it'd have done at once.
- **Pressing Optimize is an answer**, once the test's over and if that step is among what it writes: they've asked for it by its name. Only for the test there is then, and not for the next one. It's noted as in place, its check begins, and the test isn't asked about any more ("taken"). What couldn't be kept of that is kept as soon as it can be; if there's a restart first, it's lost, and it's asked again.
- **An answer given up halfway** ("left") is no answer: it goes on being barred.
- **If the test's note can't be told**, nothing on offer in that game is noted by itself, nor is anything learned where it's only inherited; pressing Optimize still notes it, if the note's damaged ("Optimize with an answer halfway").

What the panel asks for gets the plugin's own answer for an offer that goes on being there (`NOT_TOLD`), and it doesn't ask again. In the plugin it'd be looked at inside `_confirm_new`, in the learning's turn, with the offer as it is then.

### Optimize with an answer halfway

An answer's noted and couldn't be carried through nor put back ("Cut short"), and they press Optimize. It's a decision too, and newer. As it is, it's written whatever's halfway, and what's noted goes on afterwards by itself: a "back" that hadn't begun undoes the step they've just asked for by its name, and a "mine" makes it theirs and takes it out of what's recommended. With what's learned half changed, Optimize writes by that, and once it's put back it's in nobody's recommendation.

Provisional, and only in the bench (`tests/test_optimize_halfway.py`):

| | The answer first, and then it's written, whatever comes of it | Nothing's written while there's one | Both |
|---|---|---|---|
| It can be written by now, and nothing had begun | "back" is carried out **over the newer one**, and Optimize writes something else than they saw | nothing's written, and **they can't say it** though it could be | the newer one is followed, if it writes the test's value; if not, the older one is, and nothing's written unless it's still what they saw |
| Nothing can be written but the game's file | it's written, and **undone later** | nothing's written | nothing's written |
| What's learned had been changed | it's written by what's **half changed** | nothing's written | it's put right first; if that can't be, nothing's written |

**Proposed: both.** Before Optimize writes anything:
- **Nothing of the answer had begun, and the test's step is in what Optimize would write:** this one takes its place, as any other answer given in time ("Cut short"). The older one is taken out of the note first; then it's written, and then it's noted as an answer ("taken").
- **It had begun, or what Optimize writes isn't the test's value:** the older one is seen to first, as after a restart. One that was being put back is put back, and then neither has been followed: it's asked again.
- **Another value for that step** is a choice made here, and could be the other way round: it may be that they want that one, or that they were only after the rest. The older one is about that very step, so it goes first, and nothing's written behind their back. But after a "mine" the step is theirs, and pressing again doesn't change it. A setting Optimize doesn't write isn't spoken of at all, and its answer isn't lost.
- **It's only written if nothing's halfway any more, here and in the note.** Else nothing is, and it's said: there's no order kept for later, that would be carried out over who knows what. They press again.
- **Nor if seeing to it changed what they had on the screen.** The plugin tells already (`seen`, "proposal_changed"): they see it as it is now, and press if they want that.
- **One that was left only till there's a restart**, for not even that could be noted, still is in the note. It's noted before anything's written.
- **A note that couldn't be read for once** is read again. If it can't be yet, nothing's written. Damaged, nobody will take up what it says, and it's written. It isn't there any more: there's nothing halfway.

If Optimize fails after the older one gave way, or there's no plugin any more, neither has been followed: the step isn't taken as accepted, and it's asked again. If it had written, and that it's "taken" couldn't be noted, it's asked again too, with the step in the file: never undone by itself.

### An Optimize that waits

With the game open, Optimize is queued and written as it's closed (`queue_graphics`, `_write_queued`), or as the plugin starts if there was none, or later if it couldn't be then. Right before writing, the plugin looks at whether what's proposed, the priority and the FPS target are still those they saw. It knows nothing of a test: an answer that was halfway as they pressed is carried through afterwards over what was written; and one given since, or a step that's on offer again after going back, doesn't stop the old order. Looked at only as it's written, as if they were pressing then ("Optimize with an answer halfway"), an answer that's newer gives way to an order that's older, and a test that wasn't over as they pressed is taken as answered.

Provisional, and only in the bench (`tests/test_optimize_queued.py`), that drives the plugin's own queue with sessions that are made up:
- **What's older is told as they press, and not at the close.** An answer of which nothing had begun gives way then, once it's known that it'd be queued; if that can't be noted, it isn't queued, and it's said. One that had begun can't be seen to with the game open: it stays, and goes first at the close.
- **What there was of the test goes with the request**: which test, how it stood, the values of its settings then and the ones this press would leave, and whether pressing was an answer to it. It's written with the request, so it's there after a restart.
- **An answer given while it waits is newer.** If it leaves another value than the request for that step, the request ends before anything of the answer's noted, whatever comes of it afterwards. It can't be ended: the answer isn't begun ("unwritten"), and it's given again. If it leaves the same, both stand.
- **It's looked at again once the game's closed**, and at the write itself, where the plugin looks at the priority. Not before: an answer that's halfway goes first, and it may have to write the game's file. It can't be seen to, or its note can't be read for once: the request goes on waiting. Another test accepted since, a note that's damaged by now, or a request that says nothing of the test: it's over, and it isn't written.
- **If the test was still open as they pressed** (not even tried yet, being tried, or over and not answered), its step is looked at too: at a value that's neither the one there was nor the one asked for, or gone from the file since, somebody changed it, or the test itself did, and the request's over. Answered already as they pressed, its settings are any others. With no file to read, it's the plugin that says so: over, and told.
- **An answer that had begun and they give another by then:** the one that's being carried through is the one that counts against the request. If it was being put back already, it doesn't.
- **It's an answer ("taken") only once it's written**, if it was one as they pressed, nobody has given another since, and the step isn't the player's or the game's by now. Waiting, cancelled, given up or failed, nobody's said anything: the step isn't noted as in place, and it's asked.
- **Cancelling it doesn't bring back** the older answer that gave way to it: it's asked again. A later press takes the place of the one before, with what there is by then; also one that's written at once, with the game closed, and in that same write. If it fails, the one before is still there.
- **It fails for good:** it's over, and never tried by itself later. For now (another process has the files, the game's open again): it waits, and it's all looked at again.

The plugin's own readers (`_load_overrides`, `_get_last`) say the same of a file that isn't there and of one that can't be read. Taken as they are, one that's damaged would pass for "nobody's", and it'd be written over. The bench reads them apart.

## Case by case

| | |
|---|---|
| Another step of the same setting | kept, the other goes with its check. Gone back, it's still there: nobody tried that one |
| Stopped, or with only a hint | nobody answered: it's still there |
| Some that go together | they wait as one and are tried as one. With one of them the player's or the game's by now, an offer of both is gone when it's accepted, and none is made of half |
| Another build | offered: gone. Accepted: it ends, played since or not, with nothing concluded. What was waiting is still recommended |
| Another limit, or the file, the player's or the game's by now | offered: gone. Accepted: over right before writing |
| Turned down | learning never waited, and what's waiting is there |
| Left, before or after it's written; or never gone on with | free at once, or after those 14 days |
| Optimize pressed before it's written | the reference isn't there any more: over |
| Optimize pressed with it written | the priority's are written, what was waiting too. It's over as the player's (`edited`), with nothing put down to either |
| A check that was open | it doesn't have to end first. Gone back, it goes on where it was; with another setting's change kept, the plugin's own rule lets it go. With one of its own setting it wouldn't, and its two sessions would be of two steps: the test's answer has to take it out |
| Watts waiting | the test doesn't write them. As with the rest: there if it's gone back, worked out again if it's kept |

## Open: it has to be solved before connecting it

- **What a test and its answer are kept in** ("Cut short") is the bench's: its place, when it's let go of, and its turn with the rest of the plugin's files. If it's damaged, the bench writes nothing over it, no answer is followed, no other test is accepted and what was halfway is never carried through nor put back; how it's got out of, and whether learning waits then, are to be decided.
- **Writing the test itself**, and not its answer, may be cut too: its change in the file, and nothing that says it's there. The bench doesn't try it.
- **A note that can't be read back** is never written, and then each answer is "unwritten" every time, though there's no use in trying again: it needs a reason of its own. And one kept by an earlier version, with other fields, would be refused: it has to be brought up to date before it's checked.
- **A power cut**, and not only no plugin: changed in one go isn't yet on the disk. It needs its `fsync`, of the file and of its folder. The bench only cuts between one write and the next, or halfway of one.
- **A game's file that's a link**, or with its own permissions: changing it in one go puts another in its place. The bench has none.
- **A resolution the game stops saying**, as in a window mode that can't be told, leaves the answer waiting for as long as it lasts. And if the test had none known and now there's one, that change isn't noticed.
- **Once it's written**, that one of its keys is somebody else's, or the build another, is only seen with the next session, or when it's over. Till then learning waits.
- **Some that can't be read and don't say so**: a damaged profile of the player's, with one of the plugin's own for that game, gives that other one (`_read_profile_file`); and what a table can't read comes out as settings that aren't there. The helper's limits, if they can't be read, come out as none; Power Control, as if it were on; and SteamOS Manager, while it isn't up yet, as another source of power. Any of them may end a test that was good. Nothing's written in any.
- **Learning doesn't know what a test answered.** Gone back from the shadows, known for sure to give nothing, two sessions later today's learning has the very same step waiting again. `choose` doesn't offer it, by its log or its notes; but the button would write it. [ANSWERS](ANSWERS.md) proposes how to tell it, and tries it. To write `cpu_limited`, as its own check does, would say more than was seen: that no graphics help.
- **Writing only some keys** isn't something Optimize does today: the bench does it on a made-up `ini`. It needs its backup, its read back, its way back and its applied record, or on closing the game it'd be told as changed from outside.
- **What the player is told** when an offer is gone as they accept it, or with two things on offer at once: it needs its design, and the owner's validation.
- **A step nobody's answered about** ("Silence isn't an answer") shows as an improvement on offer that's in the file already: what the panel says then, and how it asks, needs its design and the owner's validation. And that way of playing learns nothing more till there's an answer.
- **An answer given up halfway has no question left**: the step goes on being barred, and the only way out is Optimize, or putting another value. Whether it's asked again is to be decided.
- **Optimize when nothing of the bench's can be noted** (no room, or the note can't be written) doesn't write while an answer's halfway, however long that takes, though the game's file could be. What the panel says then, and of an answer that gave way, is to be designed, with the owner's validation.
- **A note that's there and can never be read** (no permission) keeps Optimize from writing for good, a restart or not: there's no telling whether an answer's halfway, and the 14 days don't count. It needs a way out.
- **A note of another version** is refused like a damaged one, and Optimize is written. If a version that can read it comes back, it'd carry through what it says over that. It has to be told from real damage once there's more than one version.
- **Optimize for another priority** than the test's, with an answer halfway, isn't looked at: the bench only presses the test's.
- **An Optimize that waits and isn't written in the end** is only told if it failed. That it ended because of an answer, or of something changed by hand, has to be shown: it's to be designed, with the owner's validation.
- **Whose the game is**, for a shortcut that opens another by now, has to be known before an answer that's halfway is seen to: the plugin looks at it for the write, and the bench has only Steam's games.
- **A setting changed by hand while it waits**, and that isn't the test's, is written over, as the plugin does today: it can't tell the player's change in the game from the game writing its file.
- **Going back with the game open** can't write the game's file: in the bench it's put back and asked again. Whether an answer waits for the close too is to be decided.
- **Putting the test's value there by hand** in the silence, when it was there already, can't be told from saying nothing.
- **What's learned isn't set apart**, only the values. With a raise waiting that's in `raised` already, `choose` might take going back from it as today's step, though it never was.
- **"Lowering the graphics doesn't help"** (`cpu_limited`) stays after a test that showed the opposite is kept.
- **Unreal's second place**: a test names both, and learning only the group. The answer to the very step that was waiting is recognised all the same (tried in [ANSWERS](ANSWERS.md)'s bench): by leaving out whatever learning didn't note, which should be only the known second places. Kept, both would be noted as learned, and learning only notes the group.
- **What there was before what's waiting isn't noted anywhere**, but for what spends room. The limit that's left is the one in force: if the player set another by hand meanwhile, that one would be noted as learned. And if they make their own the very setting whose undo was waiting, the step that didn't help stays noted under it. It'd have to be noted as the step is recommended.
- `_reconsider` goes on with a test accepted, and may take back what was waiting to spend room. It seems right; it's to be decided.

## Seen on the way, in the plugin as it is

A check only counts sessions at the limit it began with. Another target drops it, but another limit doesn't: while that limit lasts, no session teaches anything of that way of playing. That's why a test can't wait for it. It isn't touched here.

Each screen, charger and target has its own step waiting. The bench plays in one.
