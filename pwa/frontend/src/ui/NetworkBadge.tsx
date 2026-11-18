import { useOnline } from "../lib/useOnline";

export function NetworkBadge() {
  const online = useOnline();
  return (
    <span className={`badge ${online ? "online" : "offline"}`} role="status" aria-live="polite">
      <span className="dot" aria-hidden="true" />
      {online ? "En ligne" : "Hors ligne"}
    </span>
  );
}
