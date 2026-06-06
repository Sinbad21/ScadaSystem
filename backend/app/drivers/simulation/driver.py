"""SimulationDriver (Fase 7) — generators + closed-loop process model.

Thanks to the ``BaseDriver`` abstraction, simulation is just another driver:
runtime, editor, alarms, actions and the AI assistant work unchanged. Values are
produced from a **declarative** model in ``PlcConnection.config_json`` (JSON
contracts §3) — never hard-coded "demo data". The connection is explicitly
marked as simulated (badge "SIMULAZIONE" in the UI, ``source=simulation`` in
history/audit), so it is never confused with a real PLC reading.

Generators: constant, ramp, sine, random (walk), step, sequence, manual.
Process model (closed-loop): integrator, first_order — their ``when`` conditions
are expressions (§2), so the simulation reacts to actions/other tags.
"""

from __future__ import annotations

import asyncio
import logging
import math
import random
import time

from app.core.expressions import compile_expression, evaluate
from app.drivers.base import BaseDriver, OnChange, Quality, TagSpec, TagValue
from app.schemas.contracts.simulation import SimulationConfigContract

logger = logging.getLogger(__name__)


class SimulationDriver(BaseDriver):
    supports_subscription = True

    def __init__(self, config: dict) -> None:
        # Validate against the §3 contract (raises on a malformed shape).
        self._cfg = SimulationConfigContract.model_validate(config or {})
        self._scan_s = self._cfg.scan_interval_ms / 1000.0
        self._connected = False
        self._start = 0.0
        self._values: dict[str, object] = {}
        self._manual: dict[str, object] = {}
        self._proc_state: dict[str, float] = {}
        self._compiled: dict[str, object] = {}  # expr string -> compiled AST
        self._task: asyncio.Task | None = None
        self._subscribed: list[str] = []
        self._on_change: OnChange | None = None

    # --- lifecycle -------------------------------------------------------
    async def connect(self) -> bool:
        self._start = time.monotonic()
        # Seed manual generators with their initial value.
        for name, tagcfg in self._cfg.tags.items():
            gen = tagcfg.generator
            if gen.type == "manual":
                self._manual[name] = gen.initial
        # Seed process-model state and pre-compile when-expressions.
        if self._cfg.process_model:
            for rule in self._cfg.process_model.rules:
                if rule.model == "integrator":
                    self._proc_state[rule.tag] = float(rule.min)
                    self._compiled[rule.when_up] = compile_expression(rule.when_up)
                    self._compiled[rule.when_down] = compile_expression(rule.when_down)
                else:  # first_order
                    self._proc_state[rule.tag] = float(rule.ambient)
                    self._compiled[rule.when] = compile_expression(rule.when)
        # Compute an initial snapshot so the first read isn't empty.
        self._compute(dt=0.0)
        self._connected = True
        self._task = asyncio.create_task(self._run())
        logger.info("SimulationDriver connected (%d tags)", len(self._values))
        return True

    async def disconnect(self) -> None:
        self._connected = False
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

    async def is_connected(self) -> bool:
        return self._connected

    # --- reads / writes --------------------------------------------------
    async def read_tags(self, tags: list[TagSpec]) -> dict[str, TagValue]:
        now = time.time()
        out: dict[str, TagValue] = {}
        for tag in tags:
            name = tag["name"]
            if name in self._values:
                out[name] = TagValue(self._values[name], Quality.GOOD, now)
            else:
                out[name] = TagValue.bad(error="unknown simulation tag")
        return out

    async def write_tag(self, tag: TagSpec, value: object) -> bool:
        # Writes go to the SimulationDriver's internal state, never to a PLC.
        name = tag["name"]
        self._manual[name] = value
        if name in self._proc_state and isinstance(value, (int, float)):
            self._proc_state[name] = float(value)
        self._values[name] = value
        return True

    # --- subscription ----------------------------------------------------
    async def subscribe(self, tags: list[TagSpec], on_change: OnChange) -> None:
        self._subscribed = [t["name"] for t in tags]
        self._on_change = on_change
        # Push the current snapshot immediately.
        await self._push()

    async def health(self) -> dict:
        return {
            "connected": self._connected,
            "simulation": True,
            "tags": len(self._values),
            "scan_interval_ms": self._cfg.scan_interval_ms,
        }

    # --- engine ----------------------------------------------------------
    async def _run(self) -> None:
        try:
            while self._connected:
                await asyncio.sleep(self._scan_s)
                self._compute(dt=self._scan_s)
                await self._push()
        except asyncio.CancelledError:
            raise
        except Exception:  # pragma: no cover - defensive
            logger.exception("SimulationDriver tick failed")

    async def _push(self) -> None:
        if self._on_change is None:
            return
        now = time.time()
        for name in self._subscribed:
            if name in self._values:
                await self._on_change(name, TagValue(self._values[name], Quality.GOOD, now))

    def _compute(self, dt: float) -> None:
        elapsed = time.monotonic() - self._start
        # 1) generator-driven tags
        for name, tagcfg in self._cfg.tags.items():
            self._values[name] = self._gen_value(name, tagcfg.generator, elapsed)
        # 2) process-model tags (closed loop, evaluated against current values)
        if self._cfg.process_model and dt > 0:
            for rule in self._cfg.process_model.rules:
                self._values[rule.tag] = self._proc_value(rule, dt)
        elif self._cfg.process_model:
            for rule in self._cfg.process_model.rules:
                self._values[rule.tag] = self._proc_state[rule.tag]

    def _gen_value(self, name: str, gen, elapsed: float):  # noqa: ANN001
        gtype = gen.type
        if gtype == "constant":
            return gen.value
        if gtype == "manual":
            return self._manual.get(name, gen.initial)
        if gtype == "sine":
            mid = (gen.min + gen.max) / 2.0
            amp = (gen.max - gen.min) / 2.0
            phase = gen.phase_s or 0.0
            val = mid + amp * math.sin(2 * math.pi * (elapsed + phase) / gen.period_s)
            return self._noisy(val, gen.noise)
        if gtype == "random":
            if gen.step:
                prev = self._values.get(name)
                base = prev if isinstance(prev, (int, float)) else (gen.min + gen.max) / 2.0
                val = base + random.uniform(-gen.step, gen.step)
                return max(gen.min, min(gen.max, val))
            return random.uniform(gen.min, gen.max)
        if gtype == "ramp":
            span = gen.duration_s
            t = elapsed % span if gen.repeat else min(elapsed, span)
            frac = t / span if span else 1.0
            return gen.from_ + (gen.to - gen.from_) * frac
        if gtype == "step":
            value = gen.values[0].value
            for point in gen.values:
                if elapsed >= point.t_s:
                    value = point.value
            return value
        if gtype == "sequence":
            total = sum(s.duration_s for s in gen.steps)
            t = (elapsed % total) if gen.loop else min(elapsed, total)
            acc = 0.0
            for s in gen.steps:
                acc += s.duration_s
                if t < acc:
                    return s.value
            return gen.steps[-1].value
        # statemachine and any future types: hold last/None for now.
        return self._values.get(name)

    def _proc_value(self, rule, dt: float) -> float:  # noqa: ANN001
        state = self._proc_state[rule.tag]
        if rule.model == "integrator":
            if bool(evaluate(self._compiled[rule.when_up], self._values)):
                state += rule.rate_up * dt
            if bool(evaluate(self._compiled[rule.when_down], self._values)):
                state -= rule.rate_down * dt
            state = max(rule.min, min(rule.max, state))
        else:  # first_order
            active = bool(evaluate(self._compiled[rule.when], self._values))
            target = rule.target if active else rule.ambient
            state += (target - state) * (dt / rule.tau_s)
        state = self._noisy(state, rule.noise)
        self._proc_state[rule.tag] = state
        return state

    @staticmethod
    def _noisy(value: float, noise: float | None) -> float:
        if noise:
            return value + random.uniform(-noise, noise)
        return value
