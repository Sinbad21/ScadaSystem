"""Driver-layer errors — explicit, never silent.

The runtime surfaces these to the UI as real error states (disconnected, bad
quality, write refused) instead of pretending a value is fresh.
"""

from __future__ import annotations


class DriverError(Exception):
    """Base class for all driver errors."""


class DriverConnectionError(DriverError):
    """Connection to the PLC/endpoint failed or was lost."""


class DriverNotConnected(DriverError):
    """An operation was attempted while the driver is not connected."""


class DriverReadError(DriverError):
    """A read operation failed."""


class DriverWriteError(DriverError):
    """A write operation failed (refused, type/range, or transport error)."""
