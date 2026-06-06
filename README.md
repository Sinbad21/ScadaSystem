# SCADA Platform

Web platform to **build and run SCADA systems** for multi-vendor PLCs (OPC UA
first, plus Siemens S7comm and Modbus), with declarative configuration, a
historian and an integrated AI assistant. Target sector for the first release:
water/wastewater treatment; architecture stays general-purpose.

> **Status: Phase 0 done · Phase 1a (OPC UA driver) done.**
> Phase 0 foundation: monorepo layout, the full PostgreSQL/SQLAlchemy data
> model, Alembic migrations (with the TimescaleDB hypertable + compression/
> retention policies), JWT auth with **per-project RBAC**, a health-check API,
> the JSON-contract validators (§1–8), and a `docker-compose` that brings the
> whole stack up.
> Phase 1a adds the **driver layer**: the abstract `BaseDriver`, a
> `DriverFactory`, and the **OPC UA driver** (`asyncua`) with subscriptions,
> server quality/timestamp, type-correct writes and address-space browse —
> verified end-to-end against a real in-process OPC UA test server. The driver
> is not yet wired into the running app (that is the runtime engine, Phase 2).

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
  app/core      config, database, redis, security
  app/models    User, Project, ProjectMembership, PlcConnection, Tag, Page,
                PageVersion, Action, AuditLog, AlarmDefinition, AlarmEvent,
                TagValue (TimescaleDB hypertable)
  app/schemas   API schemas + contracts/ (scada-json-contracts §1–8 validators)
  app/api       health, auth, projects (per-project RBAC dependency)
  app/drivers   BaseDriver + DriverFactory + OPC UA driver (Phase 1a);
                S7comm/Modbus = 1b/1c   ·   app/runtime (Phase 2)   app/ai (Phase 5)
  alembic/      initial migration + Timescale hypertable/policies
  tests/        health, auth, RBAC, models, JSON contracts, OPC UA driver
frontend/   React + TypeScript + Vite. Phase 0 shows real backend health.
  src/editor (Phase 3)  src/runtime (Phase 2/3)  src/components (Phase 4)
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
compression policy and a 12-month retention policy.

**Smoke test:**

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

S7comm & Modbus drivers (Phase 1b/1c), runtime engine + WebSocket (Phase 2),
Konva editor (Phase 3), object library (Phase 4), AI (Phase 5), local `.exe`
export (Phase 6), simulation driver (Phase 7), advanced alarms/UDT/faceplates/
reporting (Phase 8+). The OPC UA driver exists and is tested, but is wired into
the live system in Phase 2.
