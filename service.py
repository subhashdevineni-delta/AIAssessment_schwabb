from __future__ import annotations

from collections import deque
import threading
from typing import Deque, Dict, Iterable, List, Set

from .models import ActionStatus, Learner, Offering, OperationResult


class CourseWaitlistService:
    """Thread-safe single-offering enrollment, drop, and FIFO waitlist service.

    Policy Summary:
    - Prerequisites: A learner is eligible iff offering.prerequisites <= learner.completed_courses.
    - Duplicates: Re-enrolling an already enrolled or waitlisted learner is idempotent and does not
      duplicate state or reset queue position.
    - Ineligible Waitlist Policy (Skip & Evict): Eligibility is checked at enqueue time and
      re-validated upon promotion. If a waitlisted learner becomes ineligible before promotion
      (e.g., prerequisite revocation), they are skipped and removed from the waitlist so the
      earliest eligible learner is promoted without blocking the queue.
    """

    def __init__(self, offering: Offering) -> None:
        self._offering = offering
        self._lock = threading.RLock()
        self._learners: Dict[str, Learner] = {}
        self._enrolled: Set[str] = set()
        self._waitlist: Deque[str] = deque()
        self._waitlist_set: Set[str] = set()

    @property
    def offering(self) -> Offering:
        return self._offering

    def register_learner(
        self, learner_id: str, completed_courses: Iterable[str] | None = None
    ) -> Learner:
        if not learner_id or not learner_id.strip():
            raise ValueError("learner_id must be non-empty")
        normalized_id = learner_id.strip()
        courses = frozenset(c.strip() for c in (completed_courses or []) if c and c.strip())
        learner = Learner(learner_id=normalized_id, completed_courses=courses)
        with self._lock:
            self._learners[normalized_id] = learner
        return learner

    def is_eligible(self, learner: Learner) -> bool:
        return self._offering.prerequisites.issubset(learner.completed_courses)

    def enroll(self, learner_id: str) -> OperationResult:
        with self._lock:
            if not learner_id or not learner_id.strip():
                return self._result(
                    ActionStatus.INVALID_REQUEST,
                    learner_id or "",
                    "Learner ID must be non-empty.",
                )
            lid = learner_id.strip()
            learner = self._learners.get(lid)
            if learner is None:
                return self._result(
                    ActionStatus.NOT_FOUND,
                    lid,
                    f"Learner '{lid}' is not registered.",
                )

            if lid in self._enrolled:
                return self._result(
                    ActionStatus.ALREADY_ENROLLED,
                    lid,
                    f"Learner '{lid}' is already enrolled.",
                )

            if lid in self._waitlist_set:
                return self._result(
                    ActionStatus.ALREADY_WAITLISTED,
                    lid,
                    f"Learner '{lid}' is already on the waitlist.",
                )

            if not self.is_eligible(learner):
                missing = sorted(self._offering.prerequisites - learner.completed_courses)
                return self._result(
                    ActionStatus.INELIGIBLE,
                    lid,
                    f"Learner '{lid}' lacks prerequisites: {', '.join(missing)}.",
                )

            if len(self._enrolled) < self._offering.capacity:
                self._enrolled.add(lid)
                return self._result(
                    ActionStatus.ENROLLED,
                    lid,
                    f"Learner '{lid}' enrolled in '{self._offering.offering_id}'.",
                )

            self._waitlist.append(lid)
            self._waitlist_set.add(lid)
            return self._result(
                ActionStatus.WAITLISTED,
                lid,
                f"Course full; learner '{lid}' added to waitlist at position {len(self._waitlist)}.",
            )

    def drop(self, learner_id: str) -> OperationResult:
        with self._lock:
            if not learner_id or not learner_id.strip():
                return self._result(
                    ActionStatus.INVALID_REQUEST,
                    learner_id or "",
                    "Learner ID must be non-empty.",
                )
            lid = learner_id.strip()

            if lid in self._waitlist_set:
                self._waitlist_set.remove(lid)
                self._waitlist.remove(lid)
                return self._result(
                    ActionStatus.DROPPED_FROM_WAITLIST,
                    lid,
                    f"Learner '{lid}' removed from waitlist.",
                )

            if lid not in self._enrolled:
                return self._result(
                    ActionStatus.NOT_FOUND,
                    lid,
                    f"Learner '{lid}' is neither enrolled nor waitlisted.",
                )

            self._enrolled.remove(lid)
            promoted_id, skipped_ids = self._promote_next_eligible()

            if promoted_id is not None:
                msg = (
                    f"Learner '{lid}' dropped; promoted '{promoted_id}' from waitlist."
                )
            else:
                msg = f"Learner '{lid}' dropped; seat is now open."

            return self._result(
                ActionStatus.DROPPED_FROM_ENROLLED,
                lid,
                msg,
                promoted_learner_id=promoted_id,
                skipped_learner_ids=skipped_ids,
            )

    def _promote_next_eligible(self) -> tuple[str | None, List[str]]:
        skipped: List[str] = []
        while self._waitlist and len(self._enrolled) < self._offering.capacity:
            candidate_id = self._waitlist.popleft()
            self._waitlist_set.discard(candidate_id)
            candidate = self._learners.get(candidate_id)

            if candidate is None or not self.is_eligible(candidate):
                skipped.append(candidate_id)
                continue

            self._enrolled.add(candidate_id)
            return candidate_id, skipped

        return None, skipped

    def snapshot(self) -> dict:
        with self._lock:
            return {
                "offering_id": self._offering.offering_id,
                "capacity": self._offering.capacity,
                "prerequisites": sorted(self._offering.prerequisites),
                "enrolled": sorted(self._enrolled),
                "waitlist": list(self._waitlist),
                "available_seats": self._offering.capacity - len(self._enrolled),
            }

    def _result(
        self,
        status: ActionStatus,
        learner_id: str,
        message: str,
        promoted_learner_id: str | None = None,
        skipped_learner_ids: List[str] | None = None,
    ) -> OperationResult:
        return OperationResult(
            status=status,
            learner_id=learner_id,
            message=message,
            promoted_learner_id=promoted_learner_id,
            skipped_learner_ids=skipped_learner_ids or [],
            enrolled_count=len(self._enrolled),
            waitlist_count=len(self._waitlist),
        )
