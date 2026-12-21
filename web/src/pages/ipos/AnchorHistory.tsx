import { Box, Card, IconButton, Typography } from "@mui/material";
import { BarChart } from "@mui/x-charts/BarChart";
import Close from "@mui/icons-material/Close";
import { useApi, type Json } from "../../api";
import { SimpleTable } from "../../components/SimpleTable";
import { Caption, ErrorBox, Gain, Loading, Metric, MetricRow, useTones } from "../../components/ui";
import { fmtNum, shortName, signedPct, when } from "../../format";

/** Every IPO an anchor investor took part in, with listing gains. */
export default function AnchorHistory({ name, investorId, title, onClose }: {
  name: string;
  investorId?: number | null;
  title: string;
  onClose: () => void;
}) {
  const t = useTones();
  const qs = new URLSearchParams({ name, ...(investorId != null ? { investor_id: String(investorId) } : {}) });
  const { data, isLoading, error } = useApi<Json>(`/api/anchor-history?${qs}`);
  return (
    <Card sx={{ p: 2, mt: 2, position: "relative" }}>
      <IconButton size="small" onClick={onClose} sx={{ position: "absolute", top: 8, right: 8 }} aria-label="close">
        <Close fontSize="small" />
      </IconButton>
      {isLoading ? <Loading /> : error || !data ? <ErrorBox error={error} /> : (() => {
        const s = data.stats;
        const ipos = data.ipos as Json[];
        const listed = [...ipos].filter((r) => r.listing_day_return_percent != null)
          .sort((a, b) => String(a.listing_date).localeCompare(String(b.listing_date)));
        return (
          <>
            <Typography variant="h6" sx={{ pr: 5, mb: 1.5, fontSize: 17 }}>{title}: {s.ipos} IPO(s) anchored</Typography>
            <MetricRow min={130}>
              <Metric label="IPOs anchored" value={s.ipos} />
              <Metric label="Listed positive" value={s.positive} />
              <Metric label="Listed negative" value={s.negative} />
              <Metric label="Hit rate" value={s.hit_rate != null ? `${s.hit_rate.toFixed(0)}%` : "–"} />
              <Metric label="Avg listing gain" value={signedPct(s.avg)} />
              <Metric label="Median listing gain" value={signedPct(s.median)} />
            </MetricRow>
            <SimpleTable rows={ipos} maxHeight={360} itemLabel="IPOs" cols={[
              { key: "company_name", label: "IPO", render: (r) => shortName(r.company_name), search: true, searchLabel: "IPO" },
              { key: "listing_date", label: "Listed", render: (r) => when(r.listing_date), search: (r) => when(r.listing_date), searchLabel: "listing date" },
              { key: "issue_price", label: "Issue ₹", align: "right" },
              { key: "listing_day_return_percent", label: "Listing gain", align: "right", render: (r) => <Gain v={r.listing_day_return_percent} /> },
              { key: "close_day1_return_percent", label: "Day-1 close", align: "right", render: (r) => <Gain v={r.close_day1_return_percent} /> },
              { key: "latest_return_percent", label: "Latest", align: "right", render: (r) => <Gain v={r.latest_return_percent} /> },
              { key: "amount", label: "Anchor ₹ cr", align: "right", render: (r) => (r.amount ? fmtNum(r.amount / 1e7, 2) : "–") },
              { key: "pct", label: "% of book", align: "right", render: (r) => (r.pct ? r.pct.toFixed(2) : "–") },
            ]} />
            {listed.length > 0 && (
              <Box sx={{ mt: 1 }}>
                <BarChart height={280}
                  xAxis={[{ scaleType: "band", data: listed.map((r) => shortName(r.company_name)), tickLabelStyle: { fontSize: 10 } }]}
                  yAxis={[{ colorMap: { type: "piecewise", thresholds: [0], colors: [t.red.solid, t.green.solid] } }]}
                  series={[{ data: listed.map((r) => r.listing_day_return_percent), label: "Listing-day gain",
                    valueFormatter: (v) => (v == null ? "" : signedPct(v)) }]}
                  hideLegend margin={{ left: 0, right: 10, top: 10, bottom: 10 }} />
              </Box>
            )}
            <Caption>
              Listing gain = listing-day open vs issue price. Past participation is a signal only, and small samples can mislead.
            </Caption>
          </>
        );
      })()}
    </Card>
  );
}
