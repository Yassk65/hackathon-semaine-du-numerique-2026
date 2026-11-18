import { useSyncExternalStore } from "react";
import { getOfflineState, subscribeOffline, type OfflineState } from "./assets";

export function useOfflineState(): OfflineState {
  return useSyncExternalStore(subscribeOffline, getOfflineState, getOfflineState);
}
