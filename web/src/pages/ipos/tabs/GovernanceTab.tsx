import { useEffect, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { Alert, Box, Button, Checkbox, FormControlLabel, Stack, TextField, Typography } from "@mui/material";
import { api, useApi, type Json } from "../../../api";
import { SimpleTable } from "../../../components/SimpleTable";
import { Caption, ErrorBox, Loading, SectionTitle, useTones } from "../../../components/ui";
import type { TabProps } from "./types";

const fmt = (v: number | null) => (v == null ? "NA" : Number.isInteger(v) ? String(v) : String(v));

export default function GovernanceTab({ ipoId }: TabProps) {
  const t = useTones();
  const qc = useQueryClient();
  const { data, isLoading, error } = useApi<Json>(`/api/ipos/${ipoId}/governance`);
  const [flag, setFlag] = useState(false);
  const [note, setNote] = useState("");
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  useEffect(() => {
    if (data) { setFlag(data.fraud_flag); setNote(data.fraud_note); }
  }, [data]);
  if (isLoading) return <Loading />;
  if (error || !data) return <ErrorBox error={error} />;

  const red = (v: number | null) => (
    <Box component="span" sx={v != null && v > 0 ? { color: t.red.fg, fontWeight: 700 } : undefined}>{fmt(v)}</Box>
  );
  const save = async () => {
    setSaving(true);
    try {
      await api(`/api/ipos/${ipoId}/fraud-flag`, { method: "PUT", body: JSON.stringify({ fraud_flag: flag, fraud_note: note }) });
      await qc.invalidateQueries();
      setSaved(true);
    } finally {
      setSaving(false);
    }
  };

  return (
    <>
      <Typography variant="body2" sx={{ mb: 1.5 }}><b>How it's scored:</b> {data.note}</Typography>
      {data.litigation ? (
        <>
          <SimpleTable rows={data.litigation} itemLabel="cases" cols={[
            { key: "who", label: "", search: true, searchLabel: "party (company, promoters, directors…)" },
            { key: "criminal", label: "Criminal", align: "right", render: (r) => red(r.criminal as number | null) },
            { key: "tax", label: "Tax", align: "right", render: (r) => fmt(r.tax as number | null) },
            { key: "regulatory", label: "Regulatory", align: "right", render: (r) => red(r.regulatory as number | null) },
            { key: "sebi", label: "SEBI action", align: "right", render: (r) => red(r.sebi as number | null) },
            { key: "civil", label: "Civil", align: "right", render: (r) => fmt(r.civil as number | null) },
            { key: "amount", label: "Amount involved", align: "right", render: (r) => fmt(r.amount as number | null) },
          ]} />
          <Caption>
            From the RHP's “Summary of outstanding litigation” (amounts in the RHP's units). These are pending cases, not
            convictions — read the details in the RHP.
          </Caption>
        </>
      ) : (
        <Alert severity="info">Litigation summary not available yet (the RHP is read for IPOs opening within a week).</Alert>
      )}

      <SectionTitle>Fraud / news check (manual)</SectionTitle>
      <Typography variant="body2" color="text.secondary" sx={{ mb: 1.5 }}>
        The RHP only shows disclosed cases. If you find a fraud case, SEBI order, wilful-defaulter listing or serious news
        about the promoters, flag it here — it sets the governance score to 0 and shows a red flag.
      </Typography>
      <Stack spacing={1.5} sx={{ maxWidth: 640 }}>
        <FormControlLabel control={<Checkbox checked={flag} onChange={(e) => { setFlag(e.target.checked); setSaved(false); }} />}
          label="Serious concern / fraud found" />
        <TextField label="What and where (source link)" size="small" value={note} fullWidth
          onChange={(e) => { setNote(e.target.value); setSaved(false); }} />
        <Stack direction="row" spacing={2} sx={{ alignItems: "center" }}>
          <Button variant="contained" onClick={save} disabled={saving}>{saving ? "Saving…" : "Save"}</Button>
          {saved && <Typography variant="body2" color="success.main">Saved, score recalculated.</Typography>}
        </Stack>
      </Stack>
    </>
  );
}
