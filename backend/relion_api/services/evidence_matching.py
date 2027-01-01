"""Deterministic, conservative evidence-to-test association."""
from __future__ import annotations

import re
from pathlib import PurePosixPath
from typing import Any


def _normalise(value: str | None) -> str:
    return re.sub(r"[^a-z0-9]+", "", (value or "").casefold())


def _suite_name(suite: str | None) -> str:
    value = (suite or "").replace("\\", "/").rsplit("/", 1)[-1]
    value = value.rsplit(".", 1)[-1]
    return _normalise(value)


def match_evidence_to_test(source_path: str | None, tests: list[Any]) -> int | None:
    """Match only unique exact path-segment identifiers; ambiguous evidence stays unassigned.

    Test names are matched against complete path segments, not arbitrary substrings.
    Suite class names are a weaker fallback. Existing explicit associations should
    take precedence and are handled by callers.
    """
    if not source_path:
        return None
    segments = {
        _normalise(PurePosixPath(part).stem)
        for part in PurePosixPath(source_path).parts
        if part not in {".", ".."}
    }
    candidates: list[tuple[int, int]] = []
    for test in tests:
        name = _normalise(getattr(test, "name", None))
        suite = _suite_name(getattr(test, "suite", None))
        if name and name in segments:
            candidates.append((3, int(test.id)))
        elif suite and suite in segments:
            candidates.append((2, int(test.id)))
    if not candidates:
        return None
    best_score = max(score for score, _ in candidates)
    best_ids = {test_id for score, test_id in candidates if score == best_score}
    return next(iter(best_ids)) if len(best_ids) == 1 else None
