"""Load test for the MARK API: concurrent employees chatting plus HR dashboards.

    python -m scripts.load_test --base-url http://127.0.0.1:8099 --users 40 --duration 60

What it does
  1. Provisions --users load-test employees directly in the target DB (set DATABASE_URL to the
     target; idempotent) and signs in as HR (hr1@mark.ai).
  2. Runs --users concurrent virtual employees for --duration seconds. Each loops: chat turns
     (policy, leave balance, attendance, payslip, greeting), self-service reads, and think time.
  3. One HR virtual user polls dashboards/tickets/alerts the whole time.
  4. Prints per-endpoint count, error rate, p50/p95/p99 and throughput, and exits non-zero if a
     budget is exceeded.

Budgets (the roadmap had no agreed p95 for the chat hot path; these are the defaults, override via flags):
  chat p95 <= 1500 ms with the stub model (the model call dominates in production, so judge
  that separately), reads p95 <= 800 ms, HR analytics p95 <= 1500 ms, error rate <= 1%.

Run the target with generous rate limits, otherwise the per-user limiter (by design) returns 429:
  RATE_LIMIT_API_PER_HOUR=100000 RATE_LIMIT_CHAT_PER_HOUR=100000 RATE_LIMIT_AI_PER_HOUR=100000
Run against a staging deployment (not a laptop SQLite) for numbers worth quoting.
"""
from __future__ import annotations

import argparse
import asyncio
import random
import statistics
import sys
import time
from collections import defaultdict

import httpx

CHAT_PROMPTS = [
    "How many days of paid sick leave do I get?",
    "What is the notice period after confirmation?",
    "Show my leave balance",
    "How many days did I work this month?",
    "Show my last payslip",
    "When is my next holiday?",
    "Hi!",
    "What is the hotel limit per night in metro cities?",
]

PASSWORD = "password123"  # replaced by the seed default at provisioning time


class Stats:
    def __init__(self) -> None:
        self.lat: dict[str, list[float]] = defaultdict(list)
        self.errors: dict[str, int] = defaultdict(int)
        self.codes: dict[str, dict[int, int]] = defaultdict(lambda: defaultdict(int))

    def record(self, name: str, ms: float, status: int) -> None:
        self.lat[name].append(ms)
        self.codes[name][status] += 1
        if status >= 400 or status == 0:
            self.errors[name] += 1


def pct(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(round((p / 100) * (len(ordered) - 1))))]


async def timed(client: httpx.AsyncClient, stats: Stats, name: str, method: str, url: str, **kw) -> httpx.Response | None:
    started = time.perf_counter()
    try:
        resp = await client.request(method, url, **kw)
        stats.record(name, (time.perf_counter() - started) * 1000, resp.status_code)
        return resp
    except Exception:
        stats.record(name, (time.perf_counter() - started) * 1000, 0)
        return None


LOGIN_ERRORS: dict[str, int] = defaultdict(int)


async def login(client: httpx.AsyncClient, email: str, password: str) -> str | None:
    try:
        resp = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    except Exception as exc:  # connection refused/reset, timeout
        LOGIN_ERRORS[type(exc).__name__] += 1
        return None
    if resp.status_code != 200:
        LOGIN_ERRORS[f"HTTP {resp.status_code}"] += 1
        return None
    return resp.json().get("access_token")


def provision_users(count: int) -> list[str]:
    from scripts._safety import refuse_remote_db

    refuse_remote_db("create load-test users")
    """Create/refresh the load-test employees directly in the target database.

    The public API hands out one-time temporary passwords, so for a repeatable test we use the
    seeding helper (password = seed default). Needs DATABASE_URL to point at the target database.
    """
    from app.database import SessionLocal
    from app.models.user import UserRole
    from scripts.seed_dummy_users import DEFAULT_PASSWORD, _upsert_user

    global PASSWORD
    PASSWORD = DEFAULT_PASSWORD
    db = SessionLocal()
    emails = []
    try:
        for i in range(count):
            email = f"load{i:03d}@loadtest.mark.ai"
            _upsert_user(db, email, f"Load User {i}", f"LT{i:04d}", UserRole.employee, "Load Tester")
            emails.append(email)
        db.commit()
    finally:
        db.close()
    return emails


async def employee_loop(base_url: str, email: str, stats: Stats, stop_at: float, think: float) -> None:
    async with httpx.AsyncClient(base_url=base_url, timeout=60) as client:
        token = await login(client, email, PASSWORD)
        if not token:
            stats.record("login", 0, 0)
            return
        headers = {"Authorization": f"Bearer {token}"}
        r = await timed(client, stats, "chat.start", "POST", "/api/v1/chat/conversations/start", headers=headers, json={})
        conv = r.json().get("conversation_id") if r is not None and r.status_code == 200 else None
        while time.perf_counter() < stop_at:
            roll = random.random()
            if roll < 0.65 and conv:
                await timed(client, stats, "chat.respond", "POST", f"/api/v1/chat/conversations/{conv}/respond",
                            headers=headers, json={"message": random.choice(CHAT_PROMPTS)})
            elif roll < 0.80:
                await timed(client, stats, "read.attendance_summary", "GET", "/api/v1/me/attendance/summary", headers=headers)
            elif roll < 0.90:
                await timed(client, stats, "read.payslips", "GET", "/api/v1/me/payslips", headers=headers)
            else:
                await timed(client, stats, "read.leave", "GET", "/api/v1/leave", headers=headers)
            await asyncio.sleep(random.uniform(0.5, 1.5) * think)


async def hr_loop(base_url: str, hr_token: str, stats: Stats, stop_at: float) -> None:
    headers = {"Authorization": f"Bearer {hr_token}"}
    async with httpx.AsyncClient(base_url=base_url, timeout=60) as client:
        paths = [("hr.dashboard", "/api/v1/analytics/dashboard"), ("hr.kpis", "/api/v1/analytics/kpis-with-deltas"),
                 ("hr.heatmap", "/api/v1/analytics/departments-heatmap"), ("hr.tickets", "/api/v1/tickets"),
                 ("hr.alerts", "/api/v1/alerts?limit=30"), ("hr.employees", "/api/v1/analytics/employees")]
        while time.perf_counter() < stop_at:
            for name, path in paths:
                await timed(client, stats, name, "GET", path, headers=headers)
            await asyncio.sleep(1.0)


async def main_async(args: argparse.Namespace) -> int:
    async with httpx.AsyncClient(base_url=args.base_url, timeout=60) as client:
        ready = await client.get("/readyz")
        print(f"target {args.base_url} readyz={ready.status_code} {ready.text[:200]}")
        hr_token = await login(client, "hr1@mark.ai", "password123")
        if not hr_token:
            print("cannot sign in as hr1@mark.ai — run scripts.seed_dummy_users against the target first")
            return 2
    emails = provision_users(args.users)

    stats = Stats()
    started = time.perf_counter()
    stop_at = started + args.duration
    tasks = [employee_loop(args.base_url, e, stats, stop_at, args.think) for e in emails]
    tasks.append(hr_loop(args.base_url, hr_token, stats, stop_at))
    await asyncio.gather(*tasks)
    wall = time.perf_counter() - started

    total = sum(len(v) for v in stats.lat.values())
    print(f"\n{args.users} employees + 1 HR, {wall:.0f}s, {total} requests ({total / wall:.1f} req/s)\n")
    print(f"{'endpoint':28} {'n':>6} {'err%':>6} {'p50':>7} {'p95':>7} {'p99':>7} {'max':>7}   status codes")
    failed = []
    for name in sorted(stats.lat):
        v = stats.lat[name]
        err = 100 * stats.errors[name] / max(1, len(v))
        p95 = pct(v, 95)
        print(f"{name:28} {len(v):6d} {err:6.1f} {statistics.median(v):7.0f} {p95:7.0f} {pct(v, 99):7.0f} {max(v):7.0f}   {dict(stats.codes[name])}")
        budget = args.chat_p95 if name.startswith("chat.") else args.hr_p95 if name.startswith("hr.") else args.read_p95
        if p95 > budget:
            failed.append(f"{name} p95 {p95:.0f}ms > {budget:.0f}ms")
        if err > args.max_error_pct:
            failed.append(f"{name} error rate {err:.1f}% > {args.max_error_pct}%")
    if failed:
        print("\nBUDGET EXCEEDED:\n  " + "\n  ".join(failed))
        return 1
    print("\nAll budgets met.")
    return 0


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--base-url", default="http://127.0.0.1:8000")
    p.add_argument("--users", type=int, default=25)
    p.add_argument("--duration", type=int, default=60, help="seconds")
    p.add_argument("--think", type=float, default=1.0, help="think-time multiplier (lower = more load)")
    p.add_argument("--chat-p95", type=float, default=1500.0)
    p.add_argument("--read-p95", type=float, default=800.0)
    p.add_argument("--hr-p95", type=float, default=1500.0)
    p.add_argument("--max-error-pct", type=float, default=1.0)
    sys.exit(asyncio.run(main_async(p.parse_args())))


if __name__ == "__main__":
    main()
