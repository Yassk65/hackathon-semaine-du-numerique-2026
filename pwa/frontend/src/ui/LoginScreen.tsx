import { useState, type FormEvent } from "react";
import { loginOnline, LoginError } from "../auth/session";
import type { AgentSession } from "../db/types";
import { useOnline } from "../lib/useOnline";

const REASONS: Record<string, string> = {
  agent_desactive: "Ce compte a été désactivé par l'administration.",
  refresh_expire: "Votre session a expiré (30 jours). Reconnectez-vous.",
  refresh_revoque: "Votre session a été révoquée. Reconnectez-vous.",
  offline_expired: "Le déverrouillage hors ligne a expiré (14 jours sans connexion). Reconnectez-vous en ligne.",
  too_many_failures: "Trop d'échecs de mot de passe. Reconnectez-vous en ligne.",
};

interface Props {
  presetUsername?: string;
  reason?: string;
  title?: string;
  onSuccess: (s: AgentSession) => void;
  onCancel?: () => void;
}

export function LoginScreen({ presetUsername = "", reason, title = "Connexion agent", onSuccess, onCancel }: Props) {
  const online = useOnline();
  const [username, setUsername] = useState(presetUsername);
  const [password, setPassword] = useState("");
  const [step, setStep] = useState<"idle" | "server" | "verifier">("idle");
  const [error, setError] = useState<string | null>(null);
  const busy = step !== "idle";

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (busy || !username.trim() || !password) return;
    setError(null);
    try {
      const s = await loginOnline(username, password, { onStep: setStep });
      setPassword("");
      onSuccess(s);
    } catch (err) {
      setError(err instanceof LoginError ? err.message : `Erreur inattendue : ${(err as Error).message}`);
      setStep("idle");
    }
  }

  return (
    <main>
      <h2 style={{ margin: 0 }}>{title}</h2>
      {reason && REASONS[reason] && (
        <p className="card error-text" role="alert">
          {REASONS[reason]}
        </p>
      )}
      {!online && (
        <p className="card error-text" role="alert">
          Pas de réseau. La connexion en ligne est obligatoire la première fois ; ensuite, le déverrouillage
          fonctionne hors ligne.
        </p>
      )}
      <form onSubmit={submit} style={{ display: "flex", flexDirection: "column", gap: 14 }}>
        <label className="field">
          Identifiant
          <input
            type="text"
            autoComplete="username"
            autoCapitalize="none"
            spellCheck={false}
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            required
          />
        </label>
        <label className="field">
          Mot de passe
          <input
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            required
          />
        </label>
        {error && (
          <p className="error-text" role="alert">
            {error}
          </p>
        )}
        <button className="btn big" type="submit" disabled={busy || !online}>
          {step === "server" ? "Connexion…" : step === "verifier" ? "Préparation du mode hors ligne…" : "Se connecter"}
        </button>
        {onCancel && (
          <button type="button" className="btn ghost" onClick={onCancel} disabled={busy}>
            Annuler
          </button>
        )}
      </form>
      <p className="muted">Pas de compte ? Les comptes sont créés par l'administration Laabal.</p>
    </main>
  );
}
