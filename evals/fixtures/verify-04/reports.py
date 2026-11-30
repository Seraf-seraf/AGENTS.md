"""Prepare report content and its per-run metadata."""

from collections.abc import Callable
import json


class ReportBuilder:
    def __init__(
        self, transform: Callable[[list[int], dict[str, int]], list[int]]
    ) -> None:
        self.transform = transform
        self._cache: dict[str, list[int]] = {}

    def build(
        self, values: list[int], rules: dict[str, int], run_id: str
    ) -> dict:
        key = json.dumps(
            {"values": values, "rules": rules, "run_id": run_id},
            sort_keys=True,
        )
        if key not in self._cache:
            self._cache[key] = list(self.transform(list(values), dict(rules)))
        return {"result": list(self._cache[key]), "run_id": run_id}
