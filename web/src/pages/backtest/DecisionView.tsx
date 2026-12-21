import { Alert } from "@mui/material";
import { useApi, type Json } from "../../api";
import { SimpleTable } from "../../components/SimpleTable";
import { BandChip, Caption, ErrorBox, Gain, Loading, Metric, MetricRow, SectionTitle } from "../../components/ui";
import { shortDate, times, when } from "../../format";
import { BandSummaryTable } from "./BandSummary";

const corr = (v: number | null | undefined) => (v == null ? "–" : `${v >= 0 ? "+" : ""}${v.toFixed(2)}`);

/** "Decision time" view: the score as you'd have seen it on the last bidding afternoon. */
export default function DecisionView() {
  const { data, isLoading, error } = useApi<Json>("/api/backtest/decision");
  if (isLoading) return <Loading label="Scoring each IPO at decision time…" />;
  if (error || !data) return <ErrorBox error={error} />;
  const need = data.need as number;
  return (
    <>
      <Caption>
        Collected by the 3:30 PM scheduled run (or the 🔄 Update subscription only button) on the last bidding day. The
        PC must be on at that time.
      </Caption>
      {!data.available ? (
        <Alert severity="info">
          No listed IPOs with last-afternoon figures yet. This fills up by itself; about {need} IPOs are needed before the
          bands mean much (2–3 months).
        </Alert>
      ) : (
        <>
          {data.n < need && (
            <Alert severity="warning" sx={{ mb: 1.5 }}>
              Only {data.n} IPO(s) so far — about {need} needed before trusting these bands.
            </Alert>
          )}
          <BandSummaryTable rows={data.summary} />
          <MetricRow min={260}>
            <Metric label="Band unchanged between decision time and close" value={`${data.band_unchanged_pct.toFixed(0)}%`}
              help="Low = the last-hour bids often change the picture, so the 3:30 PM band is less certain." />
          </MetricRow>
          <SectionTitle sx={{ fontSize: 15 }}>
            Closing-day trend test — does the QIB jump on the last day (up to decision time) tell you more than the QIB
            level alone?
          </SectionTitle>
          {data.trend.n < data.trend_min ? (
            <Caption>
              {data.trend.n} IPO(s) with a trend so far; the comparison appears at {data.trend_min}+ (trust it at {need}+).
              Collected by the hourly subscription task.
            </Caption>
          ) : (
            <>
              <MetricRow min={240}>
                <Metric label="QIB level at decision time ↔ listing return" value={corr(data.trend.level_corr)} />
                <Metric label="QIB jump today ↔ listing return" value={corr(data.trend.jump_corr)} />
              </MetricRow>
              <Caption>
                Rank correlation on {data.trend.n} IPOs (1 = perfect order, 0 = no link). If the jump is close to or above
                the level, the trend is worth adding to the score.
              </Caption>
            </>
          )}
          <SimpleTable rows={data.rows} itemLabel="IPOs" cols={[
            { key: "company_name", label: "IPO", search: true, searchLabel: "IPO" },
            { key: "symbol", label: "Symbol", search: true },
            { key: "listing_date", label: "Listed", render: (r) => shortDate(r.listing_date as string) },
            { key: "figures_as_of", label: "Figures as of", render: (r) => when(r.figures_as_of as string) },
            { key: "normalized_score", label: "Score", align: "right",
              render: (r) => (r.normalized_score == null ? "–" : (r.normalized_score as number).toFixed(0)) },
            { key: "band", label: "Band at decision", render: (r) => <BandChip band={r.band as string} />, search: true },
            { key: "final_band", label: "Final band", render: (r) => <BandChip band={r.final_band as string} /> },
            { key: "qib_prev_day_close", label: "QIB prev. close", align: "right", render: (r) => times(r.qib_prev_day_close as number) },
            { key: "qib_at_decision", label: "QIB at decision", align: "right", render: (r) => times(r.qib_at_decision as number) },
            { key: "qib_jump_today", label: "QIB jump today", align: "right", render: (r) => times(r.qib_jump_today as number) },
            { key: "qib_pace_per_hour", label: "QIB pace /h", align: "right", render: (r) => times(r.qib_pace_per_hour as number) },
            { key: "qib_final", label: "QIB final", align: "right", render: (r) => times(r.qib_final as number) },
            { key: "listing_day_return_percent", label: "Listing %", align: "right",
              render: (r) => <Gain v={r.listing_day_return_percent as number} /> },
          ]} />
        </>
      )}
    </>
  );
}
