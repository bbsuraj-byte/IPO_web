import { useState } from "react";
import { Alert, Button, Stack, Typography } from "@mui/material";
import { BarChart } from "@mui/x-charts/BarChart";
import PictureAsPdf from "@mui/icons-material/PictureAsPdf";
import { useApi, type Json } from "../../../api";
import { SimpleTable } from "../../../components/SimpleTable";
import { Callout, Caption, ErrorBox, Loading, Metric, MetricRow, SectionTitle, useTones } from "../../../components/ui";
import type { Tone } from "../../../theme";
import AnchorHistory from "../AnchorHistory";
import type { TabProps } from "./types";

const DOC_LABEL: Record<string, string> = {
  parsed: "✅ read from the official NSE report (rows reconciled)",
  ocr: "⚠️ scanned report read by OCR — names/% only, check the PDF",
  needs_manual: "✍️ report could not be read — enter rows under Data entry",
  not_published: "— no anchor report on NSE yet",
  error: "❌ download error",
};
const TYPE_LABEL: Record<string, string> = { watchlist: "⭐ watchlist", proven: "✔ proven", reputed: "🏛 reputed", other: "other" };
const TYPE_TONE: Record<string, Tone | undefined> = { watchlist: "amber", proven: "green", reputed: "violet", other: undefined };

export default function AnchorsTab({ ipoId }: TabProps) {
  const t = useTones();
  const [pick, setPick] = useState<number | null>(null);
  const { data, isLoading, error } = useApi<Json>(`/api/ipos/${ipoId}/anchors`);
  if (isLoading) return <Loading />;
  if (error || !data) return <ErrorBox error={error} />;
  const doc = data.document;
  const docLine = doc && (
    <Stack direction={{ xs: "column", sm: "row" }} spacing={1.5} sx={{ alignItems: { sm: "center" }, mb: 2 }}>
      <Typography variant="body2" color="text.secondary">Anchor report: {DOC_LABEL[doc.status] ?? doc.status}</Typography>
      {doc.has_pdf && (
        <Button size="small" variant="outlined" startIcon={<PictureAsPdf />} href={`/api/ipos/${ipoId}/anchor.pdf`} target="_blank">
          Original anchor allocation PDF
        </Button>
      )}
    </Stack>
  );
  if (!data.available)
    return (
      <>
        {docLine}
        <Alert severity="info">
          No anchor data yet. Anchors are allotted one working day before the IPO opens; the daily check fetches the NSE
          report automatically.
        </Alert>
      </>
    );

  const s = data.summary;
  const allocs = [...(s.allocs as Json[])].sort((a, b) => (b.allocation_percent ?? -1) - (a.allocation_percent ?? -1));
  const top = allocs.filter((a) => a.allocation_percent != null).slice(0, 15).reverse();
  const typeColor = (ty: string) => (ty === "other" ? t.blue.solid : t[TYPE_TONE[ty] ?? "grey"].solid);
  const picked = pick != null ? allocs[pick] : null;

  return (
    <>
      {docLine}
      <MetricRow min={150}>
        <Metric label="Anchors" value={s.count} />
        <Metric label="Anchor book" value={data.book_cr ? `₹${data.book_cr.toFixed(0)} cr` : "n/a (OCR)"} />
        <Metric label="Trusted share" value={`${s.share_trusted.toFixed(0)}%`} />
        <Metric label="⭐ Watchlist" value={`${s.watch_ids.length} · ${s.share_watch.toFixed(0)}%`} />
        <Metric label="✔ Proven anchors" value={`${s.share_proven.toFixed(0)}%`} />
      </MetricRow>
      <Caption>
        Shares are {s.basis}. Trusted = ⭐ your watchlist + ✔ proven anchors (≥{data.proven_min_ipos} earlier IPOs, ≥
        {data.proven_min_hit_rate}% listed positive) + 🏛 reputed institutions (editable list in config.py). Reputed
        share: {s.share_reputed.toFixed(0)}%.
      </Caption>
      {data.watch.length ? (
        <Callout tone="amber">
          {data.watch.map((w: Json) => (
            <div key={w.investor_id}>
              ⭐ <b>{w.name}</b>{w.pct ? ` — ${w.pct.toFixed(2)}% of book` : ""} ·{" "}
              {w.metrics.with_listing_result
                ? `${w.metrics.with_listing_result} earlier IPOs, ${w.metrics.hit_rate_pct}% positive, avg ${w.metrics.avg_listing_return_pct}%`
                : "no earlier record"}
            </div>
          ))}
        </Callout>
      ) : (
        <Alert severity="info" sx={{ my: 1 }}>None of your watchlist investors is in this anchor book.</Alert>
      )}
      {s.proven_names?.length > 0 && (
        <Typography variant="body2" sx={{ my: 1.5 }}>
          ✔ <b>Proven anchors in this book:</b> {s.proven_names.slice(0, 12).join("; ")}
        </Typography>
      )}
      {top.length > 0 && (
        <>
          <SectionTitle>Largest anchors (% of anchor book)</SectionTitle>
          <BarChart height={Math.max(240, 30 * top.length + 50)} layout="horizontal" hideLegend
            yAxis={[{ scaleType: "band", data: top.map((a) => String(a.disclosed_investor_name).slice(0, 42)), width: 290,
              tickLabelStyle: { fontSize: 11 },
              colorMap: { type: "ordinal", values: top.map((a) => String(a.disclosed_investor_name).slice(0, 42)),
                colors: top.map((a) => typeColor(a.type)) } }]}
            series={[{ data: top.map((a) => a.allocation_percent), label: "% of anchor book",
              valueFormatter: (v) => (v == null ? "" : `${v.toFixed(2)}%`) }]}
            margin={{ left: 10, right: 20, top: 10, bottom: 10 }} />
        </>
      )}
      <Typography variant="body2" sx={{ mt: 1 }}>👆 <b>Click an anchor</b> to see every IPO it anchored and the listing gains.</Typography>
      <SimpleTable rows={allocs} maxHeight={480} itemLabel="anchors" selected={pick} onRowClick={(_r, i) => setPick(i)}
        rowTone={(r) => TYPE_TONE[r.type as string]}
        cols={[
          { key: "type", label: "Type", render: (r) => TYPE_LABEL[r.type as string], search: (r) => TYPE_LABEL[r.type as string], searchLabel: "type" },
          { key: "disclosed_investor_name", label: "Investor (as disclosed)", search: true, searchLabel: "investor name" },
          { key: "allocation_amount", label: "Amount ₹ cr", align: "right",
            render: (r) => (r.allocation_amount ? (Number(r.allocation_amount) / 1e7).toFixed(2) : "–") },
          { key: "allocation_percent", label: "% of book", align: "right",
            render: (r) => (r.allocation_percent != null ? Number(r.allocation_percent).toFixed(2) : "–") },
          { key: "verification_status", label: "Data quality", search: true, searchLabel: "data quality" },
        ]} />
      {picked && (
        <AnchorHistory key={pick} name={picked.disclosed_investor_name}
          investorId={picked.is_watch ? picked.normalized_investor_id : null}
          title={picked.is_watch ? `⭐ ${picked.canonical_display_name}` : picked.disclosed_investor_name}
          onClose={() => setPick(null)} />
      )}
    </>
  );
}
