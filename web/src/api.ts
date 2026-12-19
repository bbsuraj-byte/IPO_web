import { useQuery } from "@tanstack/react-query";

/* eslint-disable @typescript-eslint/no-explicit-any */
export type Json = any;

export async function api<T = Json>(path: string, init?: RequestInit): Promise<T> {
  const r = await fetch(path, {
    ...init,
    headers: { "Content-Type": "application/json", ...(init?.headers || {}) },
  });
  if (!r.ok) {
    let msg = `${r.status} ${r.statusText}`;
    try {
      const b = await r.json();
      if (b?.detail) msg = typeof b.detail === "string" ? b.detail : JSON.stringify(b.detail);
    } catch {
      /* not JSON */
    }
    throw new Error(msg);
  }
  return r.json();
}

/** GET with caching; `enabled=false` until the tab is opened. */
export function useApi<T = Json>(path: string | null, enabled = true) {
  return useQuery<T>({
    queryKey: [path],
    queryFn: () => api<T>(path as string),
    enabled: enabled && !!path,
  });
}

/* ------------------------------------------------------------------ shapes used by the IPOs page */
export interface IpoRow {
  ipo_id: number;
  company_name: string;
  symbol: string | null;
  status: string | null;
  open_date: string | null;
  close_date: string | null;
  listing_date: string | null;
  price_band_low: number | null;
  price_band_high: number | null;
  issue_size_cr: number | null;
  normalized_score: number | null;
  available_weight: number | null;
  band: string | null;
  stars: number;
  flags: number;
  gain: number | null;
  nse_url: string | null;
}

export interface Expected {
  estimate: number;
  low: number;
  high: number;
  formula: number | null;
  similar_median: number | null;
  p_profit: number;
  method: string;
  final: boolean;
  n_train: number;
  actual: number | null;
  inside: boolean | null;
  odds: string;
  in10: string;
}

export interface SimilarSummary {
  n: number;
  in_profit: number;
  avg: number;
  median: number;
  low: number;
  high: number;
  mean_distance: number;
  match: string;
  final?: boolean;
}
