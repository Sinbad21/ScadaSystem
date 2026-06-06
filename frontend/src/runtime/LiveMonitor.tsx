import { useEffect, useRef, useState } from "react";
import {
  type Connection,
  type Project,
  type Tag,
  listConnections,
  listTags,
  writeTag,
  wsUrl,
} from "../api/client";
import { ScadaSocket, type TagValue } from "../api/ws";

type WsStatus = "connecting" | "open" | "closed";

function formatValue(tag: Tag, v?: TagValue): string {
  if (!v || v.value === null || v.value === undefined) return "—";
  if (tag.data_type === "bool") return v.value ? "ON" : "OFF";
  if (typeof v.value === "number") {
    return v.value.toFixed(2) + (tag.unit ? ` ${tag.unit}` : "");
  }
  return String(v.value);
}

function isWritable(tag: Tag): boolean {
  return tag.data_type === "bool" && (tag.access === "readwrite" || tag.access === "write");
}

export default function LiveMonitor({
  project,
  onBack,
}: {
  project: Project;
  onBack: () => void;
}) {
  const [tags, setTags] = useState<Tag[]>([]);
  const [values, setValues] = useState<Record<string, TagValue>>({});
  const [simulated, setSimulated] = useState(false);
  const [wsStatus, setWsStatus] = useState<WsStatus>("connecting");
  const [error, setError] = useState<string | null>(null);
  const socketRef = useRef<ScadaSocket | null>(null);

  useEffect(() => {
    let cancelled = false;

    (async () => {
      try {
        const [loadedTags, conns] = await Promise.all([
          listTags(project.id),
          listConnections(project.id),
        ]);
        if (cancelled) return;
        setTags(loadedTags);
        setSimulated(conns.some((c: Connection) => c.driver_type === "simulation"));

        const socket = new ScadaSocket(
          wsUrl(project.id),
          loadedTags.map((t) => t.id),
          {
            onValue: (tagId, value) =>
              setValues((prev) => ({ ...prev, [tagId]: value })),
            onStatusChange: setWsStatus,
          },
        );
        socketRef.current = socket;
        socket.connect();
      } catch (e: unknown) {
        if (!cancelled) setError(e instanceof Error ? e.message : String(e));
      }
    })();

    return () => {
      cancelled = true;
      socketRef.current?.close();
      socketRef.current = null;
    };
  }, [project.id]);

  async function toggle(tag: Tag) {
    const current = values[tag.id]?.value === true;
    try {
      await writeTag(project.id, tag.id, !current);
      setError(null);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }

  const statusColor =
    wsStatus === "open" ? "#22c55e" : wsStatus === "connecting" ? "#eab308" : "#ef4444";

  return (
    <div>
      <div className="monitor-head">
        <button className="link" onClick={onBack}>
          ← progetti
        </button>
        <h2>{project.name}</h2>
        {simulated && <span className="sim-badge">SIMULAZIONE</span>}
        <span className="ws-status">
          <span style={{ background: statusColor }} className="dot" /> {wsStatus}
        </span>
      </div>

      {error && <p className="error">{error}</p>}

      {tags.length === 0 ? (
        <p className="muted">
          Nessun tag in questo progetto. Torna indietro e avvia la demo di simulazione.
        </p>
      ) : (
        <table className="tags">
          <thead>
            <tr>
              <th>Tag</th>
              <th>Valore</th>
              <th>Qualità</th>
              <th>Comando</th>
            </tr>
          </thead>
          <tbody>
            {tags.map((tag) => {
              const v = values[tag.id];
              const good = !v || v.quality === "good";
              return (
                <tr key={tag.id}>
                  <td>
                    <strong>{tag.name}</strong>
                    {tag.description && <div className="muted small">{tag.description}</div>}
                  </td>
                  <td className="value">{formatValue(tag, v)}</td>
                  <td>
                    <span
                      className="dot"
                      style={{ background: good ? "#22c55e" : "#ef4444" }}
                    />
                    {v ? v.quality : "—"}
                  </td>
                  <td>
                    {isWritable(tag) && (
                      <button className="toggle" onClick={() => toggle(tag)}>
                        {values[tag.id]?.value === true ? "Spegni" : "Accendi"}
                      </button>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      )}
      <p className="muted small">
        Valori reali dal runtime via WebSocket. Accendi <code>pompa_carico</code> e
        guarda <code>livello_vasca</code> e <code>temp_motore</code> salire (anello chiuso).
      </p>
    </div>
  );
}
