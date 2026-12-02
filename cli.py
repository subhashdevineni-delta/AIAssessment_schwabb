from __future__ import annotations

import argparse
from dataclasses import asdict
import json
import sys
from typing import Any, Dict

from .models import Offering
from .service import CourseWaitlistService


def run_batch(payload: Dict[str, Any]) -> Dict[str, Any]:
    offering_cfg = payload["offering"]
    offering = Offering(
        offering_id=offering_cfg["offering_id"],
        capacity=int(offering_cfg["capacity"]),
        prerequisites=frozenset(offering_cfg.get("prerequisites", [])),
    )
    service = CourseWaitlistService(offering)

    for learner in payload.get("learners", []):
        service.register_learner(
            learner_id=learner["learner_id"],
            completed_courses=learner.get("completed_courses", []),
        )

    events = []
    for step in payload.get("operations", []):
        op = step["op"].strip().upper()
        if op == "REGISTER":
            learner = service.register_learner(
                learner_id=step["learner_id"],
                completed_courses=step.get("completed_courses", []),
            )
            events.append(
                {
                    "op": "REGISTER",
                    "learner_id": learner.learner_id,
                    "completed_courses": sorted(learner.completed_courses),
                }
            )
        elif op == "ENROLL":
            res = service.enroll(step["learner_id"])
            events.append({"op": "ENROLL", **asdict(res)})
        elif op == "DROP":
            res = service.drop(step["learner_id"])
            events.append({"op": "DROP", **asdict(res)})
        elif op == "STATUS":
            events.append({"op": "STATUS", "state": service.snapshot()})
        else:
            raise ValueError(f"Unsupported operation: {op}")

    return {
        "events": events,
        "final_state": service.snapshot(),
    }


def run_interactive(offering_id: str, capacity: int, prerequisites: list[str]) -> None:
    service = CourseWaitlistService(
        Offering(
            offering_id=offering_id,
            capacity=capacity,
            prerequisites=frozenset(prerequisites),
        )
    )
    print(
        f"Initialized {offering_id} (capacity={capacity}, prerequisites={prerequisites}). "
        "Commands: REGISTER <id> [prereq1,prereq2] | ENROLL <id> | DROP <id> | STATUS | EXIT"
    )
    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        cmd = parts[0].upper()
        if cmd == "EXIT":
            break
        if cmd == "STATUS":
            print(json.dumps(service.snapshot()))
        elif cmd == "REGISTER" and len(parts) >= 2:
            prereqs = parts[2].split(",") if len(parts) >= 3 else []
            learner = service.register_learner(parts[1], prereqs)
            print(json.dumps({"status": "REGISTERED", "learner_id": learner.learner_id}))
        elif cmd == "ENROLL" and len(parts) == 2:
            print(json.dumps(asdict(service.enroll(parts[1]))))
        elif cmd == "DROP" and len(parts) == 2:
            print(json.dumps(asdict(service.drop(parts[1]))))
        else:
            print(json.dumps({"status": "INVALID_COMMAND", "input": line}))


def main() -> None:
    parser = argparse.ArgumentParser(description="Course Waitlist Service CLI")
    parser.add_argument("--input", help="Path to JSON command script")
    parser.add_argument("--offering-id", default="CS-301-FALL")
    parser.add_argument("--capacity", type=int, default=2)
    parser.add_argument("--prerequisites", default="CS-101,MATH-101")
    args = parser.parse_args()

    if args.input:
        with open(args.input, "r", encoding="utf-8") as fh:
            payload = json.load(fh)
        output = run_batch(payload)
        print(json.dumps(output, indent=2))
    else:
        prereqs = [p.strip() for p in args.prerequisites.split(",") if p.strip()]
        run_interactive(args.offering_id, args.capacity, prereqs)


if __name__ == "__main__":
    main()
