"""Not a test: which temporary files an operation really made (advisor/filesafe.py), for the ones that cut it short."""
import json
import os
from pathlib import Path


class Made:
    """While it's on, each one made is known by its drive and inode as it was made, and not by its name."""

    def __init__(self, filesafe):
        self.fs, self.seen = filesafe, {}

    def __enter__(self):
        self.tell = self.fs.Temps._tell

        def tell(temps):
            for t, ident in temps.own.items():
                self.seen.setdefault(t, tuple(ident[:2]))
            return self.tell(temps)
        self.fs.Temps._tell = tell
        return self

    def __exit__(self, *_):
        self.fs.Temps._tell = self.tell

    @staticmethod
    def _same(t, ident) -> bool:
        try:
            st = os.lstat(t)
        except OSError:
            return False
        return (st.st_dev, st.st_ino) == ident

    def there(self) -> list:
        """The ones made that are still there, and themselves."""
        return sorted(t for t, ident in self.seen.items() if self._same(t, ident))

    def moved(self, was: Path, now: Path) -> list:
        """The ones made in a folder that has another name since, where they are. Only a cut leaves them: with the plugin still running it goes after them."""
        return sorted(str(now / Path(t).name) for t, ident in self.seen.items() if Path(t).parent == was and self._same(now / Path(t).name, ident))

    def unproved(self, journal: Path) -> list:
        """To be asked right after the cut: the one the journal can't tell to be SweetSpot's, that has to stay. There's one at the most, the one being
        made: it isn't noted yet, and then nothing's been written to it; or it's noted, and when it last changed isn't."""
        noted = (json.loads(journal.read_text()).get("temps") or {}) if journal.exists() else {}
        out = [t for t in self.there() if not self.fs._is_own(Path(t), noted.get(t))]
        assert len(out) <= 1, out
        for t in out:
            assert t == list(self.seen)[-1], f"{t} isn't the one that was being made"
            assert os.lstat(t).st_size == 0 if t not in noted else noted[t] == [*self.seen[t], None], (t, noted.get(t))
        return out
