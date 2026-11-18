/**
 * Contrat PWA terrain ↔ API — types TypeScript (schema_version = 1).
 *
 * Source de vérité : backend/app/ingest/schema.py (+ docs/contrat/*.schema.json).
 * Copier ce fichier tel quel dans apps/terrain/src/contrat.ts.
 * Toute modification se décide à deux et se reporte dans docs/CONTRAT_PWA_API.md.
 */

export const SCHEMA_VERSION = 1 as const;

// ------------------------------------------------------------------ vocabulaire

export type Origine = "synthetique" | "estimee" | "terrain";

export type TypeDepot = "menager" | "plastiques" | "gravats" | "vegetaux" | "mixte" | "autre";

export type Volume = "sac" | "brouette" | "charrette" | "camion";

/** Statut côté serveur (circuit REÇU → À VÉRIFIER → CONFIRMÉ / FUSIONNÉ / REJETÉ). */
export type StatutServeur = "recu" | "a_verifier" | "confirme" | "fusionne" | "rejete";

/** État local affiché dans la PWA. */
export type EtatLocal =
  | "en_attente" // enregistré sur le téléphone, pas encore envoyé
  | "envoi_en_cours"
  | "envoye" // le serveur a répondu 200/201
  | "erreur" // réseau ou 5xx : sera réessayé automatiquement
  | "a_corriger"; // 422 ou 409 : l'utilisateur doit corriger, pas de nouvel essai automatique

export type Motif =
  // rejets techniques (HTTP 422, rien n'est enregistré)
  | "CHAMP_INVALIDE"
  | "GEOMETRIE_INVALIDE"
  | "VERSION_SCHEMA"
  // rejets métier (enregistrés avec statut "rejete")
  | "HORS_PERIMETRE"
  | "DATE_FUTURE"
  | "TROP_ANCIEN"
  | "TYPE_NON_AUTORISE"
  // mises à vérifier
  | "GPS_IMPRECIS"
  | "DOUBLON_PROBABLE"
  | "VITESSE_IMPOSSIBLE"
  | "INONDATION_APPAREIL"
  | "PHOTO_REPETEE"
  // idempotence (HTTP 409)
  | "CONFLIT_ID";

// ------------------------------------------------------------------ envoi

export interface Floutage {
  detection_ok: boolean;
  visages: number;
  plaques: number;
  zones_manuelles: number;
}

export interface PhotoMeta {
  /** SHA-256 hex minuscule du JPEG FLOUTÉ (exactement les octets envoyés au PUT). */
  sha256: string;
  largeur: number; // px, ≤ 4096 (cible : côté long ≤ photo_cote_max_px)
  hauteur: number;
  octets: number; // ≤ photo_octets_max
  floutage: Floutage;
}

export interface ProprietesSignalement {
  schema_version: typeof SCHEMA_VERSION;
  /** UUID v4 généré à la création (crypto.randomUUID()). Ne change JAMAIS, même en cas de renvoi. */
  id: string;
  /** ISO 8601 avec fuseau : new Date().toISOString() */
  cree_le: string;
  /** UUID v4 anonyme tiré au 1er lancement et stocké dans IndexedDB (table config). */
  appareil: string;
  equipe?: string | null; // ≤ 60 caractères
  type_depot: TypeDepot;
  volume: Volume;
  /** GeolocationPosition.coords.accuracy (m) */
  precision_m: number;
  commentaire?: string; // ≤ 500 caractères
  origine?: Origine; // "terrain" par défaut
  /** Absent si pas de photo OU si la détection a échoué (on garde le signalement sans photo). */
  photo?: PhotoMeta | null;
}

export interface SignalementFeature {
  type: "Feature";
  geometry: { type: "Point"; coordinates: [lon: number, lat: number] };
  properties: ProprietesSignalement;
}

// ------------------------------------------------------------------ réponses

export interface MotifDetail {
  code: Motif;
  message: string;
}

export interface ReponseSignalement {
  id: string;
  statut: StatutServeur;
  recu_le: string;
  motifs: MotifDetail[];
  /** true : la photo est déclarée mais pas encore reçue → faire le PUT photo. */
  photo_attendue: boolean;
  /** true : renvoi d'un signalement déjà reçu (normal après une coupure). */
  deja_recu: boolean;
}

export interface ReponseErreur {
  code: Motif;
  message: string;
  erreurs: { champ: string; message: string }[];
}

export interface ResultatLot {
  index: number;
  id: string | null;
  http: number;
  resultat: ReponseSignalement | ReponseErreur;
}

export interface ReponseLot {
  resultats: ResultatLot[];
}

export interface ConfigTerrain {
  schema_version: number;
  version_parametres: number;
  bbox: [ouest: number, sud: number, est: number, nord: number];
  types_autorises: TypeDepot[];
  volumes: Record<Volume, number>; // m³ estimés par pictogramme
  precision_gps_max_m: number;
  photo_octets_max: number;
  photo_cote_max_px: number;
}

// ------------------------------------------------------------------ stockage local (Dexie)

/** Table `signalements` — clé primaire `id`. */
export interface SignalementLocal {
  id: string;
  feature: SignalementFeature;
  etat_local: EtatLocal;
  tentatives: number;
  prochain_essai: number; // epoch ms (backoff)
  derniere_erreur?: string;
  statut_serveur?: StatutServeur;
  motifs?: MotifDetail[];
  photo_etat: "aucune" | "a_envoyer" | "envoyee" | "erreur";
  maj_le: number; // epoch ms
}

/** Table `photos` — clé primaire `id` (= id du signalement). UNIQUEMENT le JPEG flouté. */
export interface PhotoLocale {
  id: string;
  jpeg: Blob; // type "image/jpeg", réencodé depuis un canvas (sans EXIF)
  sha256: string;
}

/** Table `config` — clé primaire `cle`. Clés : "appareil", "equipe", "config_terrain". */
export interface ConfigLocale {
  cle: string;
  valeur: unknown;
}
