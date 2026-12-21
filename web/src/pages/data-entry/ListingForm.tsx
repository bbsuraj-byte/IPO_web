import { useState } from "react";
import { Alert, Button, TextField } from "@mui/material";
import { api } from "../../api";
import { signedPct } from "../../format";
import { DateField, FieldRow, IpoPicker, NumField, today, toNum, useSave, type IpoOption } from "./shared";

export default function ListingForm({ options }: { options: IpoOption[] }) {
  const [ipoId, setIpoId] = useState<number | null>(options[0]?.ipo_id ?? null);
  const [ld, setLd] = useState(today());
  const [ip, setIp] = useState("");
  const [lp, setLp] = useState("");
  const [cp, setCp] = useState("");
  const [src, setSrc] = useState("Manual (NSE/BSE)");
  const { run, busy, box } = useSave();

  if (!options.length) return <Alert severity="info">Add an IPO first.</Alert>;
  const issue = toNum(ip), open = toNum(lp);
  const ok = !!ipoId && !!ld && !!issue && issue > 0 && !!open && open > 0;
  const gain = ok ? (100 * (open! - issue!)) / issue! : null;

  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!ok) return;
    run(() => api("/api/data-entry/listing", {
      method: "POST",
      body: JSON.stringify({ ipo_id: ipoId, listing_date: ld, issue_price: issue, listing_price: open, close_price: toNum(cp), source: src }),
    }));
  };

  return (
    <form onSubmit={submit}>
      <IpoPicker options={options} value={ipoId} onChange={setIpoId} />
      <FieldRow min={180}>
        <DateField label="Listing date" value={ld} onChange={setLd} />
        <NumField label="Issue price" value={ip} onChange={setIp} required />
        <NumField label="Listing (open) price" value={lp} onChange={setLp} required
          helperText={gain != null ? `Listing gain ${signedPct(gain, 2)}` : undefined} />
        <NumField label="Day-1 close" value={cp} onChange={setCp} />
      </FieldRow>
      <TextField label="Source" size="small" value={src} onChange={(e) => setSrc(e.target.value)} sx={{ mb: 2, minWidth: 300 }} />
      <div>
        <Button type="submit" variant="contained" disabled={busy || !ok}>{busy ? "Saving…" : "Save listing result"}</Button>
      </div>
      {box}
    </form>
  );
}
