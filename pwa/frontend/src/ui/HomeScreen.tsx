import { Link } from "react-router";
import { useLiveQuery } from "dexie-react-hooks";
import { useAgent } from "../auth/AgentContext";
import { countUnsent } from "../db/reports";
import { db } from "../db/db";
import { useOnline } from "../lib/useOnline";

export function HomeScreen() {
  const agent = useAgent();
  const online = useOnline();
  const unsent = useLiveQuery(() => countUnsent(agent.agentId), [agent.agentId]) ?? 0;
  const toFix =
    useLiveQuery(() => db.reports.where("[agentId+syncState]").equals([agent.agentId, "to_fix"]).count(), [agent.agentId]) ?? 0;

  return (
    <main>
      <p className="muted" style={{ margin: 0 }}>
        Agent : <strong>{agent.displayName}</strong>
      </p>

      <Link to="/signaler" className="btn big">
        Signaler
      </Link>

      <section className="card" aria-labelledby="queue-title">
        <h2 id="queue-title">Signalements en attente d'envoi</h2>
        <div className="row" style={{ alignItems: "center" }}>
          <div className="counter" aria-live="polite">
            {unsent}
          </div>
          <div className="muted">
            {unsent === 0
              ? "Tout est envoyé."
              : online
                ? "Envoi automatique dès que possible."
                : "Hors ligne : ils partiront au retour du réseau."}
          </div>
        </div>
        {toFix > 0 && (
          <p className="error-text" style={{ marginBottom: 0 }}>
            {toFix} signalement{toFix > 1 ? "s" : ""} à corriger
          </p>
        )}
      </section>

      <Link to="/signalements" className="btn secondary">
        Mes signalements
      </Link>
    </main>
  );
}
