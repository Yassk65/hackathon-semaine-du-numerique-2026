/// <reference types="vite/client" />

declare const __APP_BUILD__: string;
/** Fichiers lourds du floutage (WASM + modèles), avec taille et empreinte figées au build. */
declare const __OFFLINE_ASSETS__: { path: string; bytes: number; rev: string }[];

interface ImportMetaEnv {
  /** Origine de l'API si elle n'est pas servie sur la même origine (par défaut : /api relatif). */
  readonly VITE_API_BASE?: string;
}
