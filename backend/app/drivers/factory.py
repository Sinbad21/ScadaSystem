"""DriverFactory — instantiate the right driver from a connection's driver_type.

The runtime asks the factory for a driver and then talks only to the
``BaseDriver`` interface; it neither knows nor cares which protocol is beneath.
Phase 1a wires OPC UA; S7/Modbus (1b/1c) and simulation (7) register here as
they land, each raising a clear "not yet implemented" until then.
"""

from __future__ import annotations

from app.drivers.base import BaseDriver
from app.drivers.opcua import OpcUaDriver
from app.drivers.simulation import SimulationDriver

# Phases that introduce the remaining drivers (used for clear error messages).
_PLANNED: dict[str, str] = {
    "s7comm": "Phase 1b",
    "modbus": "Phase 1c",
}


def create_driver(driver_type: str, config: dict) -> BaseDriver:
    """Build a driver instance for ``driver_type`` with its ``config_json``."""
    if driver_type == "opcua":
        return OpcUaDriver(config)
    if driver_type == "simulation":
        return SimulationDriver(config)
    if driver_type in _PLANNED:
        raise NotImplementedError(
            f"driver '{driver_type}' is not implemented yet ({_PLANNED[driver_type]})"
        )
    raise ValueError(f"unknown driver_type: {driver_type!r}")
