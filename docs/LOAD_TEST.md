# Load testing

`backend/scripts/load_test.py` drives the API with concurrent virtual employees (chat turns, self-service reads) plus an HR
user polling dashboards, then reports per-endpoint p50/p95/p99, error rate and throughput, and exits non-zero when a budget
is exceeded.

## Budgets (the roadmap had no agreed p95 — these are the defaults)

| Class | p95 budget | Notes |
|---|---|---|
| Chat turn | 1500 ms | measured with the stub model; a real model call adds its own latency (typically 1–4 s), so judge model time separately |
| Employee reads | 800 ms | attendance, payslips, leave |
| HR analytics | 1500 ms | dashboard, KPIs, heatmap, tickets, alerts |
| Error rate | 1 % | any 4xx/5xx/timeout |

Override with `--chat-p95`, `--read-p95`, `--hr-p95`, `--max-error-pct`.

## Running it

```powershell
# 1. Postgres + Redis (Docker)
docker run -d --name mark-pg -e POSTGRES_PASSWORD=markpg_local -e POSTGRES_DB=mark -p 5433:5432 postgres:16-alpine
docker run -d --name mark-redis -p 6380:6379 redis:7-alpine

# 2. Schema, demo data, API (2 workers). Rate limits raised: the limiter is per user/IP by design and
#    would otherwise answer 429 to a single-machine test.
cd backend
$env:DATABASE_URL="postgresql://postgres:markpg_local@127.0.0.1:5433/mark"; $env:REDIS_URL="redis://127.0.0.1:6380/0"
.venv\Scripts\python -m alembic upgrade head
.venv\Scripts\python -m scripts.seed_dummy_users; .venv\Scripts\python -m scripts.seed_policies
$env:AI_USE_MOCK="true"; $env:ENABLE_ALERT_BACKGROUND="false"
$env:RATE_LIMIT_API_PER_HOUR="1000000"; $env:RATE_LIMIT_CHAT_PER_HOUR="1000000"; $env:RATE_LIMIT_AI_PER_HOUR="1000000"
$env:RATE_LIMIT_AUTH_PER_HOUR="1000000"; $env:LOGIN_MAX_FAILURES="1000000"
.venv\Scripts\python -m uvicorn app.main:app --port 8099 --workers 2

# 3. Load (second terminal, same DATABASE_URL so users can be provisioned)
.venv\Scripts\python -m scripts.load_test --base-url http://127.0.0.1:8099 --users 60 --duration 60
```

Never point `--base-url` at production: the script creates `loadNNN@loadtest.mark.ai` accounts.

## Results — 2026-11-29, laptop (28 logical CPUs, API + load generator + Postgres + Redis all on one machine)

Stack: FastAPI (2 uvicorn workers), PostgreSQL 16, Redis 7, stub AI model, all 62 tables via `alembic upgrade head`
(`alembic check`: no drift; `/readyz`: database, schema and redis ok).

**Realistic profile — 60 employees + 1 HR, ~1 s think time: all budgets met, 0 errors, 43 req/s**

| Endpoint | n | p50 | p95 | p99 |
|---|---|---|---|---|
| chat.respond | 1623 | 153 ms | 446 ms | 856 ms |
| read.attendance_summary | 400 | 48 ms | 217 ms | 479 ms |
| read.payslips | 248 | 47 ms | 266 ms | 522 ms |
| read.leave | 231 | 56 ms | 234 ms | 692 ms |
| hr.dashboard | 19 | 1024 ms | 1411 ms | 2323 ms |
| hr.kpis / heatmap / tickets / alerts | 19 each | 43–107 ms | 121–313 ms | ≤ 368 ms |

**Saturation — 100 employees, 0.3 s think time (≈ 5× the realistic arrival rate): 0 errors, but budgets exceeded**
(chat p95 1650 ms, reads ~1.1 s, hr.dashboard 2.9 s). The system queues rather than fails; ~46 req/s is the ceiling for
2 workers on this machine.

### What this does and does not show
* It shows the schema, migrations, auth, RBAC, rate limiting and the chat/Data Assist paths work on real Postgres and Redis
  and stay error-free under concurrent load.
* **It is not a production capacity number.** One machine ran everything; the model was a stub. A real model adds its own
  latency and provider rate limits (a free-tier Gemini key allows ~5 requests/minute, which a single chat turn can exceed).
  Re-run against staging with production-like hardware before quoting numbers.
* **Slowest endpoint: `hr.dashboard`** (p95 1.4 s at realistic load). It aggregates sentiment, tickets and risk in several
  queries per call; caching it for 15–30 s per HR user or pre-aggregating nightly would be the first optimisation.
