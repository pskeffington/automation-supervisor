# automation-supervisor, M01.1

## Scope in this pass

- Task lifecycle contract v1.0.0: `schemas/task-lifecycle.v1.0.0.json`
- Validator and lifecycle transition table: `automation_supervisor/contracts.py`
- Tier policy, default-deny operation table, and HMAC-signed approval receipts bound to task, operation, target, artifact digest, requester, approver, and expiry: `automation_supervisor/policy.py`

## Verified in this container

Python 3.12.3, standard library only.

- `python3 -m unittest discover -s tests -t . -v`: 35 tests, 0 failures, 0 errors (`evidence/unittest-verbose.log`)
- `python3 -m compileall -q automation_supervisor tests`: exit 0 (`evidence/compileall.txt`). This is bytecode compilation, not a native build.

## Not verified in this pass

- Durable execution, persistence, worker recovery, idempotent side effects, budgets, retries, circuit breakers, artifact storage, cancellation, and compensation
- Temporal, PostgreSQL, Kueue, Kubernetes, and any Rust build
- Upstream dependency versions. The container has no package or crate registry access, so none were checked.

## Known limits

- Receipts use a shared HMAC key. Production needs asymmetric signing and key management.
- Receipt claim tracking, approval-gate TTL, and principal authentication are not implemented.

## Run

    python3 -m unittest discover -s tests -t . -v
