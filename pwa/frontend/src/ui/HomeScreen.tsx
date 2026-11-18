import { useState } from "react";
import { Link } from "react-router";
import { useLiveQuery } from "dexie-react-hooks";
import { useAgent } from "../auth/AgentContext";
import { countUnsent } from "../db/reports";
import { db } from "../db/db";
import { useOnline } from "../lib/useOnline";
import type { SyncSummary } from "../sync/engine";
import { syncNow } from "../sync/triggers";
import { useSyncActivity } from "../sync/useSyncActivity";
import { formatTime } from "./labels";
import { OfflineReadyBadge } from "./OfflineBanner";

function summaryText(s: SyncSummary): string {
  if (s.offline) return "Réseau indisponible : les signalements restent en attente.";
  if (s.skipped) return "Un envoi est déjà en cours.";
  const parts: string[] = [];
  if (s.synced) parts.push(`${s.synced} envoyé${s.synced > 1 ? "s" : ""}`);
  if (s.errors) parts.push(`${s.errors} en échec (nouvel essai automatique)`);
  if (s.toFix) parts.push(`${s.toFix} à corriger`);
  if (s.waitingAuth) parts.push(`${s.waitingAuth} en attente de reconnexion d'un agent`);
  return parts.length ? parts.join(", ") + "." : "Rien à envoyer.";
}

export function HomeScreen() {
  const agent = useAgent();
  const online = useOnline();
  const activity = useSyncActivity();
  const [result, setResult] = useState<string | null>(null);
  const unsent = useLiveQuery(() => countUnsent(agent.agentId), [agent.agentId]) ?? 0;
  const othersUnsent = useLiveQuery(async () => (await countUnsent()) - (await countUnsent(agent.agentId)), [agent.agentId]) ?? 0;
  const toFix =
    useLiveQuery(() => db.reports.where("[agentId+syncState]").equals([agent.agentId, "to_fix"]).count(), [agent.agentId]) ?? 0;

  async function sendNow() {
    setResult(null);
    const s = await syncNow();
    setResult(summaryText(s));
  }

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
          <div className="counter" aria-live="polite" data-testid="unsent-count">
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
            {toFix} signalement{toFix > 1 ? "s" : ""} à corriger (voir Mes signalements)
          </p>
        )}
        {othersUnsent > 0 && (
          <p className="muted" style={{ marginBottom: 0 }}>
            + {othersUnsent} signalement{othersUnsent > 1 ? "s" : ""} d'un autre agent de cet appareil en attente.
          </p>
        )}
        <div style={{ marginTop: 12 }}>
          <button type="button" className="btn secondary" onClick={sendNow} disabled={activity.running || !online}>
            {activity.running ? "Envoi en cours…" : online ? "Envoyer maintenant" : "Envoyer maintenant (hors ligne)"}
          </button>
        </div>
        <p className="muted" style={{ marginBottom: 0 }} aria-live="polite">
          {result ?? (activity.lastAt ? `Dernière synchro : ${formatTime(activity.lastAt)}` : "")}
        </p>
      </section>

      <Link to="/signalements" className="btn secondary">
        Mes signalements
      </Link>

      <OfflineReadyBadge />
      <p className="muted center" style={{ fontSize: "0.8rem" }} data-testid="app-build">
        Version {__APP_BUILD__}
      </p>
    </main>
  );
}
