/** Cache des fichiers lourds du floutage (partagé entre la page et le service worker). */
export const ASSET_CACHE = "laabal-assets-v1";
/** Chemins servis depuis ce cache par le service worker. */
export const ASSET_PATH_RE = /\/(wasm|models)\/[^/]+\.(wasm|js|tflite)$/;
