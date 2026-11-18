import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { BrowserRouter, Link, Route, Routes, useLocation, useNavigate } from "react-router";
import { useLiveQuery } from "dexie-react-hooks";
import { AgentContext } from "./auth/AgentContext";
import { unlockAvailability } from "./auth/lockPolicy";
import { clearExternalPicker, consumeResume } from "./lib/resume";
import { checkOnlineIfDue } from "./auth/tokens";
import { useIdleLock } from "./auth/useIdleLock";
import { getCurrentSession } from "./auth/session";
import { db } from "./db/db";
import type { AgentSession } from "./db/types";
import { HomeScreen } from "./ui/HomeScreen";
import { LockScreen } from "./ui/LockScreen";
import { LoginScreen } from "./ui/LoginScreen";
import { NewReportScreen } from "./ui/NewReportScreen";
import { ReportDetailScreen } from "./ui/ReportDetailScreen";
import { ReportsScreen } from "./ui/ReportsScreen";
import { NetworkBadge } from "./ui/NetworkBadge";
import { OfflineBanner } from "./ui/OfflineBanner";
import { UpdateBanner } from "./ui/UpdateBanner";

const TITLES: Record<string, string> = {
  "/": "Laabal – Signaler",
  "/signaler": "Nouveau signalement",
  "/signalements": "Mes signalements",
};

function TopBar({ onLock }: { onLock?: () => void }) {
  const { pathname } = useLocation();
  const title = TITLES[pathname] ?? (pathname.startsWith("/signalements/") ? "Détail du signalement" : "Laabal");
  return (
    <header className="topbar">
      {pathname !== "/" && (
        <Link to="/" aria-label="Retour à l'accueil" style={{ fontSize: "1.4rem", textDecoration: "none", padding: "0 6px" }}>
          ←
        </Link>
      )}
      <h1>{title}</h1>
      <NetworkBadge />
      {onLock && (
        <button type="button" className="badge" style={{ border: 0, cursor: "pointer" }} onClick={onLock} aria-label="Verrouiller">
          🔒
        </button>
      )}
    </header>
  );
}

interface SessionEnded {
  username?: string;
  reason?: string;
}

/**
 * Pas de session -> connexion en ligne. Session présente -> app verrouillée tant que le mot de passe
 * n'a pas été vérifié localement (au démarrage, après 5 min d'inactivité, ou sur demande).
 * Le verrou est un calque opaque : un formulaire en cours n'est pas perdu.
 */
function AuthGate({ children }: { children: ReactNode }) {
  const session = useLiveQuery(getCurrentSession, [], null as AgentSession | undefined | null);
  const ended = useLiveQuery(() => db.meta.get("sessionEnded"), [])?.value as SessionEnded | undefined;
  const [unlockedFor, setUnlockedFor] = useState<string | null>(null);
  const unlocked = !!session && unlockedFor === session.agentId;
  const lock = useCallback(() => setUnlockedFor(null), []);
  useIdleLock(unlocked, lock);

  useEffect(() => {
    if (unlocked) void checkOnlineIfDue();
  }, [unlocked]);

  // Redémarrage forcé par Android pendant le choix d'une photo (< 3 min) : retour direct au
  // signalement en cours, sans mot de passe. Une réouverture normale reste verrouillée.
  const navigate = useNavigate();
  const resumeChecked = useRef(false);
  useEffect(() => {
    if (resumeChecked.current || session === null) return; // null = chargement
    resumeChecked.current = true;
    if (!session) {
      clearExternalPicker();
      return;
    }
    if (consumeResume(session.agentId) && unlockAvailability(session, Date.now()).ok) {
      setUnlockedFor(session.agentId);
      navigate("/signaler", { replace: true, state: { resumed: true } });
    }
  }, [session, navigate]);

  const agent = useMemo(
    () => (session ? { agentId: session.agentId, displayName: session.displayName, deviceId: session.deviceId } : null),
    [session?.agentId, session?.displayName, session?.deviceId], // eslint-disable-line react-hooks/exhaustive-deps
  );

  if (session === null) {
    return <main className="center muted">Chargement…</main>;
  }
  if (!session || !agent) {
    return (
      <div className="app">
        <TopBar />
        <OfflineBanner />
        <LoginScreen presetUsername={ended?.username} reason={ended?.reason} onSuccess={(s) => setUnlockedFor(s.agentId)} />
      </div>
    );
  }
  return (
    <AgentContext.Provider value={agent}>
      <div className="app" inert={!unlocked}>
        <TopBar onLock={lock} />
        <OfflineBanner />
        {children}
      </div>
      {!unlocked && (
        <div className="overlay" role="dialog" aria-modal="true" aria-label="Déverrouillage">
          <div className="app">
            <header className="topbar">
              <h1>Laabal – Signaler</h1>
              <NetworkBadge />
            </header>
            <OfflineBanner />
            <LockScreen session={session} onUnlock={(s) => setUnlockedFor(s.agentId)} />
          </div>
        </div>
      )}
    </AgentContext.Provider>
  );
}

export function App() {
  return (
    <BrowserRouter>
      <UpdateBanner />
      <AuthGate>
        <Routes>
          <Route path="/" element={<HomeScreen />} />
          <Route path="/signaler" element={<NewReportScreen />} />
          <Route path="/signalements" element={<ReportsScreen />} />
          <Route path="/signalements/:id" element={<ReportDetailScreen />} />
          <Route path="*" element={<HomeScreen />} />
        </Routes>
      </AuthGate>
    </BrowserRouter>
  );
}
