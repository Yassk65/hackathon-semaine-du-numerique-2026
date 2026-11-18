/// <reference lib="webworker" />
import { clientsClaim } from "workbox-core";
import { cleanupOutdatedCaches, createHandlerBoundToURL, precacheAndRoute } from "workbox-precaching";
import { NavigationRoute, registerRoute } from "workbox-routing";
import { BG_SYNC_TAG, runSync } from "./sync/engine";

declare let self: ServiceWorkerGlobalScope;

// App shell + modèles MediaPipe + WASM (liste injectée au build par vite-plugin-pwa).
precacheAndRoute(self.__WB_MANIFEST);
cleanupOutdatedCaches();

// Navigation hors ligne : toutes les routes de l'app servent index.html (sauf l'API).
registerRoute(new NavigationRoute(createHandlerBoundToURL("index.html"), { denylist: [/^\/api\//] }));

// Mise à jour contrôlée : la page demande l'activation quand l'agent accepte.
// La base IndexedDB n'est jamais touchée ici (migrations Dexie par version(n) côté page).
self.addEventListener("message", (event) => {
  if (event.data?.type === "SKIP_WAITING") void self.skipWaiting();
});
// Prend le contrôle de la page dès la première installation (hors ligne dès la 1re visite).
clientsClaim();

// Bonus Background Sync (Chrome Android) : envoie la file même si l'app est fermée.
// Même moteur et même verrou (Web Locks) que la page : pas de double envoi.
interface SyncEvent extends ExtendableEvent {
  readonly tag: string;
}
self.addEventListener("sync", ((event: SyncEvent) => {
  if (event.tag !== BG_SYNC_TAG) return;
  event.waitUntil(
    runSync().then((s) => {
      // Rejeter demande au navigateur de réessayer plus tard (avec son propre backoff).
      if (s.offline || s.errors > 0) throw new Error("synchro incomplète");
    }),
  );
}) as EventListener);
