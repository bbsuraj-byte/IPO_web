import { Alert, Typography } from "@mui/material";
import { BarChart } from "@mui/x-charts/BarChart";
import { useApi, type Expected, type Json } from "../../../api";
import { SimpleTable } from "../../../components/SimpleTable";
import { Caption, ErrorBox, Gain, Loading, Metric, MetricRow, SectionTitle, useTones } from "../../../components/ui";
import { crore, shortDate, shortName, signedPct, times } from "../../../format";
import type { TabProps } from "./types";

export default function SimilarTab({ ipoId }: TabProps) {
  const t = useTones();
  const { data, isLoading, error } = useApi<Json>(`/api/ipos/${ipoId}/similar`);
  if (isLoading) return <Loading label="Comparing with past IPOs…" />;
  if (error || !data) return <ErrorBox error={error} />;
  if (!data.available)
    return (
      <Alert severity="info">
        No subscription figures yet. Similar IPOs are found from the subscription pattern (QIB, big HNI, retail) and
        issue size.
      </Alert>
    );
  const e: Expected | null = data.expected;
  const et = data.expected_test;
  const st = data.similar_test;
  const s = data.summary;
  const th = data.this;
  const nb = [...(data.neighbours as Json[])];
  const sorted = [...nb].sort((a, b) => a.ret - b.ret);

  return (
    <>
      {e && (
        <>
          <SectionTitle sx={{ mt: 0 }}>🎯 Expected listing gain</SectionTitle>
          <MetricRow>
            <Metric label="Estimate" value={signedPct(e.estimate)} help="Average of the formula and the similar IPOs' median."
              tone={e.estimate >= 10 ? "green" : e.estimate >= 0 ? "amber" : "red"} />
            <Metric label="Likely range" value={`${signedPct(e.low, 0)} to ${signedPct(e.high, 0)}`}
              help="About 2 in 3 past IPOs listed inside the range." />
            <Metric label="Chance of profit" value={`${(e.p_profit * 100).toFixed(0)}%`} sub={e.odds} />
            {e.actual !== null ? (
              <Metric label="Actual" value={signedPct(e.actual)} sub={e.inside ? "inside the range" : "outside the range"}
                tone={e.actual > 0 ? "green" : e.actual < 0 ? "red" : undefined} />
            ) : (
              <Metric label="Formula / similar median"
                value={e.formula != null && e.similar_median != null
                  ? `${signedPct(e.formula, 0)} / ${signedPct(e.similar_median, 0)}` : "–"} />
            )}
          </MetricRow>
          <Caption>
            How it's made: (1) a formula fitted on past IPOs: listing gain from QIB, big HNI and retail subscription and
            issue size; (2) the median gain of the similar IPOs below. The estimate is their average. Only IPOs that
            listed before are used.
            {et && <> Tested in time order on {et.n} past IPOs: right about gain or loss {(et.direction * 100).toFixed(0)}% of
              the time, typical miss ±{et.mae.toFixed(0)} points (guessing the average: ±{et.mae_naive.toFixed(0)}),{" "}
              {(et.in_range * 100).toFixed(0)}% listed inside the range.</>}
          </Caption>
        </>
      )}

      <SectionTitle>🔍 Similar past IPOs</SectionTitle>
      <Typography variant="body2" sx={{ mb: 1.5 }}>
        <b>This IPO</b> ({data.final ? "final figures" : `figures as of ${data.as_of.slice(0, 16).replace("T", " ")}`}):
        QIB {times(th.qib)} · big HNI {times(th.bhni)} · retail {times(th.retail)} · total {times(th.total)}
        {th.size ? ` · issue ${crore(th.size)}` : ""}
      </Typography>
      {!data.final && (
        <Alert severity="warning" sx={{ mb: 2 }}>
          Bidding is still open, so these figures are partial (big investors bid mostly on the last day). Past IPOs are
          compared on their final figures: read this as “if it closed at today's figures”.
        </Alert>
      )}
      <MetricRow>
        <Metric label="Listed in profit" value={`${s.in_profit} of ${s.n}`} />
        <Metric label="Median listing gain" value={signedPct(s.median)} />
        <Metric label="Range" value={`${signedPct(s.low, 0)} to ${signedPct(s.high, 0)}`} />
        <Metric label="Match quality" value={s.match}
          help="How close the pattern is on average: close ≈ each figure within about 2× of this IPO's; rough = up to about 4×; weak = treat with care." />
      </MetricRow>
      <SimpleTable rows={nb} itemLabel="IPOs" cols={[
        { key: "company_name", label: "IPO", render: (r) => shortName(r.company_name), search: true, searchLabel: "IPO" },
        { key: "close_date", label: "Closed", render: (r) => shortDate(r.close_date), search: (r) => shortDate(r.close_date), searchLabel: "close date" },
        { key: "issue_size_cr", label: "Size", align: "right", render: (r) => crore(r.issue_size_cr) },
        { key: "qib", label: "QIB", align: "right", render: (r) => times(r.qib) },
        { key: "bhni", label: "Big HNI", align: "right", render: (r) => times(r.bhni) },
        { key: "retail", label: "Retail", align: "right", render: (r) => times(r.retail) },
        { key: "total", label: "Total", align: "right", render: (r) => times(r.total) },
        { key: "ret", label: "Listing gain", align: "right", render: (r) => <Gain v={r.ret} /> },
        { key: "similarity", label: "Similarity", align: "right", render: (r) => `${r.similarity}%` },
      ]} />
      <BarChart height={70 + 34 * sorted.length} layout="horizontal" hideLegend
        yAxis={[{ scaleType: "band", data: sorted.map((r) => shortName(r.company_name)), width: 190 }]}
        xAxis={[{ colorMap: { type: "piecewise", thresholds: [0], colors: [t.red.solid, t.green.solid] } }]}
        series={[{ data: sorted.map((r) => r.ret), label: "Listing-day gain",
          valueFormatter: (v) => (v == null ? "" : signedPct(v)) }]}
        margin={{ left: 10, right: 20, top: 10, bottom: 10 }} />
      <Caption>
        The {data.k} listed IPOs with the closest QIB / big-HNI / retail subscription and issue size (log scale). A
        reference from history, not a prediction; market mood on listing day can change the result.
        {st && <> Tested on {st.n} past IPOs (each using only IPOs listed before it): the median of similar IPOs ranks
          actual listing gains with correlation {st.corr >= 0 ? "+" : ""}{st.corr.toFixed(2)}, and {st.inside.toFixed(0)}%
          listed inside the similar IPOs' range.</>}
      </Caption>
    </>
  );
}
