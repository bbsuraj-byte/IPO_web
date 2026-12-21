import { useState, type ReactNode } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { Alert, Autocomplete, Box, TextField, type TextFieldProps } from "@mui/material";
import { useApi } from "../../api";

export interface IpoOption {
  ipo_id: number;
  label: string;
}

export const OPTIONS_PATH = "/api/data-entry/ipo-options";

export function useIpoOptions() {
  return useApi<IpoOption[]>(OPTIONS_PATH);
}

/** Searchable IPO picker (newest first, as in the Streamlit selectbox). */
export function IpoPicker({ options, value, onChange }: {
  options: IpoOption[];
  value: number | null;
  onChange: (id: number | null) => void;
}) {
  const sel = options.find((o) => o.ipo_id === value) ?? null;
  return (
    <Autocomplete options={options} value={sel} onChange={(_e, o) => onChange(o?.ipo_id ?? null)}
      isOptionEqualToValue={(a, b) => a.ipo_id === b.ipo_id} getOptionKey={(o) => o.ipo_id}
      renderInput={(p) => <TextField {...p} label="IPO" size="small" />} sx={{ maxWidth: 640, mb: 2 }} />
  );
}

/** "" -> null, otherwise a number (NaN -> null). */
export const toNum = (s: string): number | null => {
  if (s.trim() === "") return null;
  const n = Number(s);
  return Number.isFinite(n) ? n : null;
};

export const today = () => {
  const d = new Date();
  const p = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
};

export const nowHM = () => {
  const d = new Date();
  return `${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
};

/** Number field kept as a string while typing; min 0 like the Streamlit inputs. */
export function NumField({ label, value, onChange, step = "any", min = 0, ...rest }: {
  label: string;
  value: string;
  onChange: (v: string) => void;
  step?: string;
  min?: number | null;
} & Omit<TextFieldProps, "onChange" | "value" | "label">) {
  return (
    <TextField label={label} type="number" size="small" value={value} onChange={(e) => onChange(e.target.value)}
      slotProps={{ htmlInput: { step, ...(min != null ? { min } : {}) } }} {...rest} />
  );
}

export function DateField({ label, value, onChange }: { label: string; value: string; onChange: (v: string) => void }) {
  return (
    <TextField label={label} type="date" size="small" value={value} onChange={(e) => onChange(e.target.value)}
      slotProps={{ inputLabel: { shrink: true } }} />
  );
}

/** Responsive row of form fields. */
export function FieldRow({ children, min = 180 }: { children: ReactNode; min?: number }) {
  return (
    <Box sx={{ display: "grid", gap: 1.5, gridTemplateColumns: `repeat(auto-fill, minmax(${min}px, 1fr))`, mb: 1.5 }}>
      {children}
    </Box>
  );
}

type Status = { kind: "success" | "error"; text: string } | null;

/** Runs a save, shows the server's message (or error), then refreshes every cached query. */
export function useSave() {
  const qc = useQueryClient();
  const [status, setStatus] = useState<Status>(null);
  const [busy, setBusy] = useState(false);
  const run = async (fn: () => Promise<{ message?: string } | void>, fallback = "Saved.") => {
    setBusy(true);
    setStatus(null);
    try {
      const r = await fn();
      setStatus({ kind: "success", text: (r && r.message) || fallback });
      await qc.invalidateQueries();
    } catch (e) {
      setStatus({ kind: "error", text: e instanceof Error ? e.message : String(e) });
    } finally {
      setBusy(false);
    }
  };
  const box = status && <Alert severity={status.kind} sx={{ mt: 2 }} onClose={() => setStatus(null)}>{status.text}</Alert>;
  return { run, busy, box, clear: () => setStatus(null) };
}
