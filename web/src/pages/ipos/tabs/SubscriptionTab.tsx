import { Alert, Typography } from "@mui/material";
import { LineChart } from "@mui/x-charts/LineChart";
import { useApi, type Json } from "../../../api";
import { SimpleTable } from "../../../components/SimpleTable";
import { Caption, ErrorBox, Loading, Metric, MetricRow, SectionTitle, useChartColors } from "../../../components/ui";
import { times, when } from "../../../format";
import type { TabProps } from "./types";

const CATS = [
  { key: "qib", label: "QIB" },
  { key: "bhni", label: "Big HNI" },
  { key: "shni", label: "Small HNI" },
  { key: "retail", label: "Retail" },
  { key: "total", label: "Total" },
];

function TimeLines({ points, keys }: { points: Json[]; keys: { key: string; label: string }[] }) {
  const colors = useChartColors();
  const num = (v: unknown) => (v == null || v === "" ? null : Number(v));
  const dates = points.map((p) => new Date(p.timestamp));
  const spanDays = dates.length ? (dates[dates.length - 1].getTime() - dates[0].getTime()) / 86_400_000 : 0;
  // axis ticks stay short (time of day for one or two days, otherwise the date); tooltips show both
  const tick: Intl.DateTimeFormatOptions = spanDays <= 2
    ? { hour: "2-digit", minute: "2-digit", hour12: false }
    : { day: "2-digit", month: "short" };
  const full: Intl.DateTimeFormatOptions = { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit", hour12: false };
  return (
    <LineChart height={300}
      xAxis={[{ scaleType: "time", data: dates, tickNumber: 7, ...(spanDays > 2 ? { tickMinStep: 86_400_000 } : {}),
        valueFormatter: (d: Date, ctx: { location: string }) => d.toLocaleString("en-IN", ctx.location === "tick" ? tick : full) }]}
      yAxis={[{ valueFormatter: (v: number) => `${v}×` }]}
      series={keys.map((k, i) => ({ data: points.map((p) => num(p[k.key])), label: k.label, color: colors[i],
        connectNulls: true, showMark: true, valueFormatter: (v: number | null) => (v == null ? "" : `${v.toFixed(2)}×`) }))}
      margin={{ left: 0, right: 20, top: 10, bottom: 0 }} />
  );
}

export default function SubscriptionTab({ ipoId }: TabProps) {
  const { data, isLoading, error } = useApi<Json>(`/api/ipos/${ipoId}/subscription`);
  if (isLoading) return <Loading />;
  if (error || !data) return <ErrorBox error={error} />;
  const snaps = data.snapshots as Json[];
  if (!snaps.length) return <Alert severity="info">No subscription data yet (NSE publishes it while bidding is open, 10 AM–5 PM).</Alert>;
  const last = snaps[snaps.length - 1];
  const tr = data.trend;

  return (
    <>
      <MetricRow min={140}>
        {CATS.map((c) => <Metric key={c.key} label={c.label} value={times(last[c.key])} />)}
      </MetricRow>
      <Caption>As of {when(last.timestamp)} ({last.source})</Caption>

      <SectionTitle>Closing-day trend ({data.close_date})</SectionTitle>
      {!tr ? (
        <Caption>
          Shown on the last bidding day, from the hourly subscription updates (weekdays 10:50 AM – 3:50 PM, just after
          NSE's refreshes). No figures for the close date yet.
        </Caption>
      ) : (
        <>
          <Typography variant="body2" sx={{ mb: 1.5 }}>{tr.summary}</Typography>
          <MetricRow min={160}>
            {Object.entries(tr.cats as Record<string, Json>).map(([k, v]) => (
              <Metric key={k} label={`${k} (prev. day ${times(v.prev_close)})`} value={times(v.now)}
                sub={v.jump_today ? `${v.jump_today.toFixed(1)}× jump on last day` : undefined}
                help={v.per_hour_recent == null ? undefined : `Latest pace: ${v.per_hour_recent >= 0 ? "+" : ""}${v.per_hour_recent.toFixed(2)}× per hour`} />
            ))}
          </MetricRow>
          {tr.points?.length > 1 && (
            <TimeLines points={tr.points} keys={[{ key: "QIB", label: "QIB" }, { key: "Big HNI", label: "Big HNI" },
              { key: "Retail", label: "Retail" }, { key: "Total", label: "Total" }]} />
          )}
          <Caption>
            Indicator only, not part of the score: a steep QIB / big-HNI rise in the afternoon usually means institutions
            are still coming in and the final figure will be much higher than now.
          </Caption>
        </>
      )}

      <SectionTitle>All days</SectionTitle>
      {snaps.length > 1 && <TimeLines points={snaps} keys={CATS.filter((c) => c.key !== "shni")} />}
      <SimpleTable rows={[...snaps].reverse()} maxHeight={420} itemLabel="snapshots" cols={[
        { key: "timestamp", label: "Time", render: (r) => when(r.timestamp), search: (r) => when(r.timestamp), searchLabel: "date/time" },
        ...CATS.map((c) => ({ key: c.key, label: c.label, align: "right" as const, render: (r: Json) => times(r[c.key]) })),
        { key: "employee", label: "Employee", align: "right", render: (r) => times(r.employee) },
        { key: "source", label: "Source", search: true, searchLabel: "source" },
      ]} />
    </>
  );
}
