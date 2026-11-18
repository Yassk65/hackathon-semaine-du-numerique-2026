import { useSyncExternalStore } from "react";
import { getSyncActivity, subscribeSyncActivity, type SyncActivity } from "./engine";

export function useSyncActivity(): SyncActivity {
  return useSyncExternalStore(subscribeSyncActivity, getSyncActivity, getSyncActivity);
}
