import { useCallback, useState } from "react";

export type NavSide = "left" | "right";
const KEY = "ipo-intelligence.navSide";

function readSide(): NavSide {
  try {
    return localStorage.getItem(KEY) === "right" ? "right" : "left";
  } catch {
    return "left"; // storage blocked (private mode etc.)
  }
}

/** Which side the navigation is docked on. Saved in this browser, so it loads on the same side next time. */
export function useNavSide() {
  const [side, setSideState] = useState<NavSide>(readSide);
  const setSide = useCallback((s: NavSide) => {
    setSideState(s);
    try { localStorage.setItem(KEY, s); } catch { /* not saved; still applies to this visit */ }
  }, []);
  return [side, setSide] as const;
}
