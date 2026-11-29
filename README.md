# ClientOps — Customer Implementation & Support Portal

The customer-facing side of the OpsBridge ecosystem (project 5 of 5). When a
B2B software company signs a customer, ClientOps is the workspace where the
whole journey is managed — kickoff, configuration, integration testing,
training, go-live, and then support — so nothing falls through the cracks
and the customer always knows where things stand.

**Strongest for:** Business Analyst, Support Engineer, Forward Deployed
Engineer roles — it demonstrates requirements, acceptance criteria, customer
journeys, decisions/blockers/assumptions and runbooks, not just code.

**Live links:**
- Frontend: https://clientops-pi.vercel.app (note: `clientops.vercel.app` is a different app owned by someone else — the `-pi` suffix is ours)
- API: https://clientops-api.onrender.com
- API docs: https://clientops-api.onrender.com `/docs`

## The demo story (2 minutes)

Open the site, click **Launch live demo** — it signs you in as the
implementer and opens the **Northwind Traders** workspace:

1. **Create a workspace** — a new customer gets contacts, a target go-live
   date and an owner. (Northwind is already seeded mid-onboarding.)
2. **Kickoff & plan** — milestones with acceptance criteria, dependencies
   and due dates. A milestone cannot complete until its dependency is done,
   and completing one requires written evidence. The server enforces both.
3. **Configure the integration** — endpoints and keys go in the
   configuration register. Secrets are Fernet-encrypted at rest and only
   ever shown masked — even to admins.
4. **Readiness checklist** — checklists gate the go-live milestone.
5. **Log a P1 incident** — invoice sync stops. It auto-escalates to
   Incident Response with a 30-minute response SLA, a customer-facing
   plain-language update, staff-only internal notes, and a linked runbook.
   Follow the timeline to resolution.
6. **Generate the handover** — one click produces the go-live + support
   handover summary (markdown + download) from live workspace data.

Then sign out and sign in as **customer@clientops.demo** — the same
workspace, but no internal notes, no audit log, no handover tab, and no
other tenant's data. That split is the point.

## Demo logins

Password for all: **`demo1234`**

| Email | Role | Sees |
|---|---|---|
| `implementer@clientops.demo` | Implementer (staff) | All workspaces, technical notes, plans, config |
| `customer@clientops.demo` | Customer | Northwind Traders only, plain language |
| `customer-acme@clientops.demo` | Customer | Acme Retail only |
| `admin@clientops.demo` | Admin | Everything, incl. handover + audit log |

## What it does

- **Onboarding workspaces** — contacts, plan, status (kickoff → configuring
  → integration testing → training → go-live → live), target go-live, owner.
- **Implementation plans** — milestones with acceptance criteria,
  dependencies (enforced), due dates, overdue calculation, checklists and
  completion evidence.
- **Configuration register** — per-customer settings and integration
  endpoints. Secrets encrypted at rest (Fernet), masked in every response,
  never logged, rotatable without ever revealing the value.
- **Incidents** — severity P1–P4, impact, affected service, owner,
  customer-facing message vs staff-only internal notes, workaround,
  resolution, timeline events (customer-visible vs internal), linked
  runbook. P1/P2 auto-escalate to the right team with a response SLA;
  manual escalation available for P3/P4.
- **Knowledge base** — searchable troubleshooting articles and runbooks
  (title match ranked first), helpful-vote counter.
- **Communication log** — status updates, meeting notes, decisions,
  blockers, assumptions, action items; customer-visible vs internal.
- **Customer health view** — progress %, open (critical) incidents, overdue
  milestones, health score + Green/Amber/Red, recent activity.
- **Handover export** — go-live + support handover summary generated from
  live data (JSON + markdown download), with measured generation time.
- **Access control** — JWT auth (60-min tokens), bcrypt passwords, login
  rate limiting (5 failed attempts → 5-min lockout), RBAC
  (admin/implementer/customer) and tenant isolation checked on the server
  on every request. Customers get a 404 (not a 403) for other tenants, so
  another tenant's existence does not leak.
- **Ecosystem status** — live HTTP checks against the other four projects'
  public URLs (OpsBridge, IntegrationHub, QualityGate, ShipOps), cached
  60 s. Real status codes + latencies; unreachable is reported as
  unreachable, never faked green.
- **Audit log** — every mutation recorded per workspace.

## How to run locally

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r backend/requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8000 --app-dir backend
# API on :8000 — demo data seeds itself on first startup.
cd frontend && npm install && npm run dev   # Vite on :5173
```

Or `docker compose up --build` (API :8000, frontend :5173).

Set `DATABASE_URL` to a Postgres URL to switch from the default SQLite
file. Set `CLIENTOPS_SECRET_KEY` in production (never ship the dev default).

## API

Interactive docs at `/docs`. Main routes:

| Route | What |
|---|---|
| `POST /api/auth/login` | JWT login (rate-limited) |
| `GET /api/workspaces` | List (customers: own only) |
| `GET /api/workspaces/{id}/health` | Health view |
| `GET /api/workspaces/{id}/handover` | Handover summary (staff) |
| `GET/POST /api/workspaces/{id}/milestones` (+ `/checklist`) | Plan |
| `GET/POST/PATCH/DELETE /api/workspaces/{id}/config` | Config register |
| `GET/POST/PATCH /api/workspaces/{id}/incidents` (+ `/escalate`, `/events`) | Incidents |
| `GET /api/kb`, `GET /api/kb/search?q=` | Knowledge base |
| `GET/POST /api/workspaces/{id}/comms` | Communication log |
| `GET /api/workspaces/{id}/audit` | Audit log (staff) |
| `GET /api/ecosystem/status` | Live checks of the other projects |

## Measured numbers

Method: pytest run on this VM (Nov 29, 2026); local smoke test with
`python -m pytest` + `urllib` against a local uvicorn server, single
requests each; ecosystem latencies from the live `/api/ecosystem/status`
endpoint the same day. Nothing here is invented.

| Metric | Measured |
|---|---|
| Backend tests | **97 passed, 0 failed** (146 s on this VM; bcrypt rounds lowered to 4 in tests only — production keeps the passlib default) |
| Frontend build | `npm run build` passes in ~1.3 s (vite 6; JS 181 kB / 55.7 kB gzip, CSS 8.5 kB) |
| Local smoke test | **22/22 checks passed** (full demo story: login → create workspace → kickoff → config secret masked → checklist → P1 auto-escalation → resolution → handover → customer isolation) |
| Handover generation | **56.1 ms** server-side (2 milestones, 1 incident); API round-trip 136 ms |
| Typical local API latency | `/health` 1 ms, list workspaces 4–6 ms, create workspace 145 ms |
| Live ecosystem check | **6/6 healthy**, latencies 130–1300 ms per service (OpsBridge 401 ms, OpsBridge API 463 ms, IntegrationHub 437 ms, IntegrationHub API 261 ms, QualityGate 574 ms, ShipOps 1300 ms — Render free tier waking) |
| Seeded demo data | 4 users, 3 workspaces, 11 milestones, 10 checklist items, 8 config entries (4 of them secrets), 3 incidents, 7 KB articles (2 runbooks), 8 comms entries |
| Demo tenant state | Northwind: 33% complete (2/6 milestones), health Amber (progress < 50%), 1 open P3 incident, 1 resolved P1 with full timeline + runbook; Acme: 1 overdue milestone |

## What's real / what's demo

- **Real:** workspaces, plans, config register (encrypted + masked
  secrets), incidents with escalation routing, KB search, communication
  log, health scoring, handover generation, RBAC + tenant isolation,
  audit log — all enforced server-side and covered by the 97 tests.
- **Real:** the ecosystem status panel — genuine HTTP checks against the
  live OpsBridge, IntegrationHub, QualityGate and ShipOps URLs.
- **Demo data:** the three seeded customers (Northwind Traders, Acme
  Retail, Globex Logistics) and their history are fictional, created for
  the demo and labelled "Demo data" in the UI. Anything a user creates
  after sign-in is real activity in that database.
- **Not a live integration:** ClientOps does not write to OpsBridge or
  IntegrationHub. It only reads their public pages/health endpoints for
  the status check. No email or Slack notifications are sent — escalations
  are recorded with their SLA in the app (a production deploy would wire
  a notification worker to the escalation events).
- **Free-tier caveats:** Render sleeps when idle (~60 s wake); SQLite
  resets on redeploy (re-seeds demo data). The ecosystem check caches
  for 60 s.

## Deliberate simplifications

- No file attachments (the spec's attachment checks are therefore N/A);
  completion evidence is text.
- No email/Slack notifications — escalation is recorded in-app with SLA.
- No refresh tokens — 60-minute JWTs; sign in again after expiry.
- Login rate limiting is in-memory (per-process); a production deploy
  would use Redis.
- The ecosystem panel reads public pages only; there is no shared auth or
  data sync with the other projects.

## Project layout

```
backend/app/          FastAPI app (config, database, models, auth, security,
                      serializers, logic, main)
backend/app/routers/  auth, workspaces (+health/handover/audit), plans,
                      config_entries, incidents, kb, comms, ecosystem
backend/seed.py       demo tenants (idempotent, runs on first startup)
tests/                97 pytest tests (auth, RBAC/isolation, plans,
                      incidents, config secrets, KB, handover, health)
frontend/src/         React/Vite (Landing, App, WorkspaceView, api, styles)
render.yaml           Render free-tier API (no preDeployCommand — seeds on startup)
Dockerfile            backend image
docker-compose.yml    local full-stack run
.github/workflows/tests.yml   backend pytest + frontend build on every push
```
