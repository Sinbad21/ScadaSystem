# SCADA Platform

Web platform to **build and run SCADA systems** for multi-vendor PLCs (OPC UA
first, plus Siemens S7comm and Modbus), with declarative configuration, a
historian and an integrated AI assistant. Target sector for the first release:
water/wastewater treatment; architecture stays general-purpose.

> **Status: Phase 0 · 1a (OPC UA) · 7 (simulation) · 2 (runtime core) done.**
> Phase 0 foundation: monorepo layout, the full PostgreSQL/SQLAlchemy data
> model, Alembic migrations (TimescaleDB hypertable + compression/retention),
> JWT auth with **per-project RBAC**, health API, the JSON-contract validators
> (§1–8), and a `docker-compose` that brings the whole stack up.
> Phase 1a — the **driver layer**: abstract `BaseDriver`, `DriverFactory`, and
> the **OPC UA driver** (`asyncua`) with subscriptions, server quality/timestamp,
> type-correct writes and browse.
> Phase 7 — the **SimulationDriver**: generators + a closed-loop process model
> (declarative §3), plus a safe **expression evaluator** (§2).
> Phase 2 — the **runtime engine** + **WebSocket** (§9): the connection manager
> connects/subscribes/polls, applies raw→EU scaling, writes the live cache +
> historian, and pushes values to clients. The frontend shows **live simulated
> values updating in the browser** — toggle `pompa_carico` and watch
> `livello_vasca` rise (closed loop). Alarm evaluation and the Konva editor are
> the next slices.

---

## Architecture (non-negotiable principles)

- **The browser never talks to a PLC.** All protocols terminate in the backend
  gateway; the frontend gets values over WebSocket (Phase 2).
- **Config vs runtime split.** The editor produces *declarative configuration*
  (JSON), never executable code — which is what makes it safe and AI-editable.
- **Multi-tenant / multi-project**, with the role living on `ProjectMembership`
  (a user can be `editor` on one project and `viewer` on another).
- **Every write is validated and audited** (role → tag writable → range → audit).
- **No mockup data.** Every value shown is real or explicitly "not available".
  The one labelled exception is simulation mode (Phase 7).
- **Storage abstraction.** The same code runs on the server stack (PostgreSQL +
  TimescaleDB + Redis) and, later, the local `.exe` runtime (SQLite + in-memory).

See the master prompt (`scada-web-prompt-master-rev10.md`) and the JSON contracts
(`scada-json-contracts.md`) for the full specification.

## Repository layout

```
backend/    FastAPI + SQLAlchemy (async). Models, schemas, JSON-contract
            validators, auth + RBAC, health API, Alembic migrations.
  app/core      config, database, redis, security, expressions (§2), scaling (§1)
  app/models    User, Project, ProjectMembership, PlcConnection, Tag, Page,
                PageVersion, Action, AuditLog, AlarmDefinition, AlarmEvent,
                TagValue (TimescaleDB hypertable)
  app/schemas   API schemas + contracts/ (scada-json-contracts §1–8 validators)
  app/api       health, auth, projects, tags, connections, simulation, ws
  app/drivers   BaseDriver + DriverFactory + OPC UA (1a) + Simulation (7);
                S7comm/Modbus = 1b/1c
  app/runtime   engine (connection manager) + storage (cache/bus/historian)
  alembic/      initial migration + Timescale hypertable/policies
  tests/        health, auth, RBAC, models, contracts, OPC UA, simulation,
                expressions, runtime + WebSocket  (80 tests)
frontend/   React + TypeScript + Vite — login + live monitor of tag values.
  src/runtime  LiveMonitor (live values via WebSocket)
  src/api      REST client + ScadaSocket   ·   src/editor (Phase 3)  src/components (Phase 4)
docker/     docker-compose.yml (db+timescale, redis, backend, frontend)
```

## Quick start (Docker — the whole stack)

Requires Docker + Docker Compose.

```bash
cd docker
docker compose up --build
```

- Frontend: <http://localhost:3000>
- Backend API docs (Swagger): <http://localhost:8000/docs>
- Health: <http://localhost:8000/health>

The backend container runs `alembic upgrade head` on start, which creates the
schema and turns `tag_values` into a TimescaleDB hypertable with a 7-day
compression policy and a 12-month retention policy. It then starts the **runtime
engine**, which connects every enabled `PlcConnection` and pushes values over
WebSocket.

**See it live (simulation, no PLC needed):**
1. Open <http://localhost:3000> and **Registrati** (first user = admin), then **Accedi**.
2. Click **▶ Avvia demo simulazione** — this creates a labelled `simulation`
   connection (water/wastewater scenario) and opens the live monitor.
3. Watch `portata_in`, `ph`, `livello_vasca`… update live. Click **Accendi** on
   `pompa_carico` and watch `livello_vasca` and `temp_motore` rise — the
   closed-loop process model reacting to your command, end-to-end.

**API smoke test:**

```bash
# 1) register the first user (becomes platform superadmin)
curl -X POST http://localhost:8000/api/v1/auth/register \
  -H 'Content-Type: application/json' \
  -d '{"email":"admin@example.com","password":"supersecret123"}'

# 2) log in → get a JWT
TOKEN=$(curl -s -X POST http://localhost:8000/api/v1/auth/login \
  -d 'username=admin@example.com&password=supersecret123' | python3 -c 'import sys,json;print(json.load(sys.stdin)["access_token"])')

# 3) create a project (creator becomes admin via ProjectMembership)
curl -X POST http://localhost:8000/api/v1/projects \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"name":"Depuratore Nord"}'
```

## Local development (backend without Docker)

```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt

# Run against SQLite (no DB server needed):
export DATABASE_URL="sqlite+aiosqlite:///./scada.db"
uvicorn main:app --reload          # → http://localhost:8000

# Run the test suite (uses in-memory SQLite):
pytest -q
```

For PostgreSQL/TimescaleDB locally, point `DATABASE_URL` at your instance and run
`alembic upgrade head`.

## Local development (frontend)

```bash
cd frontend
npm install
npm run dev        # → http://localhost:3000 (expects backend at :8000)
npm run build      # type-check + production build
```

## Data model (Phase 0)

`User`, `Project`, `ProjectMembership` (role: admin/editor/operator/viewer),
`PlcConnection` (driver_type, `config_json`), `Tag` (scaling, access, source,
expression, deadband), `Page` + `PageVersion` (versioned `layout_json`),
`Action` (declarative), `AuditLog`, `AlarmDefinition` + `AlarmEvent`, and
`TagValue` — the `(time, tag_id)` historian hypertable. Enums and JSON shapes
follow `scada-json-contracts.md` so nothing downstream invents field names.

## What's intentionally NOT here yet

S7comm & Modbus drivers (Phase 1b/1c), runtime **alarm evaluation** +
notifications (the value/connection path is done; alarm raise/clear is the next
Phase 2/8 slice), the Konva **editor** + graphic object library (Phase 3/4), AI
(Phase 5), local `.exe` export (Phase 6), UDT/faceplates/reporting (Phase 8+).
Calculated tags (`source=expression`) are validated and the evaluator exists,
but engine-side evaluation is wired in a follow-up.
