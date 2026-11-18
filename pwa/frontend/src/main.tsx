import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App";
import { resetInterruptedSyncs } from "./db/reports";
import { getDeviceId } from "./db/meta";
import { requestPersistenceOnce } from "./db/persist";
import { startSyncTriggers } from "./sync/triggers";
import { startOfflineAssets } from "./offline/assets";
import "./styles.css";

async function boot() {
  // Avant tout : un envoi interrompu (app fermée pendant `syncing`) repasse en attente.
  await resetInterruptedSyncs();
  await getDeviceId();
  void requestPersistenceOnce();

  createRoot(document.getElementById("root")!).render(
    <StrictMode>
      <App />
    </StrictMode>,
  );

  // Synchro à l'ouverture, au retour du réseau, au retour au premier plan, etc.
  // Elle tourne même app verrouillée : les rapports partent dès que possible.
  startSyncTriggers();

  // Fichiers du floutage (~20 Mo) : téléchargement en arrière-plan avec progression et reprise.
  startOfflineAssets();
}

void boot();
