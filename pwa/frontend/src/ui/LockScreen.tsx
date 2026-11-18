import { useEffect, useState, type FormEvent } from "react";
import { unlockAvailability, FAILS_BEFORE_LOCK, FAILS_BEFORE_RELOGIN } from "../auth/lockPolicy";
import { unlockOffline } from "../auth/session";
import type { AgentSession } from "../db/types";
import { LoginScreen } from "./LoginScreen";

interface Props {
  session: AgentSession;
  onUnlock: (s: AgentSession) => void;
}

function useNow(intervalMs = 1000): number {
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), intervalMs);
    return () => clearInterval(id);
  }, [intervalMs]);
  return now;
}

function formatWait(ms: number): string {
  const s = Math.ceil(ms / 1000);
  return s >= 60 ? `${Math.floor(s / 60)} min ${String(s % 60).padStart(2, "0")} s` : `${s} s`;
}

export function LockScreen({ session, onUnlock }: Props) {
  const now = useNow();
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [switchAgent, setSwitchAgent] = useState(false);

  const avail = unlockAvailability(session, now);

  if (switchAgent) {
    return <LoginScreen title="Changer d'agent" onSuccess={onUnlock} onCancel={() => setSwitchAgent(false)} />;
  }
  if (!avail.ok && avail.reason !== "locked") {
    // Plus 10 échecs ou plus de 14 jours sans connexion : reconnexion en ligne obligatoire.
    return <LoginScreen title="Reconnexion en ligne requise" presetUsername={session.username} reason={avail.reason} onSuccess={onUnlock} />;
  }

  const lockedMs = !avail.ok && avail.reason === "locked" ? avail.until - now : 0;
  const locked = lockedMs > 0;

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (busy || locked || !password) return;
    setBusy(true);
    setMessage(null);
    try {
      const r = await unlockOffline(password);
      if (r.ok) {
        setPassword("");
        onUnlock(r.session);
        return;
      }
      if (r.reason === "wrong_password") {
        const left = FAILS_BEFORE_LOCK - r.failedAttempts;
        setMessage(
          left > 0
            ? `Mot de passe incorrect. ${left} essai${left > 1 ? "s" : ""} avant verrouillage.`
            : `Mot de passe incorrect. Écran verrouillé (${FAILS_BEFORE_RELOGIN - r.failedAttempts} essai(s) avant reconnexion en ligne obligatoire).`,
        );
      }
      setPassword("");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main>
      <h2 style={{ margin: 0 }}>Application verrouillée</h2>
      <p style={{ margin: 0 }}>
        Agent : <strong>{session.displayName}</strong> <span className="muted">({session.username})</span>
      </p>
      <p className="muted" style={{ margin: 0 }}>
        Le déverrouillage fonctionne sans réseau.
      </p>
      <form onSubmit={submit} style={{ display: "flex", flexDirection: "column", gap: 14 }}>
        <label className="field">
          Mot de passe
          <input
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            disabled={locked || busy}
            autoFocus
          />
        </label>
        {locked && (
          <p className="card error-text" role="alert" aria-live="assertive">
            Trop d'essais incorrects. Réessayez dans {formatWait(lockedMs)}.
          </p>
        )}
        {!locked && message && (
          <p className="error-text" role="alert">
            {message}
          </p>
        )}
        <button className="btn big" type="submit" disabled={locked || busy || !password}>
          {busy ? "Vérification…" : "Déverrouiller"}
        </button>
      </form>
      <button type="button" className="btn ghost small" onClick={() => setSwitchAgent(true)}>
        Changer d'agent (réseau requis)
      </button>
    </main>
  );
}
