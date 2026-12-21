import { useEffect, useState } from "react";
import { Alert, Button, MenuItem, TextField } from "@mui/material";
import { api, useApi, type Json } from "../../api";
import { ErrorBox, Loading } from "../../components/ui";
import { FieldRow, IpoPicker, NumField, toNum, useSave, type IpoOption } from "./shared";

const TEXTS = ["peers", "revenue_trend", "profit_trend", "risks", "use_of_proceeds", "source"] as const;
const NUMS = ["eps", "pe_issue", "pb", "debt_cr"] as const;
type Form = Record<(typeof TEXTS)[number] | (typeof NUMS)[number] | "manual_rating", string>;

const fromRow = (r: Json): Form => {
  const s = (v: unknown) => (v == null ? "" : String(v));
  return {
    eps: s(r.eps), pe_issue: s(r.pe_issue), pb: s(r.pb), debt_cr: s(r.debt_cr), manual_rating: s(r.manual_rating),
    peers: s(r.peers), revenue_trend: s(r.revenue_trend), profit_trend: s(r.profit_trend), risks: s(r.risks),
    use_of_proceeds: s(r.use_of_proceeds), source: s(r.source),
  };
};

/** Valuation for one IPO, prefilled from what is saved. The auto peer median and fraud flag are kept. */
export default function ValuationForm({ options }: { options: IpoOption[] }) {
  const [ipoId, setIpoId] = useState<number | null>(options[0]?.ipo_id ?? null);
  const { data, isLoading, error } = useApi<Json>(ipoId ? `/api/data-entry/valuation/${ipoId}` : null);
  const [f, setF] = useState<Form>(fromRow({}));
  const { run, busy, box, clear } = useSave();
  useEffect(() => { if (data) setF(fromRow(data)); }, [data]);

  if (!options.length) return <Alert severity="info">Add an IPO first.</Alert>;
  const set = (k: keyof Form) => (v: string) => setF((s) => ({ ...s, [k]: v }));

  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!ipoId) return;
    const body: Record<string, unknown> = { manual_rating: f.manual_rating ? Number(f.manual_rating) : null };
    for (const k of NUMS) body[k] = toNum(f[k]);
    for (const k of TEXTS) body[k] = f[k];
    run(() => api(`/api/data-entry/valuation/${ipoId}`, { method: "PUT", body: JSON.stringify(body) }));
  };

  return (
    <>
      <IpoPicker options={options} value={ipoId} onChange={(id) => { setIpoId(id); clear(); }} />
      {isLoading ? <Loading /> : error ? <ErrorBox error={error} /> : (
        <form onSubmit={submit}>
          <FieldRow min={170}>
            <NumField label="EPS (₹, latest FY)" value={f.eps} onChange={set("eps")} min={null} />
            <NumField label="Issue P/E (blank = compute)" value={f.pe_issue} onChange={set("pe_issue")} min={null} />
            <NumField label="P/B" value={f.pb} onChange={set("pb")} min={null} />
            <NumField label="Debt (₹ cr)" value={f.debt_cr} onChange={set("debt_cr")} min={null} />
            <TextField select label="Manual rating (fallback)" size="small" value={f.manual_rating}
              onChange={(e) => set("manual_rating")(e.target.value)}>
              <MenuItem value="">None</MenuItem>
              {[1, 2, 3, 4, 5].map((n) => <MenuItem key={n} value={String(n)}>{n}</MenuItem>)}
            </TextField>
          </FieldRow>
          <TextField label="Peers, one per line as 'Name: P/E'" multiline minRows={3} fullWidth size="small"
            value={f.peers} onChange={(e) => set("peers")(e.target.value)} sx={{ mb: 1.5 }} />
          <FieldRow min={300}>
            <TextField label="Revenue trend" size="small" value={f.revenue_trend} onChange={(e) => set("revenue_trend")(e.target.value)} />
            <TextField label="Profit trend" size="small" value={f.profit_trend} onChange={(e) => set("profit_trend")(e.target.value)} />
          </FieldRow>
          <TextField label="Key risks (from RHP)" multiline minRows={2} fullWidth size="small" value={f.risks}
            onChange={(e) => set("risks")(e.target.value)} sx={{ mb: 1.5 }} />
          <TextField label="Use of proceeds" multiline minRows={2} fullWidth size="small" value={f.use_of_proceeds}
            onChange={(e) => set("use_of_proceeds")(e.target.value)} sx={{ mb: 1.5 }} />
          <TextField label="Source (RHP page / link)" fullWidth size="small" value={f.source}
            onChange={(e) => set("source")(e.target.value)} sx={{ mb: 2 }} />
          <Button type="submit" variant="contained" disabled={busy || !ipoId}>{busy ? "Saving…" : "Save valuation"}</Button>
          {box}
        </form>
      )}
    </>
  );
}
