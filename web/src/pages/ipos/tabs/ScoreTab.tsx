import { useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { Button, Chip, Stack } from "@mui/material";
import { BarChart } from "@mui/x-charts/BarChart";
import { LineChart } from "@mui/x-charts/LineChart";
import Refresh from "@mui/icons-material/Refresh";
import { api, useApi, type Json } from "../../../api";
import { SimpleTable } from "../../../components/SimpleTable";
import { BandChip, Caption, ErrorBox, Loading, SectionTitle, useChartColors, useMode } from "../../../components/ui";

const CHECK_COLOR = { ok: "success", caution: "warning", "red flag": "error", "no data": "default" } as const;
import type { TabProps } from "./types";

export default function ScoreTab({ ipoId }: TabProps) {
  const qc = useQueryClient();
  const colors = useChartColors();
  const mode = useMode();
  const [busy, setBusy] = useState(false);
  const { data, isLoading, error } = useApi<Json>(`/api/ipos/${ipoId}/score`);
  if (isLoading) return <Loading />;
  if (error || !data) return <ErrorBox error={error} />;
  const parts = data.parts as { label: string; points: number | null; max: number; why: string }[];
  const checks = data.checks as { label: string; status: keyof typeof CHECK_COLOR; note: string }[];
  const bands = data.bands as { min: number; band: string; meaning: string }[];

  const recalc = async () => {
    setBusy(true);
    try {
      await api(`/api/ipos/${ipoId}/score/recalculate`, { method: "POST" });
      await qc.invalidateQueries();
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <BarChart height={60 + 40 * parts.length} layout="horizontal" hideLegend
        yAxis={[{ scaleType: "band", data: parts.map((p) => p.label), width: 170 }]}
        xAxis={[{ min: 0, max: Math.max(...parts.map((p) => p.max)) }]}
        series={[
          { data: parts.map((p) => p.points ?? 0), stack: "s", label: "Points earned", color: colors[0],
            valueFormatter: (v) => (v == null ? "" : `${v.toFixed(1)} pts`) },
          { data: parts.map((p) => p.max - (p.points ?? 0)), stack: "s", label: "Not earned",
            color: mode === "dark" ? "rgba(148,163,184,0.18)" : "#E8EDF7",
            valueFormatter: (v) => (v == null ? "" : `${v.toFixed(1)} pts`) },
        ]}
        margin={{ left: 10, right: 20, top: 10, bottom: 10 }} />
      <SimpleTable rows={parts} cols={[
        { key: "label", label: "Part", search: true, searchLabel: "part" },
        { key: "points", label: "Points", align: "right",
          render: (r) => (r.points == null ? "data gap" : r.points.toFixed(1)) },
        { key: "max", label: "Max", align: "right" },
        { key: "why", label: "Why", search: true, searchLabel: "reason" },
      ]} />
      <Caption>
        Score ({data.model_version}) = points earned ÷ points with data × 100. It measures demand, which is what predicted
        listing gains in the backtest. Data gaps are not counted as zero; there is no score until parts worth{" "}
        {data.min_weight_for_band}% of the model (QIB and big HNI) have figures. Weights and thresholds are in config.py.
      </Caption>

      <SectionTitle>Checks (shown beside the score, not added to it)</SectionTitle>
      <SimpleTable rows={checks} cols={[
        { key: "label", label: "Check", search: true, searchLabel: "check" },
        { key: "status", label: "Status", search: true, searchLabel: "status", render: (r) => <Chip size="small" variant="outlined" label={r.status}
            color={CHECK_COLOR[r.status as keyof typeof CHECK_COLOR] ?? "default"} /> },
        { key: "note", label: "Why", search: true, searchLabel: "reason" },
      ]} />
      <Caption>
        Valuation and litigation come from the RHP, which was analysed for only about 15 of the listed IPOs, too few to
        test whether they move listing gains, so they are not scored. A governance red flag (your fraud flag, or SEBI
        action against promoters) replaces the band with “Red flag – check first”.
      </Caption>

      <SectionTitle>What the bands meant for past IPOs</SectionTitle>
      <SimpleTable rows={bands} cols={[
        { key: "band", label: "Band", render: (r) => <BandChip band={r.band} />, search: true, searchLabel: "band" },
        { key: "min", label: "Score", render: (r) => {
            const i = bands.indexOf(r);
            return i === 0 ? `${r.min} and above` : `${r.min} – ${bands[i - 1].min}`;
          } },
        { key: "meaning", label: "Listing results (score at bidding close)", search: true, searchLabel: "listing results" },
      ]} />
      <Stack direction="row">
        <Button variant="outlined" startIcon={<Refresh />} onClick={recalc} disabled={busy}>
          {busy ? "Recalculating…" : "Recalculate & save score now"}
        </Button>
      </Stack>
      {data.history?.length > 1 && (
        <>
          <SectionTitle>Score history</SectionTitle>
          <LineChart height={260}
            xAxis={[{ scaleType: "time", data: data.history.map((h: Json) => new Date(h.timestamp)), tickMinStep: 86_400_000,
              valueFormatter: (d: Date) => d.toLocaleDateString("en-IN", { day: "2-digit", month: "short" }) }]}
            yAxis={[{ min: 0, max: 100 }]}
            series={[{ data: data.history.map((h: Json) => h.normalized_score), color: colors[0], showMark: true,
              label: "Score" }]}
            hideLegend margin={{ left: 0, right: 20, top: 10, bottom: 0 }} />
        </>
      )}
    </>
  );
}
