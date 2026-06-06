"""Demo simulation seeding (Fase 7) — a labelled, declarative water/wastewater
scenario so the platform runs end-to-end without a PLC.

This is NOT mockup data: it creates a real ``simulation`` PlcConnection whose
declarative config (§3) drives the SimulationDriver. Values flow through the
same runtime path as a real PLC and are explicitly marked as simulation.
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_project_role
from app.core.database import get_db
from app.models.connection import PlcConnection
from app.models.enums import DataType, DriverType, Role, TagAccess
from app.models.tag import Tag

router = APIRouter(prefix="/projects/{project_id}", tags=["simulation"])

_DEMO_NAME = "Simulazione depurazione"

# Declarative simulation config (JSON contracts §3): generators + closed-loop.
_DEMO_CONFIG = {
    "scan_interval_ms": 1000,
    "tags": {
        "portata_in": {"generator": {"type": "sine", "min": 0, "max": 250, "period_s": 120, "noise": 3.0}},
        "ph": {"generator": {"type": "random", "min": 6.8, "max": 7.6, "step": 0.05}},
        "ossigeno_disciolto": {"generator": {"type": "sine", "min": 1.0, "max": 4.0, "period_s": 90, "noise": 0.1}},
        "pompa_carico": {"generator": {"type": "manual", "initial": False}},
        "valvola_scarico": {"generator": {"type": "manual", "initial": False}},
    },
    "process_model": {
        "rules": [
            {
                "tag": "livello_vasca",
                "model": "integrator",
                "rate_up": 2.0,
                "when_up": "{pompa_carico}",
                "rate_down": 1.5,
                "when_down": "{valvola_scarico}",
                "min": 0,
                "max": 100,
                "noise": 0.2,
            },
            {
                "tag": "temp_motore",
                "model": "first_order",
                "target": 75,
                "when": "{pompa_carico}",
                "ambient": 20,
                "tau_s": 60,
                "noise": 0.3,
            },
        ]
    },
}

# (name, data_type, access, unit, description)
_DEMO_TAGS = [
    ("portata_in", DataType.real, TagAccess.read, "m³/h", "Portata in ingresso"),
    ("ph", DataType.real, TagAccess.read, "pH", "pH vasca"),
    ("ossigeno_disciolto", DataType.real, TagAccess.read, "mg/L", "Ossigeno disciolto (DO)"),
    ("livello_vasca", DataType.real, TagAccess.read, "%", "Livello vasca"),
    ("temp_motore", DataType.real, TagAccess.read, "°C", "Temperatura motore"),
    ("pompa_carico", DataType.bool, TagAccess.readwrite, None, "Pompa di carico (comandabile)"),
    ("valvola_scarico", DataType.bool, TagAccess.readwrite, None, "Valvola di scarico (comandabile)"),
]


@router.post(
    "/seed-simulation",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_project_role(Role.admin))],
)
async def seed_simulation(project_id: uuid.UUID, db: AsyncSession = Depends(get_db)) -> dict:
    # Idempotent: reuse the demo connection if it already exists.
    existing = await db.execute(
        select(PlcConnection).where(
            PlcConnection.project_id == project_id, PlcConnection.name == _DEMO_NAME
        )
    )
    conn = existing.scalar_one_or_none()
    created = False
    if conn is None:
        conn = PlcConnection(
            project_id=project_id,
            name=_DEMO_NAME,
            driver_type=DriverType.simulation,
            config_json=_DEMO_CONFIG,
            enabled=True,
            poll_interval_ms=1000,
        )
        db.add(conn)
        await db.flush()
        for name, dtype, access, unit, desc in _DEMO_TAGS:
            db.add(
                Tag(
                    project_id=project_id,
                    plc_connection_id=conn.id,
                    name=name,
                    address=name,
                    data_type=dtype,
                    access=access,
                    description=desc,
                    unit=unit,
                )
            )
        created = True

    # Persist before asking the runtime to reconcile (it reads via its own session).
    await db.commit()

    # Pick it up immediately if the runtime is running.
    from app.runtime.engine import get_runtime

    runtime = get_runtime()
    if runtime is not None:
        try:
            await runtime.reconcile()
        except Exception:
            pass

    tags = (
        await db.execute(select(Tag).where(Tag.plc_connection_id == conn.id))
    ).scalars().all()
    if not tags and not created:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="demo connection exists but has no tags",
        )
    return {
        "connection_id": str(conn.id),
        "name": conn.name,
        "driver_type": conn.driver_type.value,
        "created": created,
        "tags": [{"id": str(t.id), "name": t.name, "access": t.access.value} for t in tags],
    }
