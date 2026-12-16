"""Synthetic example: the same-weekend leakage trap.

Fictional teams, fictional results.  Team B plays Sunday 12:30; its
"goals in the league so far" feature is computed at a cutoff 24h before
kickoff (Saturday 12:30).  Team A plays Friday 20:00 -- after the cutoff,
before B's kickoff.  A builder filtering on ``match_date < B's date``
includes A's Friday result and leaks.  Filtering on
``available_time <= cutoff`` (kickoff + 3h, when the result is knowable)
does not.  The counterfactual check proves which builder is which:
change A's Friday score and watch B's feature.
"""
from datetime import datetime, timedelta, timezone

from cutoffcheck import SourceTracker, assert_counterfactual, counterfactual_check

UTC = timezone.utc


def make_matches(friday_goals: int = 4) -> list[dict]:
    return [
        # Played the previous weekend: knowable long before the cutoff.
        {"team": "A", "kickoff": datetime(2026, 8, 8, 15, 0, tzinfo=UTC), "goals": 2},
        {"team": "B", "kickoff": datetime(2026, 8, 8, 17, 30, tzinfo=UTC), "goals": 1},
        # Friday night: after B's Saturday-12:30 cutoff, before B kicks off.
        {"team": "A", "kickoff": datetime(2026, 8, 14, 19, 0, tzinfo=UTC), "goals": friday_goals},
    ]


B_KICKOFF = datetime(2026, 8, 15, 11, 30, tzinfo=UTC)
CUTOFF = B_KICKOFF - timedelta(hours=24)  # PRE24-style cutoff


def available_time(match: dict) -> datetime:
    """A result is knowable when the match ends, not when it starts."""
    return match["kickoff"] + timedelta(hours=3)


def build_leaky(matches: list[dict]) -> dict:
    # BUG: filters by calendar date only, so Friday's result slips in.
    total = sum(m["goals"] for m in matches if m["kickoff"].date() < B_KICKOFF.date())
    return {"league_goals_before_b": total}


def build_strict(matches: list[dict]) -> dict:
    tracker = SourceTracker()
    total = 0
    for m in matches:
        if available_time(m) <= CUTOFF:
            total += m["goals"]
            tracker.observe(available_time(m))
    tracker.assert_within(CUTOFF)
    return {
        "league_goals_before_b": total,
        "max_source_time": tracker.max_source_time.isoformat() if tracker.max_source_time else None,
    }


def mutate_future(matches: list[dict]) -> list[dict]:
    for m in matches:
        if available_time(m) > CUTOFF:
            m["goals"] = 9
    return matches


def mutate_past(matches: list[dict]) -> list[dict]:
    for m in matches:
        if available_time(m) <= CUTOFF:
            m["goals"] += 5
    return matches


if __name__ == "__main__":
    print("leaky builder:", counterfactual_check(build_leaky, make_matches(), mutate_future))
    print("strict builder:")
    result = assert_counterfactual(
        build_strict, make_matches(), mutate_future, mutate_before=mutate_past
    )
    print(result)
    print("strict features:", build_strict(make_matches()))
