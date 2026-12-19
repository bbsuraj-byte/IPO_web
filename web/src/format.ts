const isNum = (v: unknown): v is number => typeof v === "number" && Number.isFinite(v);

export const dash = "–";

/** +12.3% */
export const signedPct = (v: number | null | undefined, digits = 1) =>
  isNum(v) ? `${v > 0 ? "+" : ""}${v.toFixed(digits)}%` : dash;

/** 12.3% */
export const pct = (v: number | null | undefined, digits = 1) => (isNum(v) ? `${v.toFixed(digits)}%` : dash);

/** 2.35× */
export const times = (v: number | null | undefined, digits = 2) => (isNum(v) ? `${v.toFixed(digits)}×` : dash);

/** ₹1,234 cr (₹12.3 cr below 100) */
export const crore = (v: number | null | undefined) =>
  isNum(v) ? `₹${Math.abs(v) >= 100 ? fmtNum(v, 0) : fmtNum(v, 1)} cr` : dash;

/** Indian digit grouping: 12,34,567.89 */
export const fmtNum = (v: number | null | undefined, digits = 2) =>
  isNum(v) ? v.toLocaleString("en-IN", { minimumFractionDigits: digits, maximumFractionDigits: digits }) : dash;

export const rupees = (v: number | null | undefined, digits = 0) => (isNum(v) ? `₹${fmtNum(v, digits)}` : dash);

/** "2026-12-18T15:45:00" -> "18 Dec 15:45" ; "2026-12-18" -> "18 Dec 2026" */
export const when = (s: string | null | undefined) => {
  if (!s) return dash;
  const d = new Date(s.length === 10 ? `${s}T00:00:00` : s);
  if (Number.isNaN(d.getTime())) return s;
  const day = d.toLocaleDateString("en-IN", { day: "2-digit", month: "short" });
  return s.length === 10
    ? `${day} ${d.getFullYear()}`
    : `${day} ${d.toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit", hour12: false })}`;
};

/** "2026-12-16" -> "16 Dec" */
export const shortDate = (s: string | null | undefined) => {
  if (!s) return "?";
  const d = new Date(`${s.slice(0, 10)}T00:00:00`);
  return Number.isNaN(d.getTime()) ? s : d.toLocaleDateString("en-IN", { day: "2-digit", month: "short" });
};

export const shortName = (s: string) => s.replace(/ Limited$/i, "").replace(/ Ltd\.?$/i, "");
