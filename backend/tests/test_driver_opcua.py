"""OPC UA driver integration tests — against a REAL in-process asyncua server.

No mocks: we stand up an `asyncua.Server` with writable nodes and exercise the
driver end-to-end (connect, read with server quality/timestamp, type-correct
write, subscription push, browse). This is the Phase 1a milestone that proves
the architecture: a value changes on the server and the subscription delivers it.
"""

from __future__ import annotations

import asyncio
import logging
import socket
from dataclasses import dataclass

import pytest
import pytest_asyncio
from asyncua import Server, ua

from app.drivers import (
    DriverConnectionError,
    OpcUaDriver,
    Quality,
    create_driver,
)

# asyncua is chatty; keep test output readable.
logging.getLogger("asyncua").setLevel(logging.CRITICAL)


def _free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


@dataclass
class ServerInfo:
    endpoint: str
    plc_node_id: str
    specs: list[dict]
    vars: dict


@pytest_asyncio.fixture
async def opcua_server():
    endpoint = f"opc.tcp://127.0.0.1:{_free_port()}/freeopcua/server/"
    server = Server()
    await server.init()
    server.set_endpoint(endpoint)
    idx = await server.register_namespace("test")
    plc = await server.nodes.objects.add_object(idx, "PLC")

    # Nodes are created with explicit variant types matching the driver's
    # data_type mapping (real → Float32, like a Siemens REAL).
    v_run = await plc.add_variable(idx, "run", ua.Variant(False, ua.VariantType.Boolean))
    v_count = await plc.add_variable(idx, "count", ua.Variant(7, ua.VariantType.Int32))
    v_temp = await plc.add_variable(idx, "temp", ua.Variant(25.0, ua.VariantType.Float))
    v_name = await plc.add_variable(idx, "name", ua.Variant("pump1", ua.VariantType.String))
    for v in (v_run, v_count, v_temp, v_name):
        await v.set_writable()

    specs = [
        {"name": "run", "address": v_run.nodeid.to_string(), "data_type": "bool"},
        {"name": "count", "address": v_count.nodeid.to_string(), "data_type": "int"},
        {"name": "temp", "address": v_temp.nodeid.to_string(), "data_type": "real"},
        {"name": "name", "address": v_name.nodeid.to_string(), "data_type": "string"},
    ]
    info = ServerInfo(
        endpoint=endpoint,
        plc_node_id=plc.nodeid.to_string(),
        specs=specs,
        vars={"run": v_run, "count": v_count, "temp": v_temp, "name": v_name},
    )
    await server.start()
    try:
        yield info
    finally:
        await server.stop()


@pytest_asyncio.fixture
async def driver(opcua_server: ServerInfo):
    d = OpcUaDriver(
        {
            "endpoint": opcua_server.endpoint,
            "subscription": {
                "publishing_interval_ms": 100,
                "sampling_interval_ms": 50,
                "queue_size": 10,
            },
        }
    )
    await d.connect()
    try:
        yield d
    finally:
        await d.disconnect()


async def test_connect_health_disconnect(driver, opcua_server):
    assert await driver.is_connected() is True
    health = await driver.health()
    assert health["connected"] is True
    assert health["endpoint"] == opcua_server.endpoint

    await driver.disconnect()
    assert await driver.is_connected() is False


async def test_read_tags_with_quality_and_timestamp(driver, opcua_server):
    values = await driver.read_tags(opcua_server.specs)
    assert values["run"].value is False
    assert values["count"].value == 7
    assert abs(values["temp"].value - 25.0) < 1e-6
    assert values["name"].value == "pump1"
    # quality/timestamp come from the server
    for tv in values.values():
        assert tv.quality is Quality.GOOD
        assert tv.timestamp > 0


async def test_write_then_read_each_type(driver, opcua_server):
    await driver.write_tag(opcua_server.specs[0], True)  # run
    await driver.write_tag(opcua_server.specs[1], 123)  # count
    await driver.write_tag(opcua_server.specs[2], 42.5)  # temp
    await driver.write_tag(opcua_server.specs[3], "blower2")  # name

    values = await driver.read_tags(opcua_server.specs)
    assert values["run"].value is True
    assert values["count"].value == 123
    assert abs(values["temp"].value - 42.5) < 1e-6
    assert values["name"].value == "blower2"


async def test_subscription_pushes_changes(driver, opcua_server):
    received: asyncio.Queue = asyncio.Queue()

    async def on_change(name, tv):
        await received.put((name, tv.value))

    await driver.subscribe(opcua_server.specs, on_change)

    # Change a value on the server; the subscription must deliver it.
    await opcua_server.vars["temp"].write_value(
        ua.DataValue(ua.Variant(88.0, ua.VariantType.Float))
    )

    seen: dict[str, float] = {}
    deadline = asyncio.get_event_loop().time() + 5.0
    while asyncio.get_event_loop().time() < deadline:
        try:
            name, value = await asyncio.wait_for(received.get(), timeout=2.0)
        except asyncio.TimeoutError:
            break
        seen[name] = value
        if seen.get("temp") == 88.0:
            break
    assert seen.get("temp") == 88.0


async def test_browse_nodes(driver, opcua_server):
    children = await driver.browse_nodes(opcua_server.plc_node_id)
    names = {c["browse_name"] for c in children}
    assert {"run", "count", "temp", "name"} <= names
    by_name = {c["browse_name"]: c for c in children}
    assert by_name["run"]["node_class"] == "Variable"
    assert by_name["temp"]["data_type"] == "Float"


# --- DriverFactory (no server needed) --------------------------------------
def test_factory_creates_opcua():
    d = create_driver("opcua", {"endpoint": "opc.tcp://127.0.0.1:4840"})
    assert isinstance(d, OpcUaDriver)


def test_factory_unimplemented_drivers_are_explicit():
    # simulation (Phase 7) and opcua (1a) are implemented; S7/Modbus are not yet.
    for driver_type in ("s7comm", "modbus"):
        with pytest.raises(NotImplementedError):
            create_driver(driver_type, {})


def test_factory_unknown_driver():
    with pytest.raises(ValueError):
        create_driver("frobnicate", {})


def test_opcua_requires_endpoint():
    with pytest.raises(DriverConnectionError):
        create_driver("opcua", {})
