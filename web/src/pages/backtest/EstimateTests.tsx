import type { ReactNode } from "react";
import { Accordion, AccordionDetails, AccordionSummary, Alert, Typography } from "@mui/material";
import ExpandMore from "@mui/icons-material/ExpandMore";
import { useApi, type Json } from "../../api";
import { SimpleTable, type Col } from "../../components/SimpleTable";
import { BandChip, Caption, ErrorBox, Gain, Loading, Metric, MetricRow, SectionTitle } from "../../components/ui";
import { shortDate, signedPct } from "../../format";

type R = Record<string, Json>;
const n1 = (v: number | null | undefined, d = 1) => (v == null ? "–" : v.toFixed(d));

export function Expander({ title, children }: { title: ReactNode; children: ReactNode }) {
  return (
    <Accordion disableGutters variant="outlined" sx={{ borderRadius: 3, "&:before": { display: "none" }, my: 1 }}>
      <AccordionSummary expandIcon={<ExpandMore />}><Typography sx={{ fontWeight: 600 }}>{title}</Typography></AccordionSummary>
      <AccordionDetails>{children}</AccordionDetails>
    </Accordion>
  );
}

function bucketCols(first: string, extremes: boolean): Col<R>[] {
  const cols: Col<R>[] = [
    { key: "bucket", label: first },
    { key: "ipos", label: "IPOs", align: "right" },
    { key: "in_profit_pct", label: "Listed in profit %", align: "right" },
    { key: "avg", label: "Avg actual gain %", align: "right", render: (r) => <Gain v={r.avg} /> },
    { key: "median", label: "Median actual gain %", align: "right", render: (r) => <Gain v={r.median} /> },
  ];
  if (extremes) cols.push(
    { key: "worst", label: "Worst %", align: "right", render: (r) => <Gain v={r.worst} /> },
    { key: "best", label: "Best %", align: "right", render: (r) => <Gain v={r.best} /> },
  );
  return cols;
}

const ipoCol: Col<R> = { key: "company_name", label: "IPO", search: true, searchLabel: "IPO" };
const closeCol: Col<R> = { key: "close_date", label: "Closed", render: (r) => shortDate(r.close_date) };
const actualCol: Col<R> = { key: "actual", label: "Actual %", align: "right", render: (r) => <Gain v={r.actual} /> };

export function ExpectedTest() {
  const { data, isLoading, error } = useApi<Json>("/api/backtest/expected-test");
  const et = data?.result;
  return (
    <>
      <SectionTitle>Test: “Expected listing gain” estimate</SectionTitle>
      {isLoading ? <Loading label="Testing the estimate on past IPOs…" /> : error ? <ErrorBox error={error} /> : !et ? (
        <Alert severity="info">Not enough listed IPOs yet (each test needs 30+ IPOs that listed before it).</Alert>
      ) : (
        <>
          <MetricRow>
            <Metric label="IPOs tested" value={et.n} />
            <Metric label="Right about gain or loss" value={`${(et.direction * 100).toFixed(0)}%`} />
            <Metric label="Typical miss" value={`±${et.mae.toFixed(0)} pts`}
              help={`Guessing the average every time: ±${et.mae_naive.toFixed(0)}`} />
            <Metric label="Listed inside the likely range" value={`${(et.in_range * 100).toFixed(0)}%`} />
          </MetricRow>
          <SimpleTable rows={et.buckets} cols={bucketCols("Estimate band", true)} itemLabel="bands" />
          <Caption>
            Each past IPO is estimated only from IPOs that had listed before it closed. Uses final subscription figures,
            so it is a little optimistic compared with deciding at 3:30 PM.
          </Caption>
          <Expander title="Every tested IPO">
            <SimpleTable rows={et.frame} itemLabel="IPOs" cols={[
              ipoCol, closeCol,
              { key: "estimate", label: "Estimate %", align: "right", render: (r) => signedPct(r.estimate) },
              { key: "low", label: "Low %", align: "right", render: (r) => signedPct(r.low) },
              { key: "high", label: "High %", align: "right", render: (r) => signedPct(r.high) },
              { key: "p_profit", label: "Chance of profit", align: "right", render: (r) => `${Math.round(r.p_profit * 100)}%` },
              actualCol,
            ]} />
          </Expander>
        </>
      )}
    </>
  );
}

export function SimilarTest() {
  const { data, isLoading, error } = useApi<Json>("/api/backtest/similar-test");
  const st = data?.result;
  return (
    <>
      <SectionTitle>Test: “Similar past IPOs” estimate</SectionTitle>
      {isLoading ? <Loading label="Testing similar-IPO estimates…" /> : error ? <ErrorBox error={error} /> : !st ? (
        <Alert severity="info">Not enough listed IPOs yet (each test needs 20+ IPOs that listed before it).</Alert>
      ) : (
        <>
          <MetricRow>
            <Metric label="IPOs tested" value={st.n} />
            <Metric label="Rank correlation with actual gain" value={`${st.corr >= 0 ? "+" : ""}${st.corr.toFixed(2)}`} />
            <Metric label="Listed inside the similar IPOs' range" value={`${st.inside.toFixed(0)}%`} />
          </MetricRow>
          <SimpleTable rows={st.buckets} cols={bucketCols("Similar IPOs' median gain", false)} itemLabel="bands" />
          <Caption>
            Each past IPO is compared only with IPOs that had listed before it closed — what the panel would have shown
            you at the time. Uses final subscription figures, so like the main backtest it is a little optimistic
            compared with deciding at 3:30 PM.
          </Caption>
          <Expander title="Every tested IPO">
            <SimpleTable rows={st.frame} itemLabel="IPOs" cols={[
              ipoCol, closeCol,
              { key: "estimate_median", label: "Similar median %", align: "right", render: (r) => signedPct(r.estimate_median) },
              { key: "estimate_low", label: "Low %", align: "right", render: (r) => signedPct(r.estimate_low) },
              { key: "estimate_high", label: "High %", align: "right", render: (r) => signedPct(r.estimate_high) },
              { key: "similar_in_profit", label: "Similar in profit", align: "right" },
              { key: "match", label: "Match", search: true },
              actualCol,
            ]} />
          </Expander>
        </>
      )}
    </>
  );
}

const yesNo = (v: boolean | null | undefined) => (v == null ? "–" : v ? "yes" : "no");

export function ChecksTest() {
  const { data, isLoading, error } = useApi<Json>("/api/backtest/checks");
  return (
    <>
      <SectionTitle>Test: cash-flow and OFS checks (not in the score yet)</SectionTitle>
      <Caption>
        For listed IPOs whose prospectus was read, each check splits them into flagged / not flagged. <b>vs band</b> =
        listing return minus the average return of IPOs in the same score band: it shows whether a check tells you
        something the score doesn't already. A check should earn points only when both sides have enough IPOs and the
        flagged side is clearly worse vs band.
      </Caption>
      {isLoading ? <Loading /> : error ? <ErrorBox error={error} /> : !data?.available ? (
        <Alert severity="info">No listed IPOs with a prospectus read yet.</Alert>
      ) : (
        <>
          <SimpleTable rows={data.summary as R[]} itemLabel="checks" cols={[
            { key: "check", label: "Check", search: true },
            { key: "flagged", label: "Flagged", align: "right" },
            { key: "hit_rate_flagged_pct", label: "Hit rate % (flagged)", align: "right", render: (r) => n1(r.hit_rate_flagged_pct) },
            { key: "avg_return_flagged_pct", label: "Avg return % (flagged)", align: "right", render: (r) => <Gain v={r.avg_return_flagged_pct} /> },
            { key: "vs_band_flagged_pts", label: "vs band (flagged)", align: "right", render: (r) => <Gain v={r.vs_band_flagged_pts} suffix=" pts" /> },
            { key: "not_flagged", label: "Not flagged", align: "right" },
            { key: "hit_rate_not_flagged_pct", label: "Hit rate % (not)", align: "right", render: (r) => n1(r.hit_rate_not_flagged_pct) },
            { key: "avg_return_not_flagged_pct", label: "Avg return % (not)", align: "right", render: (r) => <Gain v={r.avg_return_not_flagged_pct} /> },
            { key: "vs_band_not_flagged_pts", label: "vs band (not)", align: "right", render: (r) => <Gain v={r.vs_band_not_flagged_pts} suffix=" pts" /> },
            { key: "verdict", label: "Verdict" },
          ]} />
          <Expander title={`IPOs in this test (${data.rows.length})`}>
            <SimpleTable rows={data.rows} itemLabel="IPOs" cols={[
              ipoCol,
              { key: "band", label: "Band", render: (r) => <BandChip band={r.band} />, search: true },
              { key: "listing_day_return_percent", label: "Listing %", align: "right", render: (r) => <Gain v={r.listing_day_return_percent} /> },
              { key: "vs_band", label: "vs band", align: "right", render: (r) => <Gain v={r.vs_band} suffix=" pts" /> },
              { key: "ofs_pct", label: "OFS %", align: "right", render: (r) => n1(r.ofs_pct, 0) },
              { key: "cash_conversion_3y", label: "Cash conv. 3y", align: "right", render: (r) => n1(r.cash_conversion_3y, 2) },
              { key: "ofs_75", label: "OFS ≥75%", render: (r) => yesNo(r.ofs_75) },
              { key: "ofs_100", label: "OFS 100%", render: (r) => yesNo(r.ofs_100) },
              { key: "debt_50", label: "Debt ≥50%", render: (r) => yesNo(r.debt_50) },
              { key: "cfo_neg_latest", label: "CFO neg. latest", render: (r) => yesNo(r.cfo_neg_latest) },
              { key: "cfo_neg_2of3", label: "CFO neg. 2 of 3", render: (r) => yesNo(r.cfo_neg_2of3) },
              { key: "cash_conv_low", label: "Cash conv. low", render: (r) => yesNo(r.cash_conv_low) },
            ]} />
          </Expander>
        </>
      )}
    </>
  );
}
