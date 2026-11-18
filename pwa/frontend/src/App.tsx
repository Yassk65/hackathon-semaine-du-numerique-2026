import { BrowserRouter, Link, Route, Routes, useLocation } from "react-router";
import { AgentContext } from "./auth/AgentContext";
import { HomeScreen } from "./ui/HomeScreen";
import { NewReportScreen } from "./ui/NewReportScreen";
import { ReportsScreen } from "./ui/ReportsScreen";
import { NetworkBadge } from "./ui/NetworkBadge";

const TITLES: Record<string, string> = {
  "/": "Laabal – Signaler",
  "/signaler": "Nouveau signalement",
  "/signalements": "Mes signalements",
};

function TopBar() {
  const { pathname } = useLocation();
  const title = TITLES[pathname] ?? (pathname.startsWith("/signalements/") ? "Détail" : "Laabal");
  return (
    <header className="topbar">
      {pathname !== "/" && (
        <Link to="/" aria-label="Retour à l'accueil" style={{ fontSize: "1.4rem", textDecoration: "none" }}>
          ←
        </Link>
      )}
      <h1>{title}</h1>
      <NetworkBadge />
    </header>
  );
}

// Phase 1 : identité de développement, remplacée par la session authentifiée en phase 3.
const DEV_AGENT = { agentId: "dev-agent", displayName: "Agent (dev)", deviceId: "dev-device" };

export function App() {
  return (
    <BrowserRouter>
      <AgentContext.Provider value={DEV_AGENT}>
        <div className="app">
          <TopBar />
          <Routes>
            <Route path="/" element={<HomeScreen />} />
            <Route path="/signaler" element={<NewReportScreen />} />
            <Route path="/signalements" element={<ReportsScreen />} />
            <Route path="*" element={<HomeScreen />} />
          </Routes>
        </div>
      </AgentContext.Provider>
    </BrowserRouter>
  );
}
