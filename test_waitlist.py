from concurrent.futures import ThreadPoolExecutor
import unittest

from course_waitlist.cli import run_batch
from course_waitlist.models import ActionStatus, Offering
from course_waitlist.service import CourseWaitlistService


class TestCourseWaitlistService(unittest.TestCase):
    def setUp(self) -> None:
        self.offering = Offering(
            offering_id="CS-301",
            capacity=2,
            prerequisites=frozenset({"CS-101", "MATH-101"}),
        )
        self.service = CourseWaitlistService(self.offering)
        for lid in ["u1", "u2", "u3", "u4", "u5"]:
            self.service.register_learner(lid, {"CS-101", "MATH-101"})
        self.service.register_learner("ineligible", {"CS-101"})

    def test_enroll_succeeds_while_capacity_available(self) -> None:
        r1 = self.service.enroll("u1")
        r2 = self.service.enroll("u2")
        self.assertEqual(r1.status, ActionStatus.ENROLLED)
        self.assertEqual(r2.status, ActionStatus.ENROLLED)
        self.assertEqual(self.service.snapshot()["enrolled"], ["u1", "u2"])

    def test_full_capacity_queues_eligible_learners_fifo(self) -> None:
        self.service.enroll("u1")
        self.service.enroll("u2")
        r3 = self.service.enroll("u3")
        r4 = self.service.enroll("u4")

        self.assertEqual(r3.status, ActionStatus.WAITLISTED)
        self.assertEqual(r4.status, ActionStatus.WAITLISTED)
        self.assertEqual(self.service.snapshot()["waitlist"], ["u3", "u4"])

    def test_duplicate_enrollment_requests_are_idempotent(self) -> None:
        self.service.enroll("u1")
        dup_enrolled = self.service.enroll("u1")
        self.assertEqual(dup_enrolled.status, ActionStatus.ALREADY_ENROLLED)

        self.service.enroll("u2")
        self.service.enroll("u3")
        self.service.enroll("u4")
        dup_waitlist = self.service.enroll("u3")
        self.assertEqual(dup_waitlist.status, ActionStatus.ALREADY_WAITLISTED)
        # Queue order must not be reset on duplicate request
        self.assertEqual(self.service.snapshot()["waitlist"], ["u3", "u4"])

    def test_prerequisite_failure_rejected_at_enroll(self) -> None:
        res = self.service.enroll("ineligible")
        self.assertEqual(res.status, ActionStatus.INELIGIBLE)
        self.assertEqual(self.service.snapshot()["enrolled"], [])
        self.assertEqual(self.service.snapshot()["waitlist"], [])

    def test_drop_promotes_earliest_eligible_waitlisted_learner(self) -> None:
        self.service.enroll("u1")
        self.service.enroll("u2")
        self.service.enroll("u3")
        self.service.enroll("u4")

        drop_res = self.service.drop("u1")
        self.assertEqual(drop_res.status, ActionStatus.DROPPED_FROM_ENROLLED)
        self.assertEqual(drop_res.promoted_learner_id, "u3")
        state = self.service.snapshot()
        self.assertEqual(state["enrolled"], ["u2", "u3"])
        self.assertEqual(state["waitlist"], ["u4"])

    def test_drop_skips_and_evicts_learner_who_became_ineligible_while_waiting(self) -> None:
        self.service.enroll("u1")
        self.service.enroll("u2")
        self.service.enroll("u3")
        self.service.enroll("u4")

        # u3 loses prerequisite credit while waiting
        self.service.register_learner("u3", {"CS-101"})

        drop_res = self.service.drop("u1")
        self.assertEqual(drop_res.status, ActionStatus.DROPPED_FROM_ENROLLED)
        self.assertEqual(drop_res.promoted_learner_id, "u4")
        self.assertEqual(drop_res.skipped_learner_ids, ["u3"])

        state = self.service.snapshot()
        self.assertEqual(state["enrolled"], ["u2", "u4"])
        self.assertEqual(state["waitlist"], [])

    def test_drop_from_waitlist_removes_without_affecting_enrolled(self) -> None:
        self.service.enroll("u1")
        self.service.enroll("u2")
        self.service.enroll("u3")
        self.service.enroll("u4")

        res = self.service.drop("u3")
        self.assertEqual(res.status, ActionStatus.DROPPED_FROM_WAITLIST)
        self.assertIsNone(res.promoted_learner_id)
        state = self.service.snapshot()
        self.assertEqual(state["enrolled"], ["u1", "u2"])
        self.assertEqual(state["waitlist"], ["u4"])

    def test_invalid_and_repeated_drops_preserve_state(self) -> None:
        self.service.enroll("u1")
        self.service.enroll("u2")
        self.service.enroll("u3")

        first_drop = self.service.drop("u1")
        self.assertEqual(first_drop.promoted_learner_id, "u3")

        # Repeating drop for u1 must not open a seat or corrupt state
        repeat_drop = self.service.drop("u1")
        self.assertEqual(repeat_drop.status, ActionStatus.NOT_FOUND)
        self.assertEqual(self.service.snapshot()["enrolled"], ["u2", "u3"])

        unknown_drop = self.service.drop("ghost")
        self.assertEqual(unknown_drop.status, ActionStatus.NOT_FOUND)

        empty_drop = self.service.drop("   ")
        self.assertEqual(empty_drop.status, ActionStatus.INVALID_REQUEST)

    def test_concurrent_enrollments_never_exceed_capacity_or_duplicate(self) -> None:
        offering = Offering(offering_id="CONC-101", capacity=5, prerequisites=frozenset({"P1"}))
        svc = CourseWaitlistService(offering)
        learner_ids = [f"student-{i}" for i in range(25)]
        for lid in learner_ids:
            svc.register_learner(lid, {"P1"})

        # Submit duplicate requests concurrently across threads
        tasks = learner_ids * 2
        with ThreadPoolExecutor(max_workers=10) as pool:
            results = list(pool.map(svc.enroll, tasks))

        state = svc.snapshot()
        self.assertEqual(len(state["enrolled"]), 5)
        self.assertEqual(len(state["waitlist"]), 20)
        self.assertEqual(len(set(state["enrolled"]) & set(state["waitlist"])), 0)
        enrolled_msgs = [r for r in results if r.status == ActionStatus.ENROLLED]
        self.assertEqual(len(enrolled_msgs), 5)

    def test_cli_batch_execution(self) -> None:
        output = run_batch(
            {
                "offering": {"offering_id": "CS-10", "capacity": 1, "prerequisites": ["P1"]},
                "learners": [
                    {"learner_id": "a", "completed_courses": ["P1"]},
                    {"learner_id": "b", "completed_courses": ["P1"]},
                ],
                "operations": [
                    {"op": "ENROLL", "learner_id": "a"},
                    {"op": "ENROLL", "learner_id": "b"},
                    {"op": "DROP", "learner_id": "a"},
                ],
            }
        )
        self.assertEqual(output["final_state"]["enrolled"], ["b"])
        self.assertEqual(output["final_state"]["waitlist"], [])


if __name__ == "__main__":
    unittest.main()
