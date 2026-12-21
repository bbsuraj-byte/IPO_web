import { Box } from "@mui/material";
import { ScatterChart } from "@mui/x-charts/ScatterChart";
import type { Json } from "../../api";
import { SimpleTable } from "../../components/SimpleTable";
import { BandChip, useTones } from "../../components/ui";
import { BAND_TONE } from "../../theme";
import { signedPct } from "../../format";

const num = (v: number | null | undefined, d = 2) => (v == null ? "–" : v.toFixed(d));

/** Hit rate and returns per score band (band_summary). */
export function BandSummaryTable({ rows }: { rows: Json[] }) {
  return (
    <SimpleTable rows={rows} itemLabel="bands" cols={[
      { key: "band", label: "Band", render: (r) => <BandChip band={r.band as string} /> },
      { key: "sample_size", label: "IPOs", align: "right" },
      { key: "hit_rate_pct", label: "Hit rate %", align: "right", render: (r) => num(r.hit_rate_pct as number, 1) },
      { key: "avg_return_pct", label: "Avg return %", align: "right", render: (r) => signedPct(r.avg_return_pct as number, 2) },
      { key: "median_return_pct", label: "Median return %", align: "right", render: (r) => signedPct(r.median_return_pct as number, 2) },
      { key: "false_positives", label: "False positives", align: "right",
        render: (r) => (r.false_positives == null ? "–" : String(r.false_positives)) },
    ]} />
  );
}

/** Score vs listing-day return, one series per band in the band's colour. */
export function ScoreScatter({ rows }: { rows: Json[] }) {
  const t = useTones();
  const pts = rows.filter((r) => r.normalized_score != null && r.listing_day_return_percent != null);
  const names = new Map<number, string>(pts.map((r) => [r.ipo_id, r.company_name]));
  const bands = [...new Set(pts.map((r) => (r.band as string) ?? "Insufficient data"))];
  if (!pts.length) return null;
  return (
    <Box sx={{ border: 1, borderColor: "divider", borderRadius: 3, p: 1.5, my: 1.5 }}>
      <ScatterChart height={360}
        xAxis={[{ label: "Score (0–100)", min: 0, max: 100 }]}
        yAxis={[{ label: "Listing-day return %" }]}
        series={bands.map((b) => ({
          label: b,
          color: t[BAND_TONE[b] ?? "grey"].solid,
          markerSize: 5,
          data: pts.filter((r) => ((r.band as string) ?? "Insufficient data") === b)
            .map((r) => ({ x: r.normalized_score, y: r.listing_day_return_percent, id: r.ipo_id })),
          valueFormatter: (v: { x: number; y: number; id?: string | number } | null) =>
            v ? `${names.get(Number(v.id)) ?? ""}: score ${v.x.toFixed(0)}, ${signedPct(v.y)}` : "",
        }))}
        margin={{ left: 10, right: 20, top: 10, bottom: 10 }} />
    </Box>
  );
}
