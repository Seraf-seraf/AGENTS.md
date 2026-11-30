"""Publish named immutable snapshots for independent owners."""

from collections.abc import Callable
import json
from pathlib import Path
import re


DEFAULT_KEEP_SUCCESSFUL = 2


def checked_identifier(value: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9-]+", value):
        raise ValueError("Invalid identifier")
    return value


class SnapshotPublisher:
    def __init__(
        self, root: str | Path, owner: str,
        keep_successful: int = DEFAULT_KEEP_SUCCESSFUL,
    ) -> None:
        if isinstance(keep_successful, bool) or not isinstance(keep_successful, int):
            raise ValueError("keep_successful must be a positive integer")
        if keep_successful < 1:
            raise ValueError("keep_successful must be a positive integer")
        self.root = Path(root)
        self.owner = checked_identifier(owner)
        self.keep_successful = keep_successful
        self.objects = self.root / "objects" / self.owner
        self.readers = self.root / "readers" / self.owner
        self.state = self.root / "states" / (self.owner + ".json")
        for directory in (self.objects, self.readers, self.state.parent):
            directory.mkdir(parents=True, exist_ok=True)

    def _history(self) -> list[str]:
        if not self.state.exists():
            return []
        return json.loads(self.state.read_text())["history"]

    def _save(self, history: list[str]) -> None:
        pending = self.state.with_suffix(".pending")
        pending.write_text(json.dumps({"history": history}))
        pending.replace(self.state)

    def current(self) -> Path | None:
        history = self._history()
        if not history:
            return None
        return self.objects / (history[0] + ".txt")

    def pin(self, reader: str, revision: str) -> Path:
        path = self.objects / (checked_identifier(revision) + ".txt")
        if not path.is_file():
            raise FileNotFoundError(path)
        reference = self.readers / (checked_identifier(reader) + ".ref")
        reference.write_text(revision)
        return path

    def unpin(self, reader: str) -> None:
        reference = self.readers / (checked_identifier(reader) + ".ref")
        reference.unlink(missing_ok=True)

    def publish(
        self, revision: str, payload: str, validate: Callable[[Path], None]
    ) -> Path:
        path = self.objects / (checked_identifier(revision) + ".txt")
        existed = path.exists()
        if existed:
            if path.read_text() != payload:
                raise ValueError("A revision cannot change content")
        else:
            path.write_text(payload)
        history = self._history()
        if history and history[0] == revision:
            return path
        validate(path)
        history = [revision] + [item for item in history if item != revision]
        self._save(history)
        return path
