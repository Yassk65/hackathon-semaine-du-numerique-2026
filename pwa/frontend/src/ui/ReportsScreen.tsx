import { Link } from "react-router";
import { useLiveQuery } from "dexie-react-hooks";
import { useAgent } from "../auth/AgentContext";
import { listReports } from "../db/reports";
import { useOnline } from "../lib/useOnline";
import { CATEGORY_LABELS, DISPLAY_STATE_LABELS, SERVER_STATUS_LABELS, displayState, formatDateTime } from "./labels";

export function ReportsScreen() {
  const agent = useAgent();
  const online = useOnline();
  const reports = useLiveQuery(() => listReports(agent.agentId), [agent.agentId]);

  if (!reports) {
    return (
      <main>
        <p className="muted">Chargement…</p>
      </main>
    );
  }

  return (
    <main>
      {reports.length === 0 ? (
        <p className="muted center">Aucun signalement pour le moment.</p>
      ) : (
        <ul className="list" aria-label="Mes signalements">
          {reports.map((r) => {
            const st = displayState(r, online);
            return (
              <li key={r.id} className="card">
                <Link to={`/signalements/${r.id}`}>
                  <div className="item-title">{CATEGORY_LABELS[r.category]}</div>
                  <div className="muted">
                    {formatDateTime(r.createdAt)}
                    {r.accuracyM != null ? ` · ±${Math.round(r.accuracyM)} m` : " · sans position"}
                    {r.photoId ? " · photo" : ""}
                  </div>
                  <div style={{ marginTop: 6, display: "flex", gap: 6, flexWrap: "wrap" }}>
                    <span className={`state ${st}`} data-testid="sync-state">
                      {DISPLAY_STATE_LABELS[st]}
                    </span>
                    {r.serverStatus && <span className="state synced">{SERVER_STATUS_LABELS[r.serverStatus]}</span>}
                  </div>
                </Link>
              </li>
            );
          })}
        </ul>
      )}
    </main>
  );
}
