import { useMemo, useState } from "react";
import {
  Alert, Autocomplete, Box, Button, Card, Divider, MenuItem, Stack, TextField, Typography,
} from "@mui/material";
import { api, useApi, type Json } from "../../api";
import { ErrorBox, Loading, SectionTitle } from "../../components/ui";
import { MsgBox, post, useAction } from "./shared";

const SHOW = 60;

/** Fuzzy matches waiting for review, bulk approval, and manual linking of a disclosed name. */
export default function SuggestionsTab() {
  const { data, isLoading, error } = useApi<Json>("/api/anchors/suggestions");
  const act = useAction();
  const [bulk, setBulk] = useState("");
  const [pick, setPick] = useState<Json | null>(null);
  const [target, setTarget] = useState<number | "">("");

  const sug = (data?.suggestions ?? []) as Json[];
  const bulkNames = useMemo(
    () => [...new Set(sug.filter((s) => s.suggested_investor === bulk).map((s) => s.disclosed_investor_name as string))],
    [sug, bulk],
  );
  const investorsWithSugg = useMemo(
    () => [...new Set(sug.map((s) => s.suggested_investor).filter(Boolean) as string[])].sort(),
    [sug],
  );
  if (isLoading) return <Loading />;
  if (error || !data) return <ErrorBox error={error} />;

  return (
    <>
      <MsgBox msg={act.msg} onClose={() => act.setMsg(null)} />
      {sug.length === 0 ? (
        <Alert severity="success">No suggestions awaiting review.</Alert>
      ) : (
        <>
          <Typography variant="body2" sx={{ mb: 1.5 }}>
            <b>{sug.length} suggestion(s).</b> Check each disclosed name really is the same entity — a manager's brand
            name is not the same as each of its funds.
          </Typography>
          <Stack direction={{ xs: "column", md: "row" }} spacing={1.5} sx={{ mb: 2, alignItems: { md: "center" } }}>
            <TextField select size="small" label="Bulk approve all suggestions for one investor (optional)" value={bulk}
              onChange={(e) => setBulk(e.target.value)} sx={{ minWidth: 380 }}>
              <MenuItem value="">—</MenuItem>
              {investorsWithSugg.map((n) => <MenuItem key={n} value={n}>{n}</MenuItem>)}
            </TextField>
            {bulk && (
              <Button variant="contained" disabled={act.busy} onClick={() => act.run(
                () => api<Json>("/api/anchors/suggestions/bulk-approve", post({ investor: bulk })),
                (r) => { setBulk(""); return `Approved ${r.approved.length} name(s) for ${bulk}.`; })}>
                Approve these {bulkNames.length} name(s) for {bulk}
              </Button>
            )}
          </Stack>
          {bulk && <Typography variant="body2" color="text.secondary" sx={{ mb: 1.5 }}>Will approve: {bulkNames.join("; ")}</Typography>}
          <Card sx={{ mb: 2 }}>
            {sug.slice(0, SHOW).map((r, i) => (
              <Box key={r.allocation_id}>
                {i > 0 && <Divider />}
                <Stack direction={{ xs: "column", sm: "row" }} spacing={1} sx={{ px: 2, py: 1.25, alignItems: { sm: "center" } }}>
                  <Typography variant="body2" sx={{ flexGrow: 1 }}>
                    <b>{r.disclosed_investor_name}</b> (in {r.company_name}) → <i>{r.suggested_investor}</i>? similarity{" "}
                    {Number(r.match_score).toFixed(2)}
                  </Typography>
                  <Stack direction="row" spacing={1}>
                    <Button size="small" variant="outlined" color="success" disabled={act.busy} onClick={() => act.run(
                      () => api("/api/anchors/suggestions/approve", post({ allocation_id: r.allocation_id })),
                      () => `Approved '${r.disclosed_investor_name}' as ${r.suggested_investor}.`)}>Approve</Button>
                    <Button size="small" variant="outlined" color="error" disabled={act.busy} onClick={() => act.run(
                      () => api("/api/anchors/suggestions/reject", post({ allocation_id: r.allocation_id })),
                      () => `Rejected '${r.disclosed_investor_name}'.`)}>Reject</Button>
                  </Stack>
                </Stack>
              </Box>
            ))}
          </Card>
          {sug.length > SHOW && <Typography variant="caption" color="text.secondary">Showing the first {SHOW}; review these to see more.</Typography>}
        </>
      )}

      <SectionTitle>Manually link a disclosed name to an investor</SectionTitle>
      <Typography variant="body2" color="text.secondary" sx={{ mb: 1.5 }}>Also saves it as a reviewed alias.</Typography>
      {data.unmatched.length === 0 ? (
        <Typography variant="body2" color="text.secondary">No unmatched names.</Typography>
      ) : (
        <Stack direction={{ xs: "column", md: "row" }} spacing={1.5} sx={{ alignItems: { md: "center" } }}>
          <Autocomplete size="small" sx={{ minWidth: 420, flexGrow: 1 }} options={data.unmatched as Json[]} value={pick}
            onChange={(_e, v) => setPick(v)}
            getOptionLabel={(o: Json) => `${o.disclosed_investor_name} (${o.company_name})`}
            isOptionEqualToValue={(a: Json, b: Json) => a.allocation_id === b.allocation_id}
            renderInput={(p) => <TextField {...p} label="Disclosed name (type to search)" />} />
          <TextField select size="small" label="Investor" value={target} onChange={(e) => setTarget(Number(e.target.value))}
            sx={{ minWidth: 260 }}>
            {(data.investors as Json[]).map((v) => <MenuItem key={v.investor_id} value={v.investor_id}>{v.canonical_display_name}</MenuItem>)}
          </TextField>
          <Button variant="contained" disabled={!pick || target === "" || act.busy} onClick={() => act.run(
            () => api<Json>("/api/anchors/link", post({ allocation_id: pick.allocation_id, investor_id: target })),
            (r) => { setPick(null); return `Linked '${r.name}' → ${r.investor}`; })}>Link</Button>
        </Stack>
      )}
    </>
  );
}
