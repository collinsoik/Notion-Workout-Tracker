from dataclasses import dataclass
from typing import Optional
from enum import Enum
import re

from .notion_client import ExerciseEntry
from .config import get_weight_increment, get_progression_settings


class Confidence(Enum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


@dataclass
class SuggestionResult:
    """Result of weight suggestion calculation."""
    suggested_weight: Optional[float]
    confidence: Confidence
    reason: str
    should_update: bool


def parse_sets_target(sets_target: str) -> tuple[Optional[int], Optional[int], Optional[int]]:
    """
    Parse a sets target string like "4x6-8" or "3x10-12".
    Returns (sets, min_reps, max_reps).
    """
    if not sets_target:
        return None, None, None

    # Match patterns like "4x6-8", "3x10-12", "4x6"
    match = re.match(r"(\d+)x(\d+)(?:-(\d+))?", sets_target)
    if match:
        sets = int(match.group(1))
        min_reps = int(match.group(2))
        max_reps = int(match.group(3)) if match.group(3) else min_reps
        return sets, min_reps, max_reps

    return None, None, None


def was_successful_session(entry: ExerciseEntry) -> bool:
    """
    Determine if a workout entry was successful (completed all target reps/sets).
    """
    # Must have weight recorded
    if entry.weight is None:
        return False

    # Must have reps recorded
    if not entry.reps:
        return False

    # Parse the target
    target_sets, min_reps, max_reps = parse_sets_target(entry.sets_target)

    if target_sets is None:
        # Can't determine target, assume successful if has data
        return True

    # Check if completed enough sets
    if len(entry.reps) < target_sets:
        return False

    # Check if each set met minimum reps
    for rep_count in entry.reps[:target_sets]:
        if min_reps and rep_count < min_reps:
            return False

    return True


def count_consecutive_successes(history: list[ExerciseEntry]) -> int:
    """
    Count how many consecutive successful sessions at the current weight.
    History should be sorted by date (most recent first).
    """
    if not history:
        return 0

    current_weight = history[0].weight
    consecutive = 0

    for entry in history:
        # If weight changed, stop counting
        if entry.weight != current_weight:
            break

        if was_successful_session(entry):
            consecutive += 1
        else:
            # Non-successful session breaks the streak
            break

    return consecutive


def detect_stagnation(history: list[ExerciseEntry], threshold: int = 4) -> bool:
    """
    Detect if the user has been stuck at the same weight for too many sessions.
    """
    if len(history) < threshold:
        return False

    first_weight = history[0].weight
    same_weight_count = sum(1 for e in history[:threshold] if e.weight == first_weight)

    return same_weight_count >= threshold


def get_last_successful_weight(history: list[ExerciseEntry]) -> Optional[float]:
    """Find the most recent weight where the user completed all reps/sets."""
    for entry in history:
        if was_successful_session(entry):
            return entry.weight
    return None


def format_reps_summary(entry: ExerciseEntry) -> str:
    """Format reps for display, e.g., '8,8,8,8' or '3x8'."""
    if not entry.reps:
        return "?"

    # Check if all reps are the same
    if len(set(entry.reps)) == 1:
        return f"{len(entry.reps)}x{entry.reps[0]}"

    return ",".join(str(r) for r in entry.reps)


def calculate_suggested_weight(movement: str, history: list[ExerciseEntry]) -> SuggestionResult:
    """
    Calculate the suggested weight for an exercise based on history.

    Logic:
    1. If no history, don't suggest (leave blank)
    2. If hit target reps/sets for 2+ consecutive sessions at same weight, suggest increase
    3. If missed reps last session, suggest same weight
    4. If stagnant for 4+ sessions, flag for review
    """
    settings = get_progression_settings()
    consecutive_needed = settings.get("consecutive_sessions_to_increase", 2)
    stagnation_threshold = settings.get("stagnation_threshold_sessions", 4)

    # No history - can't suggest
    if not history:
        return SuggestionResult(
            suggested_weight=None,
            confidence=Confidence.LOW,
            reason="No prior history for this exercise",
            should_update=False
        )

    # Get the most recent entry
    latest = history[0]

    # Check for stagnation
    if detect_stagnation(history, stagnation_threshold):
        last_weight = get_last_successful_weight(history)
        if last_weight:
            return SuggestionResult(
                suggested_weight=last_weight,
                confidence=Confidence.MEDIUM,
                reason=f"Stagnant at {last_weight} lbs for {stagnation_threshold}+ sessions - consider form check or deload",
                should_update=True
            )

    # Count consecutive successes
    consecutive = count_consecutive_successes(history)

    # Ready to increase weight
    if consecutive >= consecutive_needed:
        current_weight = latest.weight
        increment = get_weight_increment(movement)
        new_weight = current_weight + increment

        reps_info = format_reps_summary(latest)

        return SuggestionResult(
            suggested_weight=new_weight,
            confidence=Confidence.HIGH,
            reason=f"Hit {reps_info} @ {current_weight} lbs for {consecutive} sessions - ready for {new_weight} lbs (+{increment})",
            should_update=True
        )

    # Not enough consecutive successes - suggest same weight
    last_successful = get_last_successful_weight(history)

    if last_successful:
        if consecutive == 1:
            return SuggestionResult(
                suggested_weight=last_successful,
                confidence=Confidence.HIGH,
                reason=f"Completed 1 session @ {last_successful} lbs - need {consecutive_needed - 1} more to increase",
                should_update=True
            )
        elif consecutive == 0 and not was_successful_session(latest):
            reps_info = format_reps_summary(latest)
            return SuggestionResult(
                suggested_weight=last_successful,
                confidence=Confidence.HIGH,
                reason=f"Missed target last session ({reps_info}) - keeping at {last_successful} lbs",
                should_update=True
            )
        else:
            return SuggestionResult(
                suggested_weight=last_successful,
                confidence=Confidence.MEDIUM,
                reason=f"Suggesting {last_successful} lbs based on recent history",
                should_update=True
            )

    # Fallback - use most recent weight
    if latest.weight:
        return SuggestionResult(
            suggested_weight=latest.weight,
            confidence=Confidence.LOW,
            reason=f"Using last recorded weight: {latest.weight} lbs",
            should_update=True
        )

    return SuggestionResult(
        suggested_weight=None,
        confidence=Confidence.LOW,
        reason="Unable to determine suggestion from history",
        should_update=False
    )
