import type { Category, PositionStatus, Report, ServerStatus, VolumeEstimate } from "../db/types";

export const CATEGORY_LABELS: Record<Category, string> = {
  depotoir_sauvage: "Dépotoir sauvage",
  bac_plein: "Bac plein",
  caniveau_bouche: "Caniveau bouché",
  autre: "Autre",
};

export const VOLUME_LABELS: Record<VolumeEstimate, string> = {
  faible: "Faible",
  moyen: "Moyen",
  important: "Important",
};

export const POSITION_STATUS_LABELS: Record<PositionStatus, string> = {
  ok: "Position précise",
  imprecise: "Position imprécise",
  a_corriger: "Position à corriger",
};

export const SERVER_STATUS_LABELS: Record<ServerStatus, string> = {
  recu: "Reçu par Laabal",
  a_verifier: "À vérifier",
  confirme: "Confirmé",
  fusionne: "Fusionné avec un autre",
  rejete: "Rejeté",
};

export type DisplayState = "offline" | "pending" | "syncing" | "synced" | "error" | "to_fix" | "waiting_agent";

export const DISPLAY_STATE_LABELS: Record<DisplayState, string> = {
  offline: "Hors ligne – en attente du réseau",
  pending: "En attente d'envoi",
  syncing: "Envoi en cours…",
  synced: "Synchronisé",
  error: "Échec – nouvel essai prévu",
  to_fix: "À corriger",
  waiting_agent: "En attente de reconnexion de l'agent",
};

export function displayState(r: Report, online: boolean, hasTokens = true): DisplayState {
  switch (r.syncState) {
    case "synced":
      return "synced";
    case "syncing":
      return "syncing";
    case "to_fix":
      return "to_fix";
    case "error":
      return online ? "error" : "offline";
    case "pending":
      if (!online) return "offline";
      return hasTokens ? "pending" : "waiting_agent";
  }
}

export function formatDateTime(ms: number): string {
  return new Date(ms).toLocaleString("fr-FR", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function formatTime(ms: number): string {
  return new Date(ms).toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit", second: "2-digit" });
}
