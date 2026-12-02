import { useSyncExternalStore } from "react";

const query = "(prefers-reduced-motion: reduce)";
const subscribe = (cb: () => void) => {
  const m = window.matchMedia(query);
  m.addEventListener("change", cb);
  return () => m.removeEventListener("change", cb);
};

/** Reduced-motion preference that is false during SSR and hydration, so server and client HTML match. */
export const useReduced = () => useSyncExternalStore(subscribe, () => window.matchMedia(query).matches, () => false);
