"""Shared, explicit progress semantics for student and class insights."""

from collections.abc import Iterable
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ProgressSummary:
    total: int
    submitted: int
    graded: int
    awaiting_grading: int
    returned: int
    missing: int
    completion_percent: int
    average_score_percent: int | None


def summarize_progress(
    states: Iterable[str | None], scores: Iterable[int | None]
) -> ProgressSummary:
    """Summarize latest-attempt states.

    An assignment is complete for workload purposes once the student has submitted
    at least one attempt. Grading is tracked separately so a teacher's turnaround
    time never lowers the student's completion percentage. Average score includes
    only latest attempts that are actually graded.
    """
    normalized_states = tuple(states)
    normalized_scores = tuple(score for score in scores if score is not None)
    total = len(normalized_states)
    submitted = sum(state is not None for state in normalized_states)
    graded = normalized_states.count("GRADED")
    awaiting_grading = normalized_states.count("SUBMITTED")
    returned = normalized_states.count("RETURNED")
    missing = total - submitted
    completion_percent = round(submitted * 100 / total) if total else 0
    average_score = (
        round(sum(normalized_scores) / len(normalized_scores)) if normalized_scores else None
    )
    return ProgressSummary(
        total=total,
        submitted=submitted,
        graded=graded,
        awaiting_grading=awaiting_grading,
        returned=returned,
        missing=missing,
        completion_percent=completion_percent,
        average_score_percent=average_score,
    )
