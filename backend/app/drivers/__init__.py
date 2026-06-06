"""PLC driver layer (Fase 1).

The abstract ``BaseDriver`` plus a ``DriverFactory`` make the platform
multi-PLC: the runtime talks only to ``BaseDriver``. Phase 1a implements the
OPC UA driver (with subscriptions); S7comm (1b), Modbus (1c) and the simulation
driver (7) plug in through the same factory.
"""

from app.drivers.base import BaseDriver, OnChange, Quality, TagSpec, TagValue
from app.drivers.exceptions import (
    DriverConnectionError,
    DriverError,
    DriverNotConnected,
    DriverReadError,
    DriverWriteError,
)
from app.drivers.factory import create_driver
from app.drivers.opcua import OpcUaDriver
from app.drivers.simulation import SimulationDriver

__all__ = [
    "BaseDriver",
    "DriverConnectionError",
    "DriverError",
    "DriverNotConnected",
    "DriverReadError",
    "DriverWriteError",
    "OnChange",
    "OpcUaDriver",
    "Quality",
    "SimulationDriver",
    "TagSpec",
    "TagValue",
    "create_driver",
]
