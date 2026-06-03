# runtime/

Live SCADA visualization — **Phase 2/3**.

Renders a page against live tag values pushed over the WebSocket (read-only;
writes go through `POST /actions/execute`). Bad quality / disconnected states are
shown explicitly — never the last value as if it were fresh. Empty in Phase 0.
