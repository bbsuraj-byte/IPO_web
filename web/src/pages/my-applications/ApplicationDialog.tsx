import { useEffect, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import {
  Alert, Box, Button, Dialog, DialogActions, DialogContent, DialogTitle, MenuItem, TextField, ToggleButton,
  ToggleButtonGroup, Typography,
} from "@mui/material";
import { api, useApi, type Json } from "../../api";
import { BandChip } from "../../components/ui";
import { rupees, shortDate, signedPct } from "../../format";
import { DateField, FieldRow, IpoPicker, NumField, today, toNum, useIpoOptions } from "../data-entry/shared";

export interface AppRow {
  app_id: number;
  ipo_id: number;
  account: string;
  category: string;
  applied_on: string | null;
  lots_applied: number;
  bid_price: number | null;
  allotment: string;
  lots_allotted: number | null;
  sell_date: string | null;
  sell_price: number | null;
  charges: number | null;
  notes: string | null;
  [k: string]: unknown;
}

const ALLOT = [
  { v: "pending", label: "Waiting for allotment" },
  { v: "allotted", label: "Allotted" },
  { v: "not_allotted", label: "Not allotted" },
  { v: "withdrawn", label: "Withdrawn" },
];

/** SEBI application-size limits per investor category (amount at the bid price). */
const LIMITS: Record<string, [number, number | null]> = {
  Retail: [0, 200000],
  "Small HNI": [200000, 1000000],
  "Big HNI": [1000000, null],
};

const s = (v: number | null | undefined) => (v == null ? "" : String(v));

export default function ApplicationDialog({ open, onClose, edit, presetIpo, categories }: {
  open: boolean;
  onClose: () => void;
  edit: AppRow | null;
  presetIpo: number | null;
  categories: string[];
}) {
  const qc = useQueryClient();
  const { data: options } = useIpoOptions();
  const [ipoId, setIpoId] = useState<number | null>(null);
  const [account, setAccount] = useState("Self");
  const [category, setCategory] = useState("Retail");
  const [appliedOn, setAppliedOn] = useState(today());
  const [lots, setLots] = useState("1");
  const [bid, setBid] = useState("");
  const [allot, setAllot] = useState("pending");
  const [lotsAllotted, setLotsAllotted] = useState("1");
  const [sellDate, setSellDate] = useState("");
  const [sellPrice, setSellPrice] = useState("");
  const [charges, setCharges] = useState("");
  const [notes, setNotes] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  // (re)fill the form each time it opens
  useEffect(() => {
    if (!open) return;
    setErr(null);
    setIpoId(edit?.ipo_id ?? presetIpo ?? null);
    setAccount(edit?.account ?? "Self");
    setCategory(edit?.category ?? "Retail");
    setAppliedOn(edit?.applied_on ?? today());
    setLots(s(edit?.lots_applied ?? 1));
    setBid(s(edit?.bid_price));
    setAllot(edit?.allotment ?? "pending");
    setLotsAllotted(s(edit?.lots_allotted ?? 1));
    setSellDate(edit?.sell_date ?? "");
    setSellPrice(s(edit?.sell_price));
    setCharges(s(edit?.charges));
    setNotes(edit?.notes ?? "");
  }, [open, edit, presetIpo]);

  const { data: d } = useApi<Json>(ipoId ? `/api/ipos/${ipoId}` : null, open);
  const ipo = d?.ipo;
  const issue = ipo?.issue_price ?? ipo?.price_band_high ?? null;

  // new entry: bid at the upper end of the band ("cut-off") unless typed
  useEffect(() => {
    if (!edit && ipo?.price_band_high && bid === "") setBid(String(ipo.price_band_high));
    // logging an IPO whose bidding already closed: assume you applied by its last day
    if (!edit && ipo?.close_date && ipo.close_date < today() && appliedOn === today()) setAppliedOn(ipo.close_date);
  }, [ipo?.ipo_id]); // eslint-disable-line react-hooks/exhaustive-deps

  const nLots = toNum(lots) ?? 0;
  const bidNum = toNum(bid) ?? ipo?.price_band_high ?? null;
  const amount = ipo?.lot_size && bidNum ? nLots * ipo.lot_size * bidNum : null;
  const lim = LIMITS[category];
  const limitNote = amount != null && lim
    ? (amount > (lim[1] ?? Infinity) ? `More than ₹${(lim[1]! / 1e5).toFixed(0)} lakh: that is above the ${category} limit.`
      : amount < lim[0] ? `${category} applications start above ₹${(lim[0] / 1e5).toFixed(0)} lakh.` : null)
    : null;
  const shares = allot === "allotted" && ipo?.lot_size ? (toNum(lotsAllotted) ?? 0) * ipo.lot_size : 0;
  const sp = toNum(sellPrice);
  const pnl = shares && sp && issue ? (sp - issue) * shares - (toNum(charges) ?? 0) : null;

  const save = async () => {
    if (!ipoId) return;
    setBusy(true);
    setErr(null);
    try {
      const body = {
        ipo_id: ipoId, account, category, applied_on: appliedOn || null, lots_applied: nLots || 1,
        bid_price: toNum(bid), allotment: allot, lots_allotted: allot === "allotted" ? toNum(lotsAllotted) : null,
        sell_date: allot === "allotted" && sellDate ? sellDate : null,
        sell_price: allot === "allotted" ? sp : null, charges: toNum(charges), notes,
      };
      await api(edit ? `/api/my-applications/${edit.app_id}` : "/api/my-applications",
        { method: edit ? "PUT" : "POST", body: JSON.stringify(body) });
      await qc.invalidateQueries({ queryKey: ["/api/my-applications"] });
      onClose();
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  const remove = async () => {
    if (!edit || !window.confirm("Delete this application from your log?")) return;
    setBusy(true);
    try {
      await api(`/api/my-applications/${edit.app_id}`, { method: "DELETE" });
      await qc.invalidateQueries({ queryKey: ["/api/my-applications"] });
      onClose();
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Dialog open={open} onClose={busy ? undefined : onClose} fullWidth maxWidth="md">
      <DialogTitle>{edit ? "Edit application" : "Log an application"}</DialogTitle>
      <DialogContent sx={{ pt: "8px !important" }}>
        {options && <IpoPicker options={options} value={ipoId} onChange={setIpoId} />}
        {ipo && (
          <Box sx={{ display: "flex", gap: 1.5, flexWrap: "wrap", alignItems: "center", mb: 2, color: "text.secondary", fontSize: 14 }}>
            <span>Bidding {shortDate(ipo.open_date)} → {shortDate(ipo.close_date)}</span>
            <span>· Band ₹{ipo.price_band_low ?? "-"}–{ipo.price_band_high ?? "-"}</span>
            <span>· Lot {ipo.lot_size ?? "-"} shares</span>
            {d?.score?.band && <BandChip band={d.score.provisional_band ?? d.score.band} />}
            {d?.expected && <span>expected {signedPct(d.expected.estimate)}</span>}
          </Box>
        )}

        <FieldRow min={170}>
          <TextField label="Account (whose PAN)" size="small" value={account} onChange={(e) => setAccount(e.target.value)}
            helperText="e.g. Self, Spouse" />
          <TextField select label="Category" size="small" value={category} onChange={(e) => setCategory(e.target.value)}>
            {categories.map((c) => <MenuItem key={c} value={c}>{c}</MenuItem>)}
          </TextField>
          <DateField label="Applied on" value={appliedOn} onChange={setAppliedOn} />
          <NumField label="Lots applied" value={lots} onChange={setLots} step="1" min={1}
            helperText={amount != null ? `Amount ${rupees(amount)}` : undefined} />
          <NumField label="Bid price ₹" value={bid} onChange={setBid} helperText="Cut-off = upper band" />
        </FieldRow>
        {limitNote && <Alert severity="warning" sx={{ mb: 1.5 }}>{limitNote}</Alert>}

        <Typography variant="subtitle2" sx={{ mt: 1, mb: 1 }}>Allotment</Typography>
        <ToggleButtonGroup exclusive size="small" value={allot} onChange={(_e, v) => v && setAllot(v)}
          sx={{ mb: 1.5, flexWrap: "wrap" }}>
          {ALLOT.map((a) => <ToggleButton key={a.v} value={a.v} sx={{ textTransform: "none", px: 1.5 }}>{a.label}</ToggleButton>)}
        </ToggleButtonGroup>

        {allot === "allotted" && (
          <>
            <FieldRow min={170}>
              <NumField label="Lots allotted" value={lotsAllotted} onChange={setLotsAllotted} step="1" min={1}
                helperText={shares && issue ? `${shares} shares · ${rupees(shares * issue)} at ₹${issue}` : undefined} />
              <DateField label="Sold on (leave empty if holding)" value={sellDate} onChange={setSellDate} />
              <NumField label="Sell price ₹" value={sellPrice} onChange={setSellPrice}
                helperText={pnl != null ? `Profit ${rupees(pnl)} (${signedPct(100 * pnl / (shares * issue!))})` : undefined} />
              <NumField label="Charges ₹ (optional)" value={charges} onChange={setCharges} helperText="Brokerage, taxes" />
            </FieldRow>
          </>
        )}
        <TextField label="Notes" size="small" fullWidth multiline minRows={2} value={notes}
          onChange={(e) => setNotes(e.target.value)} placeholder="Why you applied, what you expected…" />
        {err && <Alert severity="error" sx={{ mt: 2 }}>{err}</Alert>}
      </DialogContent>
      <DialogActions sx={{ px: 3, pb: 2 }}>
        {edit && <Button color="error" onClick={remove} disabled={busy} sx={{ mr: "auto" }}>Delete</Button>}
        <Button onClick={onClose} disabled={busy}>Cancel</Button>
        <Button variant="contained" onClick={save} disabled={busy || !ipoId}>{busy ? "Saving…" : "Save"}</Button>
      </DialogActions>
    </Dialog>
  );
}
