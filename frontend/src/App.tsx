import { useEffect, useState } from "react";
import {
  API_BASE,
  type HealthStatus,
  type Project,
  createProject,
  fetchHealth,
  getToken,
  listProjects,
  login,
  register,
  seedSimulation,
  setToken,
} from "./api/client";
import LiveMonitor from "./runtime/LiveMonitor";

const DEMO_NAME = "Demo depurazione";

function HealthLine() {
  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [down, setDown] = useState(false);
  useEffect(() => {
    const run = () =>
      fetchHealth()
        .then((h) => {
          setHealth(h);
          setDown(false);
        })
        .catch(() => setDown(true));
    run();
    const id = setInterval(run, 5000);
    return () => clearInterval(id);
  }, []);
  if (down) return <span className="error small">backend non raggiungibile ({API_BASE})</span>;
  if (!health) return <span className="muted small">…</span>;
  return (
    <span className="muted small">
      backend {health.status} · db {health.components.database} · redis{" "}
      {health.components.redis}
    </span>
  );
}

function LoginView({ onAuthed }: { onAuthed: () => void }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(mode: "login" | "register") {
    setBusy(true);
    setErr(null);
    try {
      if (mode === "register") await register(email, password);
      await login(email, password);
      onAuthed();
    } catch (e: unknown) {
      setErr(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card">
      <h2>Accedi</h2>
      <div className="form">
        <input
          type="email"
          placeholder="email"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
        />
        <input
          type="password"
          placeholder="password (min 8 caratteri)"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
        />
        <div className="row">
          <button disabled={busy} onClick={() => submit("login")}>
            Accedi
          </button>
          <button disabled={busy} className="secondary" onClick={() => submit("register")}>
            Registrati
          </button>
        </div>
        {err && <p className="error">{err}</p>}
        <p className="muted small">
          Il primo utente registrato diventa amministratore della piattaforma.
        </p>
      </div>
    </section>
  );
}

function ProjectsView({
  onOpen,
  onLogout,
}: {
  onOpen: (p: Project) => void;
  onLogout: () => void;
}) {
  const [projects, setProjects] = useState<Project[] | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function refresh() {
    try {
      setProjects(await listProjects());
    } catch (e: unknown) {
      setErr(e instanceof Error ? e.message : String(e));
    }
  }
  useEffect(() => {
    void refresh();
  }, []);

  async function startDemo() {
    setBusy(true);
    setErr(null);
    try {
      const existing = await listProjects();
      const project =
        existing.find((p) => p.name === DEMO_NAME) ?? (await createProject(DEMO_NAME));
      await seedSimulation(project.id);
      onOpen(project);
    } catch (e: unknown) {
      setErr(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card">
      <div className="row between">
        <h2>Progetti</h2>
        <button className="link" onClick={onLogout}>
          esci
        </button>
      </div>
      <button disabled={busy} onClick={startDemo}>
        ▶ Avvia demo simulazione
      </button>
      {err && <p className="error">{err}</p>}
      {projects && projects.length > 0 && (
        <ul className="projects">
          {projects.map((p) => (
            <li key={p.id}>
              <span>{p.name}</span>
              <button className="secondary" onClick={() => onOpen(p)}>
                Apri
              </button>
            </li>
          ))}
        </ul>
      )}
      {projects && projects.length === 0 && (
        <p className="muted small">Nessun progetto: avvia la demo per crearne uno.</p>
      )}
    </section>
  );
}

export default function App() {
  const [authed, setAuthed] = useState<boolean>(Boolean(getToken()));
  const [project, setProject] = useState<Project | null>(null);

  function logout() {
    setToken(null);
    setProject(null);
    setAuthed(false);
  }

  return (
    <main className="app">
      <header>
        <h1>SCADA Platform</h1>
        <span className="badge">Fase 2 · runtime + simulazione</span>
        <span className="spacer" />
        <HealthLine />
      </header>

      {!authed && <LoginView onAuthed={() => setAuthed(true)} />}
      {authed && !project && (
        <ProjectsView onOpen={setProject} onLogout={logout} />
      )}
      {authed && project && (
        <section className="card">
          <LiveMonitor project={project} onBack={() => setProject(null)} />
        </section>
      )}

      <footer>
        <p className="muted small">
          docs: <a href={`${API_BASE}/docs`} target="_blank" rel="noreferrer">{API_BASE}/docs</a>
        </p>
      </footer>
    </main>
  );
}
