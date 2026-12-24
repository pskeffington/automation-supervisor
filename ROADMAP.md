| Pass | Scope | Status |
| --- | --- | --- |
| M01.1 | Task lifecycle schema, validator, transitions, tier policy, signed approval receipts | Complete (35 tests) |
| M01.2a | Append-only SQLite journal, deterministic idempotency keys, runner, SIGKILL recovery trials (20) with a negative control | Next |
| M01.2b | Retry policy, circuit breaker, cumulative token budgets, content-addressed store (10 MiB), cancellation and compensation | Planned |
| M01.2c | Temporal adapter on a verified SDK version | Blocked: needs package registry access |
| M01.4 | Receipt claim tracking, approval-gate TTL, principal authentication | Planned after M01.2b |
| M01.5 | Qualification and acceptance matrix | Planned |

Deferred to later milestones: Kueue and Kubernetes manifests, PostgreSQL, priority and fairness (M02), AegisMesh, AQC, and router adapters (M03).

Rust is deferred to M01.2c. This container cannot fetch crates, and the Python standard library is what runs here.

AGENTS.md, ARCHITECTURE.md, and SECURITY.md are deferred until the durable core exists.
