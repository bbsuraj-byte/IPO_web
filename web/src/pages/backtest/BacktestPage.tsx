import { useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { Alert, Button, Stack, ToggleButton, ToggleButtonGroup, Tooltip, Typography } from "@mui/material";
import Refresh from "@mui/icons-material/Refresh";
import { api, useApi, type Json } from "../../api";
import { SimpleTable } from "../../components/SimpleTable";
import { BandChip, Caption, ErrorBox, Gain, Loading } from "../../components/ui";
import { shortDate, when } from "../../format";
import { BandSummaryTable, ScoreScatter } from "./BandSummary";
import DecisionView from "./DecisionView";
import { ChecksTest, ExpectedTest, SimilarTest } from "./EstimateTests";

type When = "final" | "decision";
type Include = "all" | "live" | "reconstructed";

function Toggle<T extends string>({ label, value, onChange, options, help }: {
  label: string;
  value: T;
  onChange: (v: T) => void;
  options: { value: T; label: string }[];
  help?: string;
}) {
  const group = (
    <ToggleButtonGroup size="small" exclusive value={value} onChange={(_e, v) => v && onChange(v)} aria-label={label}>
      {options.map((o) => <ToggleButton key={o.value} value={o.value} sx={{ textTransform: "none", px: 1.5 }}>{o.label}</ToggleButton>)}
    </ToggleButtonGroup>
  );
  return (
    <Stack direction={{ xs: "column", sm: "row" }} spacing={1.5} sx={{ alignItems: { sm: "center" }, my: 1.5 }}>
      <Typography variant="body2" sx={{ fontWeight: 600, minWidth: 140 }}>{label}</Typography>
      {help ? <Tooltip title={help} arrow placement="top-start">{group}</Tooltip> : group}
    </Stack>
  );
}

function FinalView() {
  const qc = useQueryClient();
  const [include, setInclude] = useState<Include>("all");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const { data, isLoading, error } = useApi<Json>(`/api/backtest/final?include=${include}`);

  const rebuild = async () => {
    setBusy(true);
    setMsg(null);
    try {
      const r = await api<{ rebuilt: number }>("/api/backtest/rebuild", { method: "POST" });
      await qc.invalidateQueries();
      setMsg(`Rebuilt ${r.rebuilt} reconstructed scores.`);
    } catch (e) {
      setMsg(`Rebuild failed: ${e instanceof Error ? e.message : String(e)}`);
    } finally {
      setBusy(false);
    }
  };

  if (isLoading) return <Loading />;
  if (error || !data) return <ErrorBox error={error} />;
  if (!data.has_any) {
    return (
      <Alert severity="info">
        No IPOs yet with both a pre-listing score and a listing result. This fills up automatically as the daily monitor
        scores IPOs before they list.
      </Alert>
    );
  }
  return (
    <>
      <Toggle label="Scores to include" value={include} onChange={setInclude} options={[
        { value: "all", label: "All" },
        { value: "live", label: "Live (recorded before listing by the monitor)" },
        { value: "reconstructed", label: "Reconstructed (historical backfill)" },
      ]} />
      <Caption>
        Reconstructed scores use only data available at issue close (final subscription + anchors) — no valuation — so
        they test part of the model, not all of it.
      </Caption>
      <Stack direction="row" spacing={2} sx={{ alignItems: "center", mb: 1 }}>
        <Button variant="outlined" startIcon={<Refresh />} onClick={rebuild} disabled={busy}>
          {busy ? "Rebuilding…" : "Rebuild reconstructed scores (after approving anchor matches)"}
        </Button>
        {msg && <Typography variant="body2" color={msg.startsWith("Rebuild failed") ? "error" : "success.main"}>{msg}</Typography>}
      </Stack>
      {!data.available ? (
        <Alert severity="info">No IPOs with this kind of score yet.</Alert>
      ) : (
        <>
          <BandSummaryTable rows={data.summary} />
          <Typography variant="subtitle2" sx={{ mt: 2 }}>Score vs listing-day return</Typography>
          <ScoreScatter rows={data.rows} />
          <SimpleTable rows={data.rows} itemLabel="IPOs" cols={[
            { key: "company_name", label: "IPO", search: true, searchLabel: "IPO" },
            { key: "symbol", label: "Symbol", search: true },
            { key: "listing_date", label: "Listed", render: (r) => shortDate(r.listing_date as string) },
            { key: "listing_day_return_percent", label: "Listing %", align: "right",
              render: (r) => <Gain v={r.listing_day_return_percent as number} /> },
            { key: "close_day1_return_percent", label: "Day-1 close %", align: "right",
              render: (r) => <Gain v={r.close_day1_return_percent as number} /> },
            { key: "score_time", label: "Scored at", render: (r) => when(r.score_time as string) },
            { key: "normalized_score", label: "Score", align: "right",
              render: (r) => (r.normalized_score == null ? "–" : (r.normalized_score as number).toFixed(0)) },
            { key: "available_weight", label: "Data %", align: "right",
              render: (r) => (r.available_weight == null ? "–" : (r.available_weight as number).toFixed(0)) },
            { key: "band", label: "Band", render: (r) => <BandChip band={r.band as string} />, search: true },
            { key: "model_version", label: "Model" },
            { key: "reconstructed", label: "Reconstructed", render: (r) => (r.reconstructed ? "yes" : "no") },
          ]} />
        </>
      )}
    </>
  );
}

export default function BacktestPage() {
  const [at, setAt] = useState<When>("final");
  const { data: meta } = useApi<Json>("/api/backtest/decision", at === "decision");
  const win = meta?.window as [string, string] | undefined;
  return (
    <>
      <Typography variant="h4" sx={{ fontSize: 28, mb: 0.5 }}>Backtest: score vs listing-day return</Typography>
      <Caption>
        Uses only the last score recorded <i>before</i> each listing date (no look-ahead). Small samples, survivorship and
        selection bias apply — don't trust bands until the sample is large.
      </Caption>
      <Toggle label="Score taken at" value={at} onChange={setAt} options={[
        { value: "final", label: "After bidding closed (final figures)" },
        { value: "decision", label: "Decision time (last day, ~3:30 PM figures)" },
      ]} help={"Final figures include the last-hour rush of QIB / big-HNI bids, which you can't see when you apply. "
        + `Decision time uses only figures published on the last day between ${win?.[0] ?? "13:00"} and ${win?.[1] ?? "16:00"} `
        + "— what you actually decide on."} />
      {at === "decision" ? <DecisionView /> : (
        <>
          <FinalView />
          <ExpectedTest />
          <SimilarTest />
          <ChecksTest />
        </>
      )}
    </>
  );
}
