import { Alert, Link, Typography } from "@mui/material";
import { BarChart } from "@mui/x-charts/BarChart";
import WarningAmber from "@mui/icons-material/WarningAmber";
import { useApi, type Json } from "../../../api";
import { SimpleTable } from "../../../components/SimpleTable";
import { BulletList, Callout, Caption, ErrorBox, Loading, Metric, MetricRow, SectionTitle } from "../../../components/ui";
import { crore, fmtNum, pct } from "../../../format";
import type { TabProps } from "./types";

const ORDER = ["revenue", "total_income", "ebitda", "ebitda_margin", "pat", "pat_margin", "eps", "cfo",
  "net_worth", "borrowings", "net_debt", "debt_equity", "ronw", "roce"];
const BAR_COLORS = { revenue: "#3B82F6", pat: "#F97316", cfo: "#22A06B" };

export function RhpLink({ symbol, hint }: { symbol?: string | null; hint: string }) {
  if (!symbol) return null;
  return (
    <Typography variant="body2" sx={{ mt: 1 }}>
      <Link href={`https://nsearchives.nseindia.com/content/ipo/RHP_${symbol}.zip`} target="_blank" rel="noreferrer">
        Open the RHP (prospectus)
      </Link>{" "}
      — {hint}
    </Typography>
  );
}

export default function FinancialsTab({ ipoId }: TabProps) {
  const { data: f, isLoading, error } = useApi<Json>(`/api/ipos/${ipoId}/financials`);
  if (isLoading) return <Loading />;
  if (error || !f) return <ErrorBox error={error} />;
  if (!f.available)
    return (
      <>
        <Alert severity="info">No financials yet: {f.why}.</Alert>
        <RhpLink symbol={f.symbol} hint="see Summary of financial information / Restated financial information." />
      </>
    );

  const per: string[] = f.periods;
  const m = f.metrics as Record<string, { values: (number | null)[]; page?: number }>;
  const fy = [per.length - 3, per.length - 2, per.length - 1].filter((i) => i >= 0);
  const latest = fy[0];
  const val = (k: string, i: number) => m[k]?.values?.[i] ?? null;
  const delta = (k: string) => {
    const a = val(k, latest), b = val(k, latest + 1);
    if (a == null || b == null || b <= 0) return undefined;
    const d = 100 * (a / b - 1);
    return `${d > 0 ? "+" : ""}${d.toFixed(0)}% vs ${per[latest + 1]}`;
  };
  const de = val("debt_equity", latest);
  const years = [...fy].reverse();
  const series = (["revenue", "pat", "cfo"] as const)
    .filter((k) => m[k])
    .map((k) => ({
      data: years.map((i) => val(k, i)),
      label: { revenue: "Revenue", pat: "Profit after tax", cfo: "Cash from operations" }[k],
      color: BAR_COLORS[k],
      valueFormatter: (v: number | null) => (v == null ? "" : `₹${fmtNum(v, 1)} cr`),
    }));

  const fmt = (k: string, v: number | null) => {
    if (v == null) return "–";
    if (k.endsWith("margin") || k === "ronw" || k === "roce") return `${v.toFixed(2)}%`;
    if (k === "eps") return `₹${fmtNum(v, 2)}`;
    if (k === "debt_equity") return `${v.toFixed(2)}x`;
    return fmtNum(v, 2);
  };
  const table = ORDER.filter((k) => m[k]).map((k) => {
    const row: Record<string, string> = { item: f.labels[k] ?? k };
    per.forEach((p, i) => { row[p] = fmt(k, val(k, i)); });
    row.source = m[k].page ? `RHP p.${m[k].page}` : "calculated";
    return row;
  });
  const part = per.filter((p) => !p.startsWith("FY"));

  return (
    <>
      <SectionTitle sx={{ mt: 0 }}>Last 3 fiscal years — latest full year {per[latest]}</SectionTitle>
      <MetricRow>
        <Metric label={`Revenue ${per[latest]}`} value={crore(val("revenue", latest))} sub={delta("revenue")} />
        <Metric label={`Profit (PAT) ${per[latest]}`} value={crore(val("pat", latest))} sub={delta("pat")} />
        <Metric label="PAT margin" value={pct(val("pat_margin", latest))} />
        <Metric label="Revenue growth / yr" value={f.revenue_cagr_2y != null ? `${f.revenue_cagr_2y > 0 ? "+" : ""}${f.revenue_cagr_2y.toFixed(1)}%` : "–"}
          help={`Compound annual growth ${per[per.length - 1]} → ${per[latest]}`} />
        <Metric label="Return on net worth" value={pct(val("ronw", latest))} />
        <Metric label="Debt / equity" value={de != null ? `${de.toFixed(2)}x` : "–"} />
      </MetricRow>
      <MetricRow>
        <Metric label={`Cash from operations ${per[latest]}`} value={crore(val("cfo", latest))} sub={delta("cfo")}
          help="Net cash generated from operating activities (restated cash flow statement)." />
        <Metric label="Cash conversion (3 yrs)" value={f.cash_conversion_3y != null ? `${f.cash_conversion_3y.toFixed(0)}%` : "–"}
          help="Operating cash flow ÷ profit after tax, summed over the last 3 fiscal years. Around 80–100%+ is healthy; well below 50% means profit is tied up in receivables or inventory, or comes from non-cash items." />
      </MetricRow>
      {f.lender && (
        <Alert severity="info" sx={{ mb: 1 }}>
          🏦 Lender (bank / NBFC): loans given out count as operating cash flow, so negative cash from operations is
          normal while the loan book grows. Cash checks are skipped.
        </Alert>
      )}
      {f.flags?.length ? (
        <Callout tone="amber" icon={<WarningAmber fontSize="small" />} title="Things to check">
          <BulletList items={f.flags} />
        </Callout>
      ) : (
        <Alert severity="success" sx={{ my: 1 }}>No warning signs in the 3-year numbers (profit, growth, debt).</Alert>
      )}

      {series.length > 0 && (
        <>
          <SectionTitle>Revenue, profit and operating cash flow (₹ crore, full fiscal years)</SectionTitle>
          <BarChart height={320} xAxis={[{ scaleType: "band", data: years.map((i) => per[i]) }]} series={series}
            borderRadius={4} margin={{ left: 10, right: 10, top: 10, bottom: 10 }} />
        </>
      )}
      <SimpleTable rows={table} cols={[
        { key: "item", label: "Item", search: true, searchLabel: "item" },
        ...per.map((p) => ({ key: p, label: p, align: "right" as const })),
        { key: "source", label: "Source", search: true, searchLabel: "source" },
      ]} />
      <Caption>
        Amounts in ₹ crore (converted from the ₹ lakh / ₹ million used in the prospectus).{" "}
        {part.length > 0 && <><b>{part.join(", ")}</b> is a part-year, so don't compare it directly with full years. </>}
        Read automatically from the RHP's restated financials and KPI tables — check important numbers against the RHP
        page shown in Source. 'calculated' = derived from the other rows.
      </Caption>
    </>
  );
}
