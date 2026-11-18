import { useEffect } from "react";
import { IDLE_LOCK_MS } from "./lockPolicy";

/** Verrouille après 5 minutes sans interaction (y compris app en arrière-plan). */
export function useIdleLock(active: boolean, onLock: () => void, idleMs = IDLE_LOCK_MS): void {
  useEffect(() => {
    if (!active) return;
    let last = Date.now();
    const bump = () => {
      last = Date.now();
    };
    const check = () => {
      if (Date.now() - last >= idleMs) onLock();
    };
    const onVisibility = () => {
      if (document.visibilityState === "visible") check();
    };
    const events = ["pointerdown", "keydown", "touchstart", "wheel", "input"] as const;
    events.forEach((e) => window.addEventListener(e, bump, { passive: true, capture: true }));
    document.addEventListener("visibilitychange", onVisibility);
    const id = window.setInterval(check, 10_000);
    return () => {
      events.forEach((e) => window.removeEventListener(e, bump, { capture: true }));
      document.removeEventListener("visibilitychange", onVisibility);
      window.clearInterval(id);
    };
  }, [active, onLock, idleMs]);
}
