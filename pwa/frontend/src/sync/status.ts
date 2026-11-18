import { agentsWithTokens, authedFetch } from "../auth/tokens";
import { db } from "../db/db";
import type { ServerStatus } from "../db/types";

const MAX_AGE_MS = 30 * 24 * 3600_000;
const CHUNK = 100;

interface StatusResponse {
  reports: { id: string; status: ServerStatus; flags: string[] }[];
}

/** Rafraîchit `serverStatus` des rapports synchronisés (30 derniers jours), par agent. */
export async function refreshServerStatuses(): Promise<number> {
  const nav = (globalThis as { navigator?: { onLine?: boolean } }).navigator;
  if (nav?.onLine === false) return 0;
  const since = Date.now() - MAX_AGE_MS;
  const synced = (await db.reports.where("syncState").equals("synced").toArray()).filter((r) => (r.syncedAt ?? 0) >= since);
  const tokens = await agentsWithTokens();
  const byAgent = new Map<string, string[]>();
  for (const r of synced) {
    if (!tokens.has(r.agentId)) continue;
    byAgent.set(r.agentId, [...(byAgent.get(r.agentId) ?? []), r.id]);
  }
  let updated = 0;
  for (const [agentId, ids] of byAgent) {
    for (let i = 0; i < ids.length; i += CHUNK) {
      const chunk = ids.slice(i, i + CHUNK);
      try {
        const res = await authedFetch(agentId, `/api/reports/status?ids=${chunk.join(",")}`);
        if (!res.ok) continue;
        const body = (await res.json()) as StatusResponse;
        await db.transaction("rw", db.reports, async () => {
          for (const s of body.reports) {
            updated += await db.reports.update(s.id, { serverStatus: s.status, serverFlags: s.flags });
          }
        });
      } catch {
        break; // réseau ou session : on réessaiera plus tard
      }
    }
  }
  return updated;
}
