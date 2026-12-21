import { useState } from "react";
import { Button, MenuItem, TextField } from "@mui/material";
import { api } from "../../api";
import { DateField, FieldRow, NumField, toNum, useSave } from "./shared";

const EMPTY = {
  company_name: "", symbol: "", board: "Mainboard", open_date: "", close_date: "", listing_date: "",
  price_band_low: "", price_band_high: "", issue_price: "", issue_size_cr: "", lot_size: "",
  source: "Manual entry", source_url: "", notes: "",
};

/** Add an IPO, or update one with the same symbol / name (manual values win over the collectors). */
export default function IpoForm() {
  const [f, setF] = useState(EMPTY);
  const set = (k: keyof typeof EMPTY) => (v: string) => setF((s) => ({ ...s, [k]: v }));
  const { run, busy, box } = useSave();

  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!f.company_name.trim()) return;
    run(() => api("/api/data-entry/ipo", {
      method: "POST",
      body: JSON.stringify({
        company_name: f.company_name.trim(), symbol: f.symbol.trim().toUpperCase() || null, board: f.board,
        open_date: f.open_date || null, close_date: f.close_date || null, listing_date: f.listing_date || null,
        price_band_low: toNum(f.price_band_low), price_band_high: toNum(f.price_band_high),
        issue_price: toNum(f.issue_price), issue_size_cr: toNum(f.issue_size_cr),
        lot_size: f.lot_size ? Math.trunc(Number(f.lot_size)) : null,
        source: f.source, source_url: f.source_url || null, notes: f.notes || null,
      }),
    }));
  };

  return (
    <form onSubmit={submit}>
      <FieldRow min={220}>
        <TextField label="Company name *" size="small" required value={f.company_name}
          onChange={(e) => set("company_name")(e.target.value)} />
        <TextField label="NSE symbol (needed for automation)" size="small" value={f.symbol}
          onChange={(e) => set("symbol")(e.target.value.toUpperCase())} />
        <TextField select label="Board" size="small" value={f.board} onChange={(e) => set("board")(e.target.value)}>
          <MenuItem value="Mainboard">Mainboard</MenuItem>
          <MenuItem value="SME">SME</MenuItem>
        </TextField>
      </FieldRow>
      <FieldRow min={220}>
        <DateField label="Open date" value={f.open_date} onChange={set("open_date")} />
        <DateField label="Close date" value={f.close_date} onChange={set("close_date")} />
        <DateField label="Listing date (if known)" value={f.listing_date} onChange={set("listing_date")} />
      </FieldRow>
      <FieldRow min={150}>
        <NumField label="Price band low" value={f.price_band_low} onChange={set("price_band_low")} />
        <NumField label="Price band high" value={f.price_band_high} onChange={set("price_band_high")} />
        <NumField label="Final issue price" value={f.issue_price} onChange={set("issue_price")} />
        <NumField label="Issue size (₹ cr)" value={f.issue_size_cr} onChange={set("issue_size_cr")} />
        <NumField label="Lot size" value={f.lot_size} onChange={set("lot_size")} step="1" />
      </FieldRow>
      <FieldRow min={300}>
        <TextField label="Source" size="small" value={f.source} onChange={(e) => set("source")(e.target.value)} />
        <TextField label="Source URL / document reference" size="small" value={f.source_url}
          onChange={(e) => set("source_url")(e.target.value)} />
      </FieldRow>
      <TextField label="Notes" size="small" multiline minRows={2} fullWidth value={f.notes}
        onChange={(e) => set("notes")(e.target.value)} sx={{ mb: 2 }} />
      <Button type="submit" variant="contained" disabled={busy || !f.company_name.trim()}>
        {busy ? "Saving…" : "Save IPO"}
      </Button>
      {box}
    </form>
  );
}
