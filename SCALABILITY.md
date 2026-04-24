# Scalability & Bulk Processing Design

## Overview

The system is designed to scale from single-policy API calls to millions of records
per bulk run without rewriting core logic. The calculation engine is a pure Python
function — it has no I/O, no DB calls, and no global state. This makes it trivially
parallelisable.

---

## Single-Policy Flow (current implementation)

```
Client → FastAPI → Validation → IllustrationEngine.run() → PostgreSQL → Response
```

Latency: < 50ms per request. The engine runs 20 iterations (max PT) synchronously.

---

## Bulk Processing Architecture (design)

### Problem
Millions of records cannot be processed in a single HTTP request or a single process.
We need: async ingestion, parallel computation, fault tolerance, and idempotency.

### Solution: Queue-based Worker Pipeline

```
┌─────────────┐     ┌───────────┐     ┌──────────────────┐     ┌────────────┐
│  Bulk input │────▶│  Ingestion│────▶│  Message Queue   │────▶│  Worker    │
│  (CSV/JSON) │     │  API      │     │  (Redis/RabbitMQ)│     │  Pool      │
└─────────────┘     └───────────┘     └──────────────────┘     └─────┬──────┘
                                                                       │
                                              ┌────────────────────────┘
                                              ▼
                                    ┌──────────────────┐
                                    │  IllustrationEngine│  (pure fn, no I/O)
                                    │  × N workers      │
                                    └────────┬──────────┘
                                             │
                                    ┌────────▼──────────┐
                                    │  Bulk DB writer   │  (batch INSERT)
                                    └───────────────────┘
```

### Step 1 — Ingestion API
- Client POSTs a file (CSV/JSON) or provides an S3/GCS URI
- API validates the file format and enqueues a `BulkJobCreated` event
- Returns a `job_id` immediately (202 Accepted) — stateless, non-blocking

### Step 2 — Message Queue
- Use **Celery + Redis** (or RabbitMQ for enterprise)
- Each record in the file becomes one task message
- Tasks are idempotent: `task_id = hash(policy_inputs)` — re-queuing the same record
  produces the same result and can be safely retried

### Step 3 — Worker Pool
- N worker processes (horizontally scalable — add more containers)
- Each worker pulls tasks, deserialises the PolicyInput, calls `IllustrationEngine.run()`
- The engine is a pure function: no lock contention, no shared state
- Workers write results to a staging table in bulk (500–1000 rows per INSERT)

### Step 4 — Result aggregation
- A finaliser task merges staging rows into the main `calculations` table
- Job status is tracked in a `bulk_jobs` table: PENDING → PROCESSING → DONE / FAILED
- Clients poll `GET /bulk/jobs/{job_id}` for status and download URL

---

## Horizontal Scaling

| Layer | Scaling approach |
|---|---|
| FastAPI | Stateless — scale with Kubernetes HPA or ECS auto-scaling |
| Workers | Add more Celery worker pods — each is independent |
| Database writes | Batch INSERT (SQLAlchemy `bulk_save_objects`) + write replicas |
| Database reads | Read replicas for illustration retrieval |
| Queue | Redis Cluster or managed RabbitMQ for HA |

---

## Batch vs Streaming

| Approach | When to use |
|---|---|
| Batch (Celery tasks) | Scheduled nightly runs, uploaded CSV files, millions of records |
| Streaming (Kafka) | Real-time feed from upstream systems, continuous ingestion |

For insurance bulk runs (nightly / monthly), **batch with Celery is preferred**.
Kafka adds operational complexity without benefit for periodic workloads.

---

## Database Optimisation

### Indexing strategy
```sql
-- Already in migration:
CREATE INDEX ix_calculations_policy_id ON calculations(policy_id);
CREATE INDEX ix_policies_user_id ON policies(user_id);

-- For bulk job queries:
CREATE INDEX ix_calculations_created_at ON calculations(created_at);

-- Composite index for common query pattern (user + date range):
CREATE INDEX ix_policies_user_created ON policies(user_id, created_at DESC);
```

### Partitioning (at scale)
- Partition `calculations` table by `created_at` (monthly partitions)
- Keeps active partitions small; old data archived automatically

### Read/Write separation
- Writes go to primary PostgreSQL instance
- Illustration retrieval (`GET /illustration/{id}`) hits a read replica
- Connection pooling via PgBouncer in front of both

---

## Caching

| What | Where | TTL |
|---|---|---|
| Illustration results | Redis (keyed by policy_id) | 24h |
| Validation rules (if DB-driven) | In-process LRU cache | App restart |
| JWT public keys | In-process | 1h |

Cache-aside pattern: check Redis → miss → compute → write to Redis + DB.

---

## Idempotency & Retry Handling

- Every Celery task carries a `task_id = sha256(canonical_json(policy_inputs))`
- Before computing, workers check if `task_id` exists in `calculations` — skip if so
- Failed tasks are retried with exponential backoff (max 3 retries)
- Dead-letter queue captures permanently failed tasks for manual inspection

---

## Rate Limiting (conceptual)

FastAPI middleware using a sliding-window counter in Redis:
- Per-user: 100 single-policy requests / minute
- Bulk upload: 5 jobs / hour per user
- Returns `HTTP 429 Too Many Requests` with `Retry-After` header

Implementation: `slowapi` library (wraps `limits`) integrated as FastAPI middleware.

---

## Security at Scale

- Bulk files are stored in encrypted S3 buckets (SSE-S3 or SSE-KMS)
- Worker processes never log PII — only `policy_id` and `task_id`
- Bulk job results are accessible only to the submitting user (enforced by `user_id` FK)
- Secrets (DB password, Redis URL, encryption key) injected via Kubernetes Secrets / AWS Secrets Manager — never in env files in production
