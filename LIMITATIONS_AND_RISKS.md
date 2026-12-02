# Limitations and Follow-Up Risks

1. **In-Memory State Only**: State is lost on process exit and cannot be shared across multiple worker processes. Productionizing would require database row-level locking (`SELECT ... FOR UPDATE`) or optimistic concurrency control.
2. **Immediate Eviction on Re-Check Failure**: Under the documented skip-and-evict policy, a learner whose prerequisite is temporarily revoked while waitlisted is permanently removed rather than held in a suspended state.
3. **Single-Offering Scope**: Does not enforce cross-course time conflicts, maximum credit limits per learner, or anti-requisite rules.
4. **No Audit Persistence**: `OperationResult` returns transient events to callers, but no durable append-only audit log is persisted for compliance or dispute resolution.
