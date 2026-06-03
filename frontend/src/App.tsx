import { useEffect, useState } from "react";
import { API_BASE, fetchHealth, type HealthStatus } from "./api/client";

type Probe =
  | { state: "loading" }
  | { state: "ok"; health: HealthStatus }
  | { state: "error"; message: string };

function Dot({ up }: { up: boolean }) {
  return (
    <span
      style={{
        display: "inline-block",
        width: 10,
        height: 10,
        borderRadius: "50%",
        marginRight: 8,
        background: up ? "#22c55e" : "#ef4444",
      }}
    />
  );
}

export default function App() {
  const [probe, setProbe] = useState<Probe>({ state: "loading" });

  useEffect(() => {
    let cancelled = false;
    const run = () =>
      fetchHealth()
        .then((health) => !cancelled && setProbe({ state: "ok", health }))
        .catch(
          (err: unknown) =>
            !cancelled &&
            setProbe({
              state: "error",
              message: err instanceof Error ? err.message : String(err),
            }),
        );
    run();
    const id = setInterval(run, 5000);
    return () => {
      cancelled = true;
      clearInterval(id);
    };
  }, []);

  return (
    <main className="app">
      <header>
        <h1>SCADA Platform</h1>
        <span className="badge">Fase 0 — scaffolding &amp; modello dati</span>
      </header>

      <section className="card">
        <h2>Stato backend</h2>
        {/* No mockup data: this reflects a real probe of {API_BASE}/health.
            On failure we say "non raggiungibile" rather than invent a value. */}
        {probe.state === "loading" && <p>Controllo in corso…</p>}

        {probe.state === "error" && (
          <p className="error">
            Backend non raggiungibile su <code>{API_BASE}</code> — {probe.message}
          </p>
        )}

        {probe.state === "ok" && (
          <ul className="components">
            <li>
              <strong>status:</strong> {probe.health.status} (v
              {probe.health.version})
            </li>
            <li>
              <Dot up={probe.health.components.database === "up"} />
              database: {probe.health.components.database}
            </li>
            <li>
              <Dot up={probe.health.components.redis === "up"} />
              redis: {probe.health.components.redis}
            </li>
          </ul>
        )}
      </section>

      <footer>
        <p>
          API base: <code>{API_BASE}</code> · docs:{" "}
          <a href={`${API_BASE}/docs`} target="_blank" rel="noreferrer">
            {API_BASE}/docs
          </a>
        </p>
        <p className="muted">
          Editor (Konva) e runtime SCADA arrivano nelle fasi successive.
        </p>
      </footer>
    </main>
  );
}
