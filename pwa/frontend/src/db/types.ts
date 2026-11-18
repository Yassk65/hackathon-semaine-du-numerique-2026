export type SyncState = "pending" | "syncing" | "synced" | "error" | "to_fix";

export type Role = "agent" | "validator" | "admin";

/** Session de l'agent courant (clé "current" dans la table `session`). */
export interface AgentSession {
  key: "current";
  agentId: string;
  displayName: string;
  username: string;
  role: Role;
  deviceId: string;
  accessToken: string;
  accessExpiresAt: number;
  refreshToken: string;
  refreshExpiresAt: number;
  // Vérificateur local PBKDF2, jamais le mot de passe.
  pwSalt: string;
  pwHash: string;
  pwIterations: number;
  failedAttempts: number;
  lockedUntil: number | null;
  lastOnlineCheckAt: number;
}

/**
 * Jetons conservés pour un agent qui n'est plus l'agent courant de l'appareil
 * (clé "agent:<agentId>"). Permet d'envoyer ses rapports en attente avec SES jetons.
 */
export interface AgentTokens {
  key: `agent:${string}`;
  agentId: string;
  displayName: string;
  accessToken: string;
  accessExpiresAt: number;
  refreshToken: string;
  refreshExpiresAt: number;
}

export type SessionRow = AgentSession | AgentTokens;

export type Category = "depotoir_sauvage" | "bac_plein" | "caniveau_bouche" | "autre";
export type VolumeEstimate = "faible" | "moyen" | "important";
export type PositionSource = "gps" | "manual" | "none";
export type PositionStatus = "ok" | "imprecise" | "a_corriger";
export type ServerStatus = "recu" | "a_verifier" | "confirme" | "fusionne" | "rejete";

export interface Report {
  id: string; // UUID v4 client = clé d'idempotence
  schemaVersion: 1;
  agentId: string;
  agentName: string;
  deviceId: string;
  createdAt: number; // ms, horloge appareil
  category: Category;
  volumeEstimate: VolumeEstimate;
  note?: string;
  lat: number | null;
  lon: number | null;
  accuracyM: number | null;
  positionTimestamp: number | null;
  positionSource: PositionSource;
  positionStatus: PositionStatus; // ok <= 30 m
  photoId: string | null;
  photoSha256: string | null;
  syncState: SyncState;
  reportSent: boolean;
  photoSent: boolean;
  attempts: number;
  lastError?: string;
  nextRetryAt?: number;
  syncedAt?: number;
  serverStatus?: ServerStatus;
  serverFlags?: string[];
}

export interface BlurStats {
  detector: "mediapipe" | "none";
  autoFailed: boolean;
  faces: number;
  persons: number;
  vehicles: number;
  /** Plaques repérées par analyse d'image (ajout postérieur au modèle initial, facultatif). */
  plates?: number;
  manualMasks: number;
}

export interface Photo {
  id: string;
  reportId: string;
  blob: Blob; // JPEG flouté, sans EXIF, 1280 px max
  mime: "image/jpeg";
  width: number;
  height: number;
  sizeBytes: number;
  sha256: string;
  blur: BlurStats;
  createdAt: number;
}

export interface SyncLogEntry {
  id?: number;
  reportId: string;
  at: number;
  step: "report" | "photo" | "status" | "auth";
  ok: boolean;
  httpStatus?: number;
  message?: string;
}

export interface MetaRow {
  key: string;
  value: unknown;
}
