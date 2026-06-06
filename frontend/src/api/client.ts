// REST client for the SCADA backend.
//
// Base URL from VITE_API_BASE; in docker-compose the browser reaches the backend
// on the host at http://localhost:8000.

export const API_BASE: string =
  import.meta.env.VITE_API_BASE ?? "http://localhost:8000";

// --- token management ------------------------------------------------------
let token: string | null = localStorage.getItem("scada_token");

export function getToken(): string | null {
  return token;
}

export function setToken(value: string | null): void {
  token = value;
  if (value) localStorage.setItem("scada_token", value);
  else localStorage.removeItem("scada_token");
}

// --- types -----------------------------------------------------------------
export interface HealthStatus {
  status: string;
  version: string;
  components: { database: "up" | "down"; redis: "up" | "down" };
}

export interface Project {
  id: string;
  name: string;
  description: string | null;
}

export interface Tag {
  id: string;
  name: string;
  data_type: "bool" | "int" | "uint" | "real" | "string";
  access: "read" | "write" | "readwrite";
  source: "plc" | "expression";
  unit: string | null;
  description: string | null;
}

export interface Connection {
  id: string;
  name: string;
  driver_type: "opcua" | "s7comm" | "modbus" | "simulation";
  enabled: boolean;
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(options.headers as Record<string, string>),
  };
  if (token) headers.Authorization = `Bearer ${token}`;
  const resp = await fetch(`${API_BASE}${path}`, { ...options, headers });
  if (!resp.ok) {
    let detail = resp.statusText;
    try {
      detail = (await resp.json()).detail ?? detail;
    } catch {
      /* ignore */
    }
    throw new Error(typeof detail === "string" ? detail : `HTTP ${resp.status}`);
  }
  return resp.status === 204 ? (null as T) : ((await resp.json()) as T);
}

export async function fetchHealth(): Promise<HealthStatus> {
  return request<HealthStatus>("/health");
}

export async function login(email: string, password: string): Promise<void> {
  const body = new URLSearchParams({ username: email, password });
  const resp = await fetch(`${API_BASE}/api/v1/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body,
  });
  if (!resp.ok) throw new Error("Login fallito: credenziali errate?");
  const data = (await resp.json()) as { access_token: string };
  setToken(data.access_token);
}

export async function register(email: string, password: string): Promise<void> {
  await request("/api/v1/auth/register", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });
}

export async function listProjects(): Promise<Project[]> {
  return request<Project[]>("/api/v1/projects");
}

export async function createProject(name: string): Promise<Project> {
  return request<Project>("/api/v1/projects", {
    method: "POST",
    body: JSON.stringify({ name }),
  });
}

export async function seedSimulation(projectId: string): Promise<unknown> {
  return request(`/api/v1/projects/${projectId}/seed-simulation`, { method: "POST" });
}

export async function listTags(projectId: string): Promise<Tag[]> {
  return request<Tag[]>(`/api/v1/projects/${projectId}/tags`);
}

export async function listConnections(projectId: string): Promise<Connection[]> {
  return request<Connection[]>(`/api/v1/projects/${projectId}/connections`);
}

export async function writeTag(
  projectId: string,
  tagId: string,
  value: unknown,
): Promise<void> {
  await request(`/api/v1/projects/${projectId}/tags/${tagId}/write`, {
    method: "POST",
    body: JSON.stringify({ value }),
  });
}

export function wsUrl(projectId: string): string {
  const base = API_BASE.replace(/^http/, "ws");
  return `${base}/ws?token=${encodeURIComponent(token ?? "")}&project_id=${projectId}`;
}
