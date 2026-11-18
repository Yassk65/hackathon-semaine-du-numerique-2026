import { createContext, useContext } from "react";

export interface CurrentAgent {
  agentId: string;
  displayName: string;
  deviceId: string;
}

export const AgentContext = createContext<CurrentAgent | null>(null);

export function useAgent(): CurrentAgent {
  const a = useContext(AgentContext);
  if (!a) throw new Error("useAgent() hors d'une session déverrouillée");
  return a;
}
