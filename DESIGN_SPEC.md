# Design Specification: Course Waitlist Service Slice

## 1. Service Boundary
`CourseWaitlistService` manages enrollment, dropping, and FIFO waitlist promotion for **one course offering** (`Offering`) in memory. Out of scope: multi-offering schedules, persistent database storage, authentication, billing, and UI layers.

## 2. Data & API Design

### Domain Models (`src/course_waitlist/models.py`)
- **`Offering`**: `offering_id: str`, `capacity: int (>= 1)`, `prerequisites: frozenset[str]`.
- **`Learner`**: `learner_id: str`, `completed_courses: frozenset[str]`.
- **`OperationResult`**: Structured return payload containing `status: ActionStatus`, `learner_id`, `message`, `promoted_learner_id`, `skipped_learner_ids`, `enrolled_count`, and `waitlist_count`.

### Public Service Interface (`src/course_waitlist/service.py`)
- `register_learner(learner_id, completed_courses) -> Learner`
- `enroll(learner_id) -> OperationResult`
- `drop(learner_id) -> OperationResult`
- `snapshot() -> dict`

## 3. Core Invariants
1. **Capacity Bound**: `0 <= len(enrolled) <= offering.capacity` at all times.
2. **Mutual Exclusion & Uniqueness**: `enrolled ∩ waitlist == ∅` and no duplicate `learner_id` exists in either `enrolled` or `waitlist`.
3. **Work-Conserving Seat Allocation**: Whenever `len(enrolled) < offering.capacity`, no eligible learner remains on `waitlist`.
4. **Strict FIFO Ordering**: Eligible waitlisted learners are promoted strictly in insertion order.

## 4. Prerequisite & Waitlist Promotion Policy
- **Eligibility Rule**: A learner is eligible iff `offering.prerequisites.issubset(learner.completed_courses)`.
- **Enqueue Gate**: Ineligible learners are rejected (`ActionStatus.INELIGIBLE`) at `enroll()` time and never enter the waitlist.
- **Skip-and-Evict Policy on Promotion**: When an enrolled learner drops and opens a seat, the service pops from the front of `waitlist` (`deque.popleft()`) and re-checks eligibility. If a queued learner became ineligible while waiting (e.g., grade/prerequisite update via `register_learner`), that learner is **skipped and removed** from the waitlist (`skipped_learner_ids`), and scanning continues until an eligible learner is promoted or the queue is exhausted.
  - *Tradeoff*: Evicting ineligible learners keeps the queue bounded and prevents head-of-line blocking, at the cost of requiring the learner to re-enroll if they later regain eligibility.

## 5. Concurrency & Persistence Approach
- **Persistence**: In-memory dictionary (`_learners`), set (`_enrolled`), and dual-indexed queue (`_waitlist: deque` + `_waitlist_set: set`) for $O(1)$ membership checks and $O(1)$ FIFO pops.
- **Concurrency**: All state transitions execute inside a re-entrant mutex (`threading.RLock`), ensuring check-then-act sequences (capacity check, enrollment, drop + promotion) are atomic under concurrent requests.
