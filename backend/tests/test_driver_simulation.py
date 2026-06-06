"""SimulationDriver tests (Fase 7) — generators, manual override, closed loop."""

from __future__ import annotations

import asyncio

import pytest
from pydantic import ValidationError

from app.drivers import SimulationDriver, create_driver

_CLOSED_LOOP = {
    "scan_interval_ms": 50,
    "tags": {
        "portata_in": {"generator": {"type": "sine", "min": 0, "max": 250, "period_s": 120}},
        "setpoint": {"generator": {"type": "constant", "value": 2.0}},
        "pompa_run": {"generator": {"type": "manual", "initial": False}},
    },
    "process_model": {
        "rules": [
            {
                "tag": "livello_vasca",
                "model": "integrator",
                "rate_up": 50.0,
                "when_up": "{pompa_run}",
                "rate_down": 0.0,
                "when_down": "false",
                "min": 0,
                "max": 100,
            }
        ]
    },
}


async def test_read_constant_and_manual():
    d = SimulationDriver(
        {
            "tags": {
                "sp": {"generator": {"type": "constant", "value": 2.0}},
                "run": {"generator": {"type": "manual", "initial": False}},
            }
        }
    )
    await d.connect()
    try:
        vals = await d.read_tags(
            [{"name": "sp", "data_type": "real"}, {"name": "run", "data_type": "bool"}]
        )
        assert vals["sp"].value == 2.0
        assert vals["run"].value is False

        # manual override (operator forcing a value) → internal state, never a PLC
        await d.write_tag({"name": "run", "data_type": "bool"}, True)
        vals = await d.read_tags([{"name": "run", "data_type": "bool"}])
        assert vals["run"].value is True
    finally:
        await d.disconnect()


async def test_subscribe_pushes_values():
    d = SimulationDriver(
        {
            "scan_interval_ms": 50,
            "tags": {"x": {"generator": {"type": "sine", "min": 0, "max": 10, "period_s": 1}}},
        }
    )
    await d.connect()
    q: asyncio.Queue = asyncio.Queue()

    async def on_change(name, tv):
        await q.put((name, tv.value))

    await d.subscribe([{"name": "x", "data_type": "real"}], on_change)
    try:
        values = [await asyncio.wait_for(q.get(), timeout=2.0) for _ in range(3)]
        assert all(name == "x" for name, _ in values)
    finally:
        await d.disconnect()


async def test_process_model_integrator_rises_when_pump_on():
    d = SimulationDriver(_CLOSED_LOOP)
    await d.connect()
    try:
        specs = [{"name": "livello_vasca", "data_type": "real"}]
        before = (await d.read_tags(specs))["livello_vasca"].value
        # Start the pump → closed loop: level integrates upward.
        await d.write_tag({"name": "pompa_run", "data_type": "bool"}, True)
        await asyncio.sleep(0.4)
        after = (await d.read_tags(specs))["livello_vasca"].value
        assert after > before
    finally:
        await d.disconnect()


def test_factory_creates_simulation():
    d = create_driver("simulation", {"tags": {}})
    assert isinstance(d, SimulationDriver)


def test_invalid_generator_rejected():
    with pytest.raises(ValidationError):
        SimulationDriver({"tags": {"x": {"generator": {"type": "nope"}}}})
