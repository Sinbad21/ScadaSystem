# runtime/

Live SCADA visualization.

- `LiveMonitor.tsx` (Phase 2): subscribes to a project's tags over the WebSocket
  and renders live values + quality, with command buttons for writable tags
  (writes go through the REST write endpoint, never the WebSocket). Shows the
  **SIMULAZIONE** badge for simulation connections, and reflects bad quality /
  disconnected states rather than showing a stale value as fresh.
- The Konva page renderer (binding graphic objects to tags, animations) arrives
  in Phase 3.
