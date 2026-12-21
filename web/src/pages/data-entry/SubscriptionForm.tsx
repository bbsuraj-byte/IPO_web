import { useState } from "react";
import { Alert, Button, TextField, Typography } from "@mui/material";
import { api } from "../../api";
import { DateField, FieldRow, IpoPicker, nowHM, NumField, today, toNum, useSave, type IpoOption } from "./shared";

const CATS = [
  ["qib", "QIB ×"], ["nii", "NII / HNI total ×"], ["bnii", "Big HNI (> ₹10 lakh) ×"], ["snii", "Small HNI (₹2–10 lakh) ×"],
  ["retail", "Retail ×"], ["employee", "Employee ×"], ["total", "Total ×"],
] as const;
type Cat = (typeof CATS)[number][0];

export default function SubscriptionForm({ options }: { options: IpoOption[] }) {
  const [ipoId, setIpoId] = useState<number | null>(options[0]?.ipo_id ?? null);
  const [v, setV] = useState<Record<Cat, string>>({ qib: "", nii: "", bnii: "", snii: "", retail: "", employee: "", total: "" });
  const [d, setD] = useState(today());
  const [t, setT] = useState(nowHM());
  const [src, setSrc] = useState("Manual (NSE/BSE website)");
  const { run, busy, box } = useSave();

  if (!options.length) return <Alert severity="info">Add an IPO first.</Alert>;

  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!ipoId || !d || !t) return;
    const body: Record<string, unknown> = { ipo_id: ipoId, data_date: d, data_time: t, source: src };
    for (const [k] of CATS) body[k] = toNum(v[k]);
    run(() => api("/api/data-entry/subscription", { method: "POST", body: JSON.stringify(body) }));
  };

  return (
    <form onSubmit={submit}>
      <IpoPicker options={options} value={ipoId} onChange={setIpoId} />
      <Typography variant="body2" color="text.secondary" sx={{ mb: 1.5 }}>
        Copy the 'times subscribed' figures from the NSE or BSE IPO page (leave blank or 0 if a category is not shown).
      </Typography>
      <FieldRow min={190}>
        {CATS.map(([k, label]) => (
          <NumField key={k} label={label} value={v[k]} step="0.01" onChange={(x) => setV((s) => ({ ...s, [k]: x }))} />
        ))}
      </FieldRow>
      <FieldRow min={220}>
        <DateField label="Data date" value={d} onChange={setD} />
        <TextField label="Data time" type="time" size="small" value={t} onChange={(e) => setT(e.target.value)}
          slotProps={{ inputLabel: { shrink: true } }} />
        <TextField label="Source" size="small" value={src} onChange={(e) => setSrc(e.target.value)} />
      </FieldRow>
      <Button type="submit" variant="contained" disabled={busy || !ipoId || !d || !t}>
        {busy ? "Saving…" : "Save snapshot"}
      </Button>
      {box}
    </form>
  );
}
