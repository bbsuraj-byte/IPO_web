import { Alert, Box, Stack, Typography } from "@mui/material";
import { BarChart } from "@mui/x-charts/BarChart";
import WarningAmber from "@mui/icons-material/WarningAmber";
import { useApi, type Json } from "../../../api";
import { SimpleTable } from "../../../components/SimpleTable";
import { BulletList, Callout, Caption, ErrorBox, Loading, Metric, MetricRow, SectionTitle, useChartColors, useTones } from "../../../components/ui";
import { crore } from "../../../format";
import { RhpLink } from "./FinancialsTab";
import type { TabProps } from "./types";

/** Fresh issue (to the company) vs offer for sale (to sellers) as one stacked bar. */
function SplitBar({ ofsPct }: { ofsPct: number }) {
  const t = useTones();
  const fresh = 100 - ofsPct;
  return (
    <Box sx={{ my: 1.5 }}>
      <Box sx={{ display: "flex", height: 26, borderRadius: 2, overflow: "hidden", border: 1, borderColor: "divider" }}>
        <Box sx={{ width: `${fresh}%`, bgcolor: t.green.solid }} title={`Fresh issue ${fresh.toFixed(0)}%`} />
        <Box sx={{ width: `${ofsPct}%`, bgcolor: t.orange.solid }} title={`Offer for sale ${ofsPct.toFixed(0)}%`} />
      </Box>
      <Stack direction="row" spacing={3} sx={{ mt: 0.75 }}>
        <Typography variant="caption"><Box component="span" sx={{ color: t.green.solid }}>■</Box> Fresh issue (to the company) {fresh.toFixed(0)}%</Typography>
        <Typography variant="caption"><Box component="span" sx={{ color: t.orange.solid }}>■</Box> Offer for sale (to sellers) {ofsPct.toFixed(0)}%</Typography>
      </Stack>
    </Box>
  );
}

export default function OfferTab({ ipoId }: TabProps) {
  const colors = useChartColors();
  const { data: o, isLoading, error } = useApi<Json>(`/api/ipos/${ipoId}/offer`);
  if (isLoading) return <Loading />;
  if (error || !o) return <ErrorBox error={error} />;
  if (!o.available)
    return (
      <>
        <Alert severity="info">No offer details yet: {o.why}.</Alert>
        <RhpLink symbol={o.symbol} hint="see the cover page (Details of the Offer) and the Objects of the Offer chapter." />
      </>
    );
  const s = o.structure ?? {};
  const est = [["fresh issue", s.fresh_basis], ["offer for sale", s.ofs_basis]]
    .filter(([, b]) => b && String(b).includes("price band")).map(([n]) => n);
  const ob = o.objects;
  const split = Object.entries((ob?.split_pct_of_fresh ?? {}) as Record<string, number>).sort((a, b) => b[1] - a[1]);

  return (
    <>
      <SectionTitle sx={{ mt: 0 }}>Who gets the money?</SectionTitle>
      <MetricRow>
        <Metric label="Fresh issue → company" value={crore(s.fresh_cr)}
          help={`New shares. This money goes to the company. ${s.fresh_basis ?? ""}`} />
        <Metric label="Offer for sale → sellers" value={crore(s.ofs_cr)}
          help={`Existing shareholders (promoters, PE/VC funds) sell their shares. The company gets nothing from this part. ${s.ofs_basis ?? ""}`} />
        <Metric label="OFS share of the issue" value={s.ofs_pct != null ? `${s.ofs_pct.toFixed(0)}%` : "–"}
          tone={s.ofs_pct >= 50 ? "orange" : undefined} />
        <Metric label="Total (estimate)" value={crore(s.total_cr)} />
      </MetricRow>
      {s.ofs_pct != null && <SplitBar ofsPct={s.ofs_pct} />}
      {est.length > 0 && (
        <Caption>
          The RHP gives only the number of shares for the {est.join(" and ")}, so the amount is estimated at ₹{s.price_used}{" "}
          per share (upper price band / issue price).
        </Caption>
      )}
      {o.flags?.length > 0 && (
        <Callout tone="amber" icon={<WarningAmber fontSize="small" />} title="Things to check">
          <BulletList items={o.flags} />
        </Callout>
      )}

      <SectionTitle>What the company will do with the fresh money (Objects of the Issue)</SectionTitle>
      {s.fresh_cr === 0 ? (
        <Typography>Nothing: there is no fresh issue, so the company itself raises no money in this IPO.</Typography>
      ) : !ob ? (
        <Alert severity="info">The Objects of the Issue table could not be read automatically — see the RHP.</Alert>
      ) : (
        <>
          <SimpleTable rows={ob.rows} cols={[
            { key: "object", label: "Use", search: true, searchLabel: "use of money" },
            { key: "category", label: "Type", search: true, searchLabel: "type" },
            { key: "amount_cr", label: "₹ crore", align: "right",
              render: (r: Json) => (r.amount_cr == null ? "not fixed yet" : r.amount_cr.toFixed(1)) },
            { key: "pct", label: "% of fresh issue", align: "right",
              render: (r: Json) => (r.amount_cr && s.fresh_cr ? `${((100 * r.amount_cr) / s.fresh_cr).toFixed(0)}%` : "–") },
            { key: "page", label: "Source", render: (r: Json) => `RHP p.${r.page}` },
          ]} />
          {split.length > 0 && (
            <BarChart height={60 + 40 * split.length} layout="horizontal" hideLegend
              yAxis={[{ scaleType: "band", data: split.map(([k]) => k), width: 200,
                colorMap: { type: "ordinal", values: split.map(([k]) => k), colors } }]}
              xAxis={[{ min: 0, valueFormatter: (v: number) => `${v}%` }]}
              series={[{ data: split.map(([, v]) => v), label: "Share of fresh issue", valueFormatter: (v) => (v == null ? "" : `${v.toFixed(0)}%`) }]}
              margin={{ left: 10, right: 20, top: 10, bottom: 10 }} />
          )}
        </>
      )}
      <Caption>
        “General corporate purposes” is fixed only in the final prospectus and can be up to 25% of the fresh issue.
        Repaying debt strengthens the balance sheet; capex / expansion funds growth; a large offer for sale means existing
        owners are cashing out. Read automatically — check against the RHP.
      </Caption>
    </>
  );
}
