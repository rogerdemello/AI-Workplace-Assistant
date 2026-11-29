================================================================================
MARK — TASK & ROADMAP (task.txt)
================================================================================
Use this file to prioritize engineering work: sentiment, chat→HR signals, UX,
and “world class” quality. Update dates/owners as you ship.

Legend: [x] done   [~] partly done (detail inline)   [ ] not started

Last reviewed: 2026-07-28 (main, at a861553 — PR #12 merged, CI green)

--------------------------------------------------------------------------------
0. STATE OF PLAY — read this before picking anything up
--------------------------------------------------------------------------------

Everything described below is merged to main and CI is green on it (PRs #2-#12).
Nothing is waiting on a branch. Shipped:
   - Conversational requests: appointments, expenses, shift changes/WFH and
     document requests, on the shared employee_requests table, with an HR
     review page. Leave and tickets already existed.
   - Proactive check-in delivery, which was a no-op end to end. Three separate
     breaks: jobs wrote reminders as "cancelled" so dispatch skipped them;
     delivery was SSE-only so it never reached anyone without an open chat;
     and the chat restores from local storage, so persistence alone still
     wasn't delivery. Now: active reminders, durable chat history, and a
     watermarked catch-up fetch on open.
   - Confidentiality fixes on manager surfaces (see C/security below).
   - Alembic owns the Postgres schema; create_all is SQLite-only.
   - /metrics endpoint and real, tunable alert thresholds.
   - Idempotent, replayable sentiment writes plus scripts/reconcile_sentiment.py
     (PR #12).
   - Score-freshness tags on the Employees list (PR #12).
   - The retention mechanism, with every period left at 0 (PR #12).

Resolved since the last review:
   1. Everything is merged to main and CI is green (PRs #2-#5). CI itself had
      been red since at least May: openai, tenacity and email-validator were
      imported but never declared, so every clean install died at collection.
   2. The uncommitted work in the tree has been reviewed and landed. It was
      mostly finished bug fixes — including one that mattered, StaticPool on a
      file-backed SQLite URL forcing every request onto one connection.
   3. DEPLOY CHANGE, still current: `alembic upgrade head` is required on every
      deploy. create_all no longer builds the Postgres schema; the boot-time
      audit logs an error if the DB is empty or behind.
   4. CI timing settled: the full suite runs in ~10.5 min on CI (not the ~32
      min seen locally — a local run hits a reachable endpoint that 401s slowly,
      where CI fails DNS instantly). Timeout raised to 45 min for headroom.
   5. e2e no longer points at an unreachable model endpoint. AI_USE_MOCK makes
      the in-process stub reachable by configuration and the browser-e2e job
      sets it, so CI exercises normal operation rather than a permanent-outage
      path. The suite went from 2.2m to 1.4m, and the old latency had been
      actively masking the 500ms debounce bug. Deliberately NOT applied to
      backend-tests, which assert the lexicon and keyword fallback paths that
      only run when the model is unavailable.
   6. The previously stranded files are committed: .env.example (now documenting
      all 75 Settings fields) and frontend/e2e/, including
      playwright.config.ts and all four specs.

Found while building risk explainability:
   [x] db/schema.sql was missing 9 of 53 model tables (audit_logs,
       automation_rules, employee_scores, hr_notifications, message_signals,
       offboarding_tasks, sentiment_logs, ticket_action_logs, whatsapp_links),
       so bootstrapping from it gave a database where chat worked and every HR
       dashboard was silently empty. All 53 now present — the nine were
       generated from the SQLAlchemy models and appended in a marked section.
       Still REFERENCE ONLY: the generated section lacks the CHECK constraints
       and triggers the curated sections carry, and only migrations are ever
       applied. A pg_dump-based regeneration would be better; pg_dump was not
       available on this machine.

Still blocking a confident production claim:
   1. Nothing has been verified against a realistic environment. Every "it
      works" here means tests and a local stack, never staging under load.
   2. Retention periods are unset, so nothing is ever deleted (see C). The
      mechanism now exists; the numbers are a business decision.
   3. No agreed p95 budget for the chat hot path. This blocks the load test
      rather than following it — without a target the run cannot fail.

--------------------------------------------------------------------------------
1. WHAT NEEDS TO BE DONE
--------------------------------------------------------------------------------

A. Sentiment & signals (core product)
   [x] Every employee chat path persists the sentiment pipeline. Both the
       synchronous and the deferred path are now instrumented — the deferred
       one is the production default (CHAT_DEFER_NONBLOCKING_SIDE_EFFECTS), so
       instrumenting only the sync path would have left failures invisible.
   [ ] Verify in staging under real traffic. Not done — needs an environment.
   [x] Backfill/reconcile: scripts/reconcile_sentiment.py finds user messages
       with no sentiment log and reprocesses them. Safe to re-run — writes are
       idempotent now (application guard plus a partial unique index on
       sentiment_logs.message_id), so a replay cannot double-count and skew a
       score. Doubles as the replay path for anything that shows up in
       sentiment_pipeline_failures_total; previously a failed write lost the
       signal permanently while the message itself was saved.
       Checked against production: 0 user messages in the last 30 days, so
       there is currently nothing to repair there.
   [ ] HR dashboard smoke test after real chat traffic: confirm sentiment_score,
       trend, risk and top_emotion move. Covered by integration tests, not by
       an observed staging run.

A2. Composer dropping sends — ROOT CAUSE FOUND AND FIXED
   [x] The real cause was never in ChatPanel: ChatContext.send had a 500ms
       debounce that returned early and discarded the message. The composer had
       already cleared the input by then, so the employee saw an empty box and
       assumed it had sent. It only bites when turns arrive within 500ms of
       each other, which is exactly why it reproduced in CI and never locally.
       The debounce now waits out the remainder instead of discarding.
   [ ] Queueing turns typed during an in-flight reply is still not implemented.
       Sends are refused visibly (text stays in the composer). Three attempts
       at a queue regressed — worth doing properly, but it was never the cause
       of the failures it was written to fix.

   Lesson for this area, recorded because it cost most of a session: three
   diagnoses were wrong because each was a hypothesis patched blind. What
   settled it was reading the CI server log and counting POSTs per
   conversation, then following the accepted-but-never-sent gap into
   ChatContext. Get the evidence first here; the timing only reproduces on CI.

A2b. Composer dropping sends SILENTLY — FIXED
   [x] The harm was the silence, not the refusal: a send during an in-flight
       reply cleared the input and dropped the message, so the employee saw an
       empty box and assumed it had gone. The input now clears only on the path
       that actually dispatches, so a refused send leaves the text visible.
       The button also no longer disables on transient isSending/isTyping, so
       it cannot flip disabled between a press and the click dispatching.
       Covered by frontend/e2e/composer.spec.ts, which asserts a second
       message typed during a reply is either sent or still in the box.

B. HR visibility & trust
   [x] Screens -> APIs documented: docs/SCREEN_API_MAP.md (all 27
       endpoints verified against app/api/v1, plus the debugging traps: chat
       uses the streaming endpoint, transcripts restore from local storage,
       conversation_id must be threaded, the two SSE streams are role-specific).
   [x] Signal freshness in the UI. The Employees list — where HR triages —
       now tags a score "Nd stale" past a week and "30d+ stale" past a month,
       alongside the existing "thin data" tag. Previously a score that had not
       moved in weeks looked identical to a fresh one, so HR could act on a
       number that predated whatever prompted them to look. The Dashboard
       already showed this for high-risk rows. Privacy-safe: no raw text.

C. Quality & operations
   [x] Load test chat + analytics: scripts/load_test.py, results and budgets in docs/LOAD_TEST.md (Postgres+Redis, 60 concurrent
       employees, 0 errors, budgets met on a laptop). Still needed: a run against real staging hardware with a live model.
       Harness exists: backend/scripts/loadtest.py, reports p50/p95/p99 and
       errors per endpoint. NOT YET RUN against a realistic environment — a
       local SQLite run measures SQLite, not the deployment.
   [x] Monitoring: /metrics (HR/admin only) for pipeline throughput, failures
       by error type and path, and HTTP errors by route template. Pipeline
       failures also log event=sentiment_pipeline_failed for log alerting.
       Caveat: per-process, resets on restart — a sample, not a cluster total.
   [x] Security review — RBAC and PII complete.
       Manager visibility: anonymous tickets were counted against named
       reports (on a small team that identifies the author to the manager the
       complaint may be about); appointments and documents raised to HR were
       visible to the employee's manager. Managers now see only shift changes
       and expenses.
       Route guards: every api/v1 route audited. POST /tickets/sla-scan/trigger
       had no auth at all — an unbounded DB job that also reported SLA breach
       counts. The three rooms GETs were public, leaking office layout and
       meeting patterns. A test now holds unauthenticated routes to an explicit
       allowlist with a reason each.
       PII: no message content is logged anywhere, and the audit middleware
       stores only a SHA-256 of the body. Masking gained international and
       Indian mobile formats (the most likely real number in this deployment),
       and the credit-card pattern no longer bites chunks out of UUIDs.
   [~] Data retention — mechanism built, periods still unset.
       docs/DATA_RETENTION.md enumerates every table holding employee
       free text, proposes periods, and states plainly that nothing is deleted
       today. Open gaps recorded there: no deletion job, no subject-access or
       erasure path, anonymous tickets still store user_id (anonymity is
       presentation-layer only), no residency position.
       Remaining work is a business decision on the periods, then a job.

D. Product polish (when core is stable)
   [~] Manager vs HR views: scoped data only.
       Fixed for requests and anonymous tickets. OPEN DECISION: managers still
       see per-report sentiment and attrition risk via /manager/team, derived
       from private conversations with Mark. This reads as intended rather than
       accidental, but it deserves a conscious yes/no rather than inheriting it.
   [x] Alerts: configurable thresholds. SENTIMENT_ALERT_THRESHOLD,
       RISK_ALERT_THRESHOLD, ALERT_COOLDOWN_MINUTES, EMOTION_ALERT_TRIGGERS.
       These previously read via getattr() against names never declared on
       Settings, so no deployment could actually tune them.

E. Testing
   [x] Backend: 367 tests.
   [x] Browser end-to-end (Playwright, 12 specs) including the proactive
       check-in round-trip — employee away, HR acts, employee returns and the
       message is waiting; reload does not replay it.
   [x] Playwright runs in CI (browser-e2e job, starts both servers). It has
       already paid for itself: it caught the nudge LIMIT ordering bug, the
       watermark losing HR messages, the flow-opening phrase being captured as
       its own answer, the unreachable-model crash, and the composer send-drop.

--------------------------------------------------------------------------------
2. HOW TO DO IT (practical steps)
--------------------------------------------------------------------------------

Deploying (changed — read this)
   1. `cd backend && alembic upgrade head`. Required now; the app will not
      create Postgres tables for you.
   2. Watch the boot log for schema_audit. An error there means step 1 was
      skipped or a migration is pending.
   3. DB_CREATE_ALL=true forces the old behaviour, for throwaway envs only.

Sentiment pipeline (wired in code — operationalize it)
   1. Deploy backend with latest chat.py pipeline helper.
   2. Run integration tests: pytest backend/tests/test_chat_sentiment_hr.py
   3. Manual: employee sends chat → HR refreshes Pulse/Employees → scores move.
   4. Watch /metrics: sentiment_pipeline_failures_total should stay flat.

HR dashboard verification
   1. Log in as HR → GET /api/v1/analytics/dashboard (or use UI).
   2. Cross-check one employee: SentimentLog rows vs dashboard sentiment_score.
   3. Document any delay (caching, refresh interval).

Load testing
   python -m scripts.loadtest --base-url https://staging.example.com \
       --employees 25 --hr 5 --duration 60
   Run against staging. Compare p95 against whatever you decide is acceptable
   for the chat hot path; there is no agreed budget yet — set one.

Browser e2e (needs both servers up; see playwright.config.ts header)
   cd frontend && npm run test:e2e

Safe rollout
   1. Feature flag optional: “strict_pipeline” logging only before full enforce.
   2. Staging → canary → full prod; watch error rate on SentimentPipelineService.

--------------------------------------------------------------------------------
3. HOW TO MAKE IT WORLD CLASS
--------------------------------------------------------------------------------

Accuracy & fairness
   - Move beyond lexicon-only: add a managed model (Azure/OpenAI/other) with
     fallback to rules; evaluate on labeled in-domain data. (Hybrid LLM +
     lexicon fallback exists — SENTIMENT_HYBRID_ENABLED — but has not been
     evaluated against labeled in-domain data.)
   - Multilingual support; test for bias across regions and roles. Not started.

Reliability
   - Idempotent pipeline writes: DONE (application guard plus a partial unique
     index on sentiment_logs.message_id), so a replay cannot double-count.
   - Replay job: DONE manually, via scripts/reconcile_sentiment.py.
   - Dead-letter queue: not started. A failed write is counted, logged and
     recoverable by re-running reconcile, but nothing retries it automatically.

Privacy & compliance
   - Minimize stored raw text; prefer aggregates; clear retention; DPIA-ready
     documentation; role-based redaction in HR UI. Not started. Note that
     proactive nudges now persist to chat history, which adds to the retention
     surface — worth including in that policy.

Explainability
   - HR sees “why” (factors: recent negative ratio, topics, emotion mix) not
     only a single number.

Human in the loop
   - Escalation workflows (HR review, manager coaching) tied to signals, not
     auto-disciplinary use of scores.

Performance
   - Sub-second chat; async pipeline if needed; precomputed dashboard tiles.
     No agreed latency budget exists yet — set one before the load test, or
     the numbers have nothing to fail against.

--------------------------------------------------------------------------------
4. ADVANCEMENT PLANS (phased)
--------------------------------------------------------------------------------

Phase 1 — Solidify (0–4 weeks)
   - [x] End-to-end tests: chat → DB → HR API. Backend + browser both cover it.
   - [x] Staging sign-off checklist: docs/STAGING_SIGNOFF.md, with a
         pass condition per item and a note that the load test needs an agreed
         p95 target beforehand or it cannot fail.
   - [~] Observability baseline: /metrics exists; no dashboards or alerting
         built on top of it yet.
   - [x] HR admin doc: docs/HR_METRICS.md — defines sentiment score,
         trend, risk and top emotion from the code that computes them, and is
         explicit about where they mislead (50 = no history not neutral; the
         10-point guardrail lags reality downward; silence accrues 20% of risk;
         averages are unweighted so 3 messages and 300 look alike).

Phase 2 — Smarter signals (1–3 months)
   - Hybrid sentiment: API + lexicon fallback; calibration to 0–100 scale.
   - Conversation-level scoring (rolling window of last N user messages).
   - Emotion + topic trends: already partially built — expand coverage and UI.

Phase 3 — Proactive & integrated (3–6 months)
   - Rule engine + notifications (email/Slack/Teams) with suppression/cooldowns.
   - Optional HR case/ticket creation from high-risk patterns.
   - Integrations: HRIS for org chart accuracy (manager_id, department).

Phase 4 — Scale & enterprise (6–12 months)
   - Multi-tenant, regional data residency, SSO, audit trails.
   - Formal model governance: versioning, A/B evaluation, fairness reviews.

================================================================================
END
================================================================================
