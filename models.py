from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import FrozenSet, List


class ActionStatus(str, Enum):
    ENROLLED = "ENROLLED"
    WAITLISTED = "WAITLISTED"
    ALREADY_ENROLLED = "ALREADY_ENROLLED"
    ALREADY_WAITLISTED = "ALREADY_WAITLISTED"
    INELIGIBLE = "INELIGIBLE"
    DROPPED_FROM_ENROLLED = "DROPPED_FROM_ENROLLED"
    DROPPED_FROM_WAITLIST = "DROPPED_FROM_WAITLIST"
    NOT_FOUND = "NOT_FOUND"
    INVALID_REQUEST = "INVALID_REQUEST"


@dataclass(frozen=True)
class Learner:
    learner_id: str
    completed_courses: FrozenSet[str] = field(default_factory=frozenset)


@dataclass
class Offering:
    offering_id: str
    capacity: int
    prerequisites: FrozenSet[str] = field(default_factory=frozenset)

    def __post_init__(self) -> None:
        if not self.offering_id or not self.offering_id.strip():
            raise ValueError("offering_id must be non-empty")
        if self.capacity < 1:
            raise ValueError("capacity must be at least 1")


@dataclass(frozen=True)
class OperationResult:
    status: ActionStatus
    learner_id: str
    message: str
    promoted_learner_id: str | None = None
    skipped_learner_ids: List[str] = field(default_factory=list)
    enrolled_count: int = 0
    waitlist_count: int = 0
