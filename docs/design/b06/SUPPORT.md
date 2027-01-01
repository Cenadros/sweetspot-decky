# Block 06 · What a decision went by: whose each vote and each look is

**Status: a pure module, `advisor/support.py`. Nothing in the plugin calls it, nor is anything of it kept.** Today's learning decides, writes and answers as it did.

An entry of `tune.json` keeps its votes (`votes`) and the looks at a step that's being checked (`check["after"]`), and not of which session each one is. [DECISION](DECISION.md) says which of them a decision went by. This
says whose they are, and whether they prove anything: they may be of another installation, of an older version, or of a session that wasn't seen whole.

| | |
|---|---|
| `counted(notes, was, now, said, who, row)` | the notes of an entry once a session is over. `was`, `now`: the entry before it and after. `said`: what `main.py` says it decided. `who`: `origin.who()`. `row`: the session, as the history keeps it |
| `judged(notes, was, said, who, row, rows, places)` | what a decision went by, one by one, and whether all of it is known to be of here: `{"credited", "together", "supports": [{"what", "ago", "state"}]}`. `notes`, `was`: from before the session. `rows`: the game's history, with this session in it. `places`: `{key: [[file, key], …]}`, where each of the settings being checked is written, with the second place that Unreal's have, and the file by the name the session's print uses (the first, if it has several) |

## The notes

They go next to the entry, one for each and in the same order: `{"votes": […], "step": […], "after": […]}`. Each is `{"sid", "of"}`, the session's own name and a seal of that very vote or look, the game, the way of playing (with its
target, screen, resolution and charger) and this console; or nothing, if it isn't known. A look's says which check it's of too. `step` is whose the two votes the step came from were: they're gone as it starts, and what's
measured after it is put next to what they gave.

- **The list doesn't say which vote went.** With eight alike, one more leaves it the same. It's told by `voted`; with nobody saying it, a full list is nobody's.
- **A version that doesn't note may leave the list as it was**, with the notes of others: it lets one more in when there are eight alike, or it takes the votes out and another one just like them comes. If the history has a session that
  isn't noted and says the same as one of the votes a decision goes by, since the first of those, it isn't credited; also if that one really didn't vote, unless it says nothing to who learns. A step that came from such a vote isn't
  credited as its check ends either. **A damaged row in there goes by what can still be read of it**, with a name or without: with something in any place that `main.py` wouldn't write
  there, only what's well said and is otherwise (other FPS, target, limit, charger, screen, graphics, version…) tells that it isn't that vote. If nothing does, it may be, and it isn't credited. What `main.py` itself writes when
  something isn't known (no resolution, no version, whether it was plugged in, no context at the close), a trial's, or what an older version didn't say isn't damage. A session
  that says it was played optimized and nothing of how is refused too, though `main.py` may leave one so if the game was never open by itself. A value that could be there and is wrong can't be told from a good one. With it out of the history too, nobody would know.
- **Which FPS**: a vote or a check that says `by: "verdict"` is put next to the FPS its session was judged by; one from before, that doesn't say it, next to the session's own.
- **A list that isn't how it'd be after that session is nobody's**, and a vote that was changed isn't the one that was sealed.
- **An update of the game** takes the votes and the check, and their notes with them. Another target, screen or charger is another entry. Another game, console or installation can't open the seals; back at its own, they stand as they were.
- A session that wasn't seen whole, that isn't known to be of here, or that says another thing than what's put down as its own, votes as ever and leaves its place empty.
- A change of the entry that isn't a session's (it's applied, the panel is opened, an offer is taken back) is given with `voted` false.

## Whether it proves anything

Asked each time it's needed, of the sessions there are then, and not once and for all: the first part of a launch doesn't know that it'll be cut. A decision is `credited` only with **everything it went by** proved, each a different session, and `together`:

| Decision | It goes by |
|---|---|
| a change in the graphics or in the watts | two votes, this session's and the last one played just like it |
| it settled | the last three, and all of them held (`ok`) |
| a check that ended (`checked`, `undo`) | the last two looks that measured something, and the two sessions its step came from. Those gave the `base`; the four were played alike but for their graphics; the two of each side with the same ones; between the sides, only the settings of the step are others: the one it's about goes from `before` to where the step left it, and the ones that go along are where the step left them; and `learn.py` makes of it what's said |

**A check asks for more than whose they are**, for its sessions may all be of here and tell of something else: the player changes another setting half way, or never puts the step in; or one that the entry says went along didn't, for the player has it fixed at another value or the game sets it by itself. Nor is it known when the
game writes a setting back in another form than the entry's (`True` for `1`), that `main.py` does take for the same. `main.py` decides all the same, as it always has, and this
doesn't credit it. It's told by all the graphics each session was played with (`whole`, [IDENTITY](IDENTITY.md)): one that doesn't have them, or without knowing where the settings are, and it isn't known.

| `state` | |
|---|---|
| `proved` | noted, whole by `identity.proving` with all the rest, of this console, and it says what's put down as its own |
| `missing` | nobody noted whose it is: from before, or of a session nobody could name |
| `invalid` | the seal isn't of this vote or look, game, way of playing or console, or there's no such vote |
| `unproven` | its session has parts, two stories, or is one nothing is learned from (a trial's, cut short, warming up, with its graphics unconfirmed) |
| `elsewhere` | it isn't known to be of this console |
| `disagrees` | the session says another thing, or it was another version or somewhere else |
| `repeated` | it's already counted: one session is one |
| `out_of_history` | see below |

Whatever isn't `proved` is an abstention, and says nothing against it. Nor is `credited` all there is to ask: whether the value it goes back to is known is `origin.py`'s to say.
What kind of vote each one was (`gpu`, `spare`…) and which change they ask for is taken on `main.py`'s word, but for settling. And that the rows are of that game and the entry is of that way of playing is for whoever asks.

## Out of the history

`sessions.json` keeps the last 30 sessions of a game, and a vote may be older than that. Then nobody can ask its session whether it was whole, nor whether it says what was put down.

- **It isn't believed**, though its seal is right: that only says that it was noted, and it was noted before knowing whether it would be cut. The decision isn't credited.
- **It isn't said to be false either**, nor mistaken for one nobody noted (`missing`) or that proves nothing (`unproven`). Its note stays, and if its session is there again it's asked as any other.
- **What was credited in its day isn't gone over again by this**: a value has its own origin, sealed as it was decided. Whoever reads it later, with its session out of the history, knows that it was credited then, and no more.
- A launch in parts can't pass for a whole session by losing one: the first part goes out first, and the others say themselves that they aren't whole (`identity.opened`).
  If a later part never got into the history, the first one does look whole.
- `evidence.json` keeps some sessions longer, without everything that's asked here. They aren't taken in their place.

## Tried

`tests/test_support.py`, on made-up sessions: whose each one is as it's cut, with votes all alike, another version, target, game, place, console and installation, and a launch that's loaded again half way; each reason not to believe one; decisions said to
have gone by fewer, by others or by the same one twice; damaged data; nothing of it in what goes out; and random lives next to who really voted.

`tests/test_support_real.py`, next to the origins' bench as the plugin's real learning goes through all its lives. The bench keeps its own notes and gives its own answer, of whose the votes, the looks and the step's sessions are; the
module looks at the same apart, and they have to agree in each decision. **The only differences allowed are where a test makes false what `main.py` says of that very decision** (its real word is kept apart), and there it's the module that
doesn't believe it. Nothing's learned, shown nor written otherwise. In two things they go by different rules, each with its own test: a session out of the history, that the bench doesn't ask; and a check played with something else, that
it doesn't look at.

## What it needs before it's connected

- `said` ([DECISION](DECISION.md)), and `judged` asked before the entry is written, with the session already in the history.
- A place for the notes, that goes where the entry goes (`custody` too). What leaves the plugin is already without them ([EXITS](EXITS.md)): they go under `support`, in the entry and nowhere else ([NOTES](NOTES.md)), and `outward.tune` takes them out by
  where they are. Not by their name wherever it is: a game may have a setting called just that.
- What `main.py` leaves out of an entry before working on it doesn't touch its votes nor its check; if it ever did, the notes have to go through the same.
- `main.py` doesn't write an entry that's left as it was, and with eight votes alike the notes do move: they have to be written all the same: `_update_tune` does it when it's given a `note` ([NOTES](NOTES.md)), and nobody gives it yet.
