"""Counterfactual invariance testing for feature builders.

Assertions check the timestamps you *recorded*.  Counterfactual tests check
the code you *ran*: mutate everything that was not knowable at the cutoff,
rebuild the features, and require bit-for-bit identical output.  If a
future result can move a past feature, the builder leaks -- whatever its
filters claim.

Always pair it with a positive control: mutate something that *was*
knowable and require the output to change.  Without that, a builder that
returns constants passes every invariance test.
"""
from __future__ import annotations

import copy
from dataclasses import dataclass, field
from typing import Any, Callable


@dataclass
class CounterfactualResult:
    invariant: bool
    diffs: list[str] = field(default_factory=list)
    positive_control_changed: bool | None = None

    @property
    def ok(self) -> bool:
        if not self.invariant:
            return False
        # A positive control that did not move means the test itself is blind.
        return self.positive_control_changed is not False

    def __str__(self) -> str:
        status = "PASS" if self.ok else "FAIL"
        lines = [f"counterfactual {status}: invariant={self.invariant}"]
        if self.positive_control_changed is not None:
            lines.append(f"positive control changed output: {self.positive_control_changed}")
        lines += [f"  diff: {d}" for d in self.diffs[:20]]
        return "\n".join(lines)


def _diff(before: Any, after: Any, path: str, out: list[str]) -> None:
    if type(before) is not type(after):
        # int/float mixes that compare equal are not leakage.
        if isinstance(before, (int, float)) and isinstance(after, (int, float)) and before == after:
            return
        out.append(f"{path}: type {type(before).__name__} -> {type(after).__name__} ({before!r} -> {after!r})")
        return
    if isinstance(before, dict):
        for key in sorted(set(before) | set(after), key=repr):
            if key not in before:
                out.append(f"{path}.{key}: appeared ({after[key]!r})")
            elif key not in after:
                out.append(f"{path}.{key}: disappeared (was {before[key]!r})")
            else:
                _diff(before[key], after[key], f"{path}.{key}", out)
    elif isinstance(before, (list, tuple)):
        if len(before) != len(after):
            out.append(f"{path}: length {len(before)} -> {len(after)}")
        for i, (b, a) in enumerate(zip(before, after)):
            _diff(b, a, f"{path}[{i}]", out)
    elif before != after:
        # NaN != NaN; two NaNs in the same cell are not a diff.
        if isinstance(before, float) and before != before and after != after:
            return
        out.append(f"{path}: {before!r} -> {after!r}")


def counterfactual_check(
    build_fn: Callable[[Any], Any],
    data: Any,
    mutate_after: Callable[[Any], Any],
    *,
    mutate_before: Callable[[Any], Any] | None = None,
) -> CounterfactualResult:
    """Rebuild features under mutated futures and demand identical output.

    ``build_fn`` takes the dataset and returns features (dicts/lists/scalars).
    ``mutate_after`` receives a deep copy of ``data`` and returns a version
    where only post-cutoff information changed (future results, closing
    prices, later corrections...).  ``mutate_before`` is the positive
    control: it changes pre-cutoff information and *must* move the output.
    """
    baseline = build_fn(copy.deepcopy(data))
    mutated = build_fn(mutate_after(copy.deepcopy(data)))
    diffs: list[str] = []
    _diff(baseline, mutated, "features", diffs)

    control_changed: bool | None = None
    if mutate_before is not None:
        control = build_fn(mutate_before(copy.deepcopy(data)))
        control_diffs: list[str] = []
        _diff(baseline, control, "features", control_diffs)
        control_changed = bool(control_diffs)

    return CounterfactualResult(
        invariant=not diffs,
        diffs=diffs,
        positive_control_changed=control_changed,
    )


def assert_counterfactual(
    build_fn: Callable[[Any], Any],
    data: Any,
    mutate_after: Callable[[Any], Any],
    *,
    mutate_before: Callable[[Any], Any] | None = None,
) -> CounterfactualResult:
    result = counterfactual_check(
        build_fn, data, mutate_after, mutate_before=mutate_before
    )
    if not result.ok:
        raise AssertionError(str(result))
    return result
