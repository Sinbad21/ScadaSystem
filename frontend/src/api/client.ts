// REST client for the SCADA backend.
//
// The base URL comes from VITE_API_BASE (set per environment); in docker-compose
// the browser reaches the backend on the host at http://localhost:8000.

export const API_BASE: string =
  import.meta.env.VITE_API_BASE ?? "http://localhost:8000";

export interface HealthStatus {
  status: string;
  version: string;
  components: {
    database: "up" | "down";
    redis: "up" | "down";
  };
}

export async function fetchHealth(): Promise<HealthStatus> {
  const resp = await fetch(`${API_BASE}/health`);
  if (!resp.ok) {
    throw new Error(`Backend returned ${resp.status}`);
  }
  return (await resp.json()) as HealthStatus;
}
