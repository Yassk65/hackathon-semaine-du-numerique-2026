/// <reference types="vite/client" />

declare const __APP_BUILD__: string;

interface ImportMetaEnv {
  /** Origine de l'API si elle n'est pas servie sur la même origine (par défaut : /api relatif). */
  readonly VITE_API_BASE?: string;
}
