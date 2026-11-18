import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App";
import { resetInterruptedSyncs } from "./db/reports";
import { getDeviceId, requestPersistenceOnce } from "./db/meta";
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
}

void boot();
