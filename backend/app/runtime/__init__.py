"""Runtime engine (subscription + polling + WebSocket) — Phase 2.

Written against storage interfaces (live cache / historian / pub-sub) so the
same engine runs on the cloud stack (Redis + TimescaleDB) and the local ``.exe``
runtime (in-memory + SQLite). Placeholder in Phase 0.
"""
