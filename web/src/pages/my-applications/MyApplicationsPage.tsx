import { useEffect, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { Box, Button, Card, Chip, Stack, Typography } from "@mui/material";
import Add from "@mui/icons-material/Add";
import { useApi, type Json } from "../../api";
import { SimpleTable, type Col } from "../../components/SimpleTable";
import {
  BandChip, Callout, Caption, ErrorBox, Gain, Loading, Metric, MetricRow, SectionTitle, useTones,
} from "../../components/ui";
import { dash, fmtNum, pct, rupees, shortDate, shortName, signedPct } from "../../format";
import type { Tone } from "../../theme";
import ApplicationDialog, { type AppRow } from "./ApplicationDialog";

const STATUS_TONE: Record<string, Tone> = {
  "Awaiting allotment": "violet",
  "Allotment not entered": "amber",
  "Allotted – awaiting listing": "blue",
  Holding: "blue",
  Sold: "green",
  "Not allotted": "grey",
  Withdrawn: "grey",
};

function StatusChip({ s }: { s: string }) {
  const t = useTones()[STATUS_TONE[s] ?? "grey"];
  return <Chip size="small" label={s} sx={{ bgcolor: t.bg, color: t.fg, border: 1, borderColor: t.border }} />;
}

/** ₹ amount in green / red. */
function Money({ v }: { v: number | null | undefined }) {
  const t = useTones();
  if (v == null || !Number.isFinite(v)) return <span>{dash}</span>;
  return (
    <Box component="span" sx={{ color: v > 0 ? t.green.fg : v < 0 ? t.red.fg : undefined, fontWeight: 600 }}>
      {v > 0 ? "+" : v < 0 ? "−" : ""}₹{fmtNum(Math.abs(v), 0)}
    </Box>
  );
}

const money = (v: number | null | undefined) =>
  v == null ? dash : `${v > 0 ? "+" : v < 0 ? "−" : ""}₹${fmtNum(Math.abs(v), 0)}`;

export default function MyApplicationsPage() {
  const [params, setParams] = useSearchParams();
  const nav = useNavigate();
  const { data, isLoading, error } = useApi<Json>("/api/my-applications");
  const [dialog, setDialog] = useState<{ open: boolean; edit: AppRow | null; preset: number | null }>(
    { open: false, edit: null, preset: null });

  // /my-applications?ipo=123 (from an IPO page) opens the form for that IPO
  useEffect(() => {
    const p = Number(params.get("ipo"));
    if (p) {
      setDialog({ open: true, edit: null, preset: p });
      setParams({}, { replace: true });
    }
  }, [params, setParams]);

  if (isLoading) return <Loading />;
  if (error || !data) return <ErrorBox error={error} />;
  const rows: Json[] = data.rows;
  const sm = data.summary;

  const cols: Col<Json>[] = [
    {
      key: "company_name", label: "IPO", search: (r) => `${r.symbol ?? ""} ${r.account} ${r.category}`,
      render: (r) => (
        <Box>
          <Typography variant="body2" sx={{ fontWeight: 600, cursor: "pointer", "&:hover": { textDecoration: "underline" } }}
            onClick={(e) => { e.stopPropagation(); nav(`/ipos/${r.ipo_id}`); }}>
            {shortName(r.company_name)}
          </Typography>
          <Typography variant="caption" color="text.secondary">
            {r.account} · {r.category} · applied {shortDate(r.applied_on ?? r.close_date)}
          </Typography>
        </Box>
      ),
    },
    {
      key: "amount_applied", label: "Applied", align: "right",
      render: (r) => (
        <Box>
          <div>{rupees(r.amount_applied)}</div>
          <Typography variant="caption" color="text.secondary">{r.lots_applied} lot{r.lots_applied > 1 ? "s" : ""}</Typography>
        </Box>
      ),
    },
    {
      key: "band_at_apply", label: "App said when you applied", search: true,
      render: (r) => (
        <Box>
          {r.band_at_apply ? <BandChip band={r.band_at_apply} /> : <span>{dash}</span>}
          <Typography variant="caption" color="text.secondary" component="div">
            {r.score_at_apply != null ? `score ${r.score_at_apply}` : ""}
            {r.expected_at_apply != null ? ` · expected ${signedPct(r.expected_at_apply)}` : ""}
            {r.provisional_at_apply ? " · during bidding" : ""}
          </Typography>
        </Box>
      ),
    },
    { key: "status", label: "Status", search: true, render: (r) => <StatusChip s={r.status} /> },
    { key: "listing_gain", label: "Listing gain", align: "right", render: (r) => <Gain v={r.listing_gain} /> },
    {
      key: "now_pct", label: "Now", align: "right",
      render: (r) => <Gain v={r.now_pct} />,
    },
    {
      key: "pnl", label: "Your profit", align: "right",
      render: (r) => (
        <Box>
          <Money v={r.pnl} />
          {r.ret_pct != null && (
            <Typography variant="caption" color="text.secondary" component="div">
              {signedPct(r.ret_pct)}{r.status === "Holding" ? " so far" : ""}
            </Typography>
          )}
        </Box>
      ),
    },
    {
      key: "exit_vs_open", label: "vs selling at open", align: "right",
      render: (r) => (r.exit_vs_open != null ? <Money v={r.exit_vs_open} />
        : r.status === "Holding" && r.at_open != null ? <Typography variant="caption" color="text.secondary">at open {money(r.at_open)}</Typography>
          : <span>{dash}</span>),
    },
  ];

  const bandCols: Col<Json>[] = [
    { key: "band", label: "Band when you applied", render: (r) => <BandChip band={r.band} /> },
    { key: "applications", label: "Applications", align: "right" },
    { key: "allotted", label: "Allotted", align: "right" },
    { key: "listing_gain_avg", label: "Avg listing gain", align: "right", render: (r) => <Gain v={r.listing_gain_avg} /> },
    { key: "pnl", label: "Your profit", align: "right", render: (r) => <Money v={r.pnl} /> },
    { key: "meaning", label: "What the band meant in the backtest", render: (r) => <Typography variant="caption">{r.meaning ?? dash}</Typography> },
  ];

  const cmpCols: Col<Json>[] = [
    { key: "band", label: "Band at the close", render: (r) => <BandChip band={r.band} /> },
    { key: "listed", label: "IPOs listed", align: "right" },
    { key: "median_all", label: "Median gain (all)", align: "right", render: (r) => <Gain v={r.median_all} /> },
    { key: "applied", label: "You applied", align: "right", render: (r) => <span>{r.applied} {r.applied ? <Gain v={r.median_applied} /> : null}</span> },
    { key: "skipped", label: "You skipped", align: "right", render: (r) => <span>{r.skipped} {r.skipped ? <Gain v={r.median_skipped} /> : null}</span> },
    {
      key: "best_skipped", label: "Best ones you skipped",
      render: (r) => r.best_skipped?.length
        ? <Typography variant="caption">{r.best_skipped.map((b: Json) => `${shortName(b.company_name)} ${signedPct(b.gain)}`).join(" · ")}</Typography>
        : <span>{dash}</span>,
    },
  ];

  return (
    <>
      <Stack direction="row" sx={{ alignItems: "flex-start", gap: 2, flexWrap: "wrap", mb: 2 }}>
        <Box sx={{ flexGrow: 1 }}>
          <Typography variant="h4" sx={{ fontSize: 28, fontWeight: 800, mb: 0.5 }}>My applications</Typography>
          <Typography variant="body2" color="text.secondary">
            The IPOs you applied for, what you got and how they turned out. Each entry keeps what the app said when you
            applied, so over time you can see whether following its bands helps you.
          </Typography>
        </Box>
        <Button variant="contained" startIcon={<Add />} onClick={() => setDialog({ open: true, edit: null, preset: null })}>
          Log an application
        </Button>
      </Stack>

      {!rows.length ? (
        <Callout tone="blue" title="Nothing logged yet">
          Click <b>Log an application</b> when you apply for an IPO (or use the button on an IPO's page). Add the allotment
          result when it's out, and the sell price when you sell. Past applications can be added too: pick the date you
          applied and the app records what it said on that day.
        </Callout>
      ) : (
        <>
          <MetricRow min={165}>
            <Metric label="Applications" value={sm.applications} sub={`${sm.ipos} IPO${sm.ipos === 1 ? "" : "s"}`} />
            <Metric label="Allotment rate" value={sm.allotment_rate != null ? pct(sm.allotment_rate, 0) : dash}
              sub={`${sm.allotted} of ${sm.decided} with a result`} />
            <Metric label="Invested (allotted)" value={rupees(sm.invested)} />
            <Metric label="Profit / loss" value={<Money v={sm.pnl} />}
              sub={`sold ${money(sm.realized)} · holding ${money(sm.unrealized)}`} />
            <Metric label="Sold in profit" value={sm.sold ? `${sm.wins} of ${sm.sold}` : dash} />
            <Metric label="Your exits vs selling at open" value={<Money v={sm.exit_vs_open} />}
              help="How much more (or less) you made by selling when you did, compared with selling at the listing-day open." />
            {sm.holding_value != null && (
              <Metric label="Holdings now" value={rupees(sm.holding_value)}
                sub={sm.holding_cost ? <>cost {rupees(sm.holding_cost)} · <Gain v={100 * (sm.holding_value / sm.holding_cost - 1)} /></> : undefined} />
            )}
            {sm.held_vs_sold != null && (
              <Metric label="If you'd held what you sold" value={<Money v={sm.held_vs_sold} />}
                help="Today's value of the shares you sold minus what you got for them. Positive: holding on would have paid more." />
            )}
            {sm.blocked != null && <Metric label="Money blocked now" value={rupees(sm.blocked)} sub="waiting for allotment" />}
          </MetricRow>
          {sm.pending_allotment > 0 && (
            <Callout tone="amber" title={`${sm.pending_allotment} application${sm.pending_allotment > 1 ? "s need" : " needs"} the allotment result`}>
              These IPOs have listed or are about to. Click the row and choose Allotted or Not allotted.
            </Callout>
          )}

          <Card sx={{ p: { xs: 1.5, md: 2 } }}>
            <SimpleTable rows={rows} cols={cols} itemLabel="applications" pageSize={25}
              onRowClick={(r) => setDialog({ open: true, edit: r as AppRow, preset: null })} />
            <Caption>
              Click a row to add the allotment result or sell price. "Now" is the % change from the issue price to the latest close
              {sm.prices_as_of ? ` (${shortDate(sm.prices_as_of)})` : ""}, refreshed by the daily monitor. Profit is before tax; put brokerage and taxes in
              "charges" to deduct them. Issue price is the final price (the upper band until the final price is known).
            </Caption>
          </Card>

          {data.by_band.length > 0 && (
            <>
              <SectionTitle>By what the app said when you applied</SectionTitle>
              <Card sx={{ p: { xs: 1.5, md: 2 } }}>
                <SimpleTable rows={data.by_band} cols={bandCols} />
              </Card>
            </>
          )}

          {data.compare.length > 0 && (
            <>
              <SectionTitle>Applied vs skipped</SectionTitle>
              <Card sx={{ p: { xs: 1.5, md: 2 } }}>
                <SimpleTable rows={data.compare} cols={cmpCols} />
                <Caption>
                  Every IPO that listed since your first logged application ({shortDate(sm.compare_since)}), by its band
                  at the close of bidding. If you mostly skip the bands that list well, or apply to the ones that don't,
                  it shows here.
                </Caption>
              </Card>
            </>
          )}
        </>
      )}

      <ApplicationDialog open={dialog.open} edit={dialog.edit} presetIpo={dialog.preset} categories={data.categories}
        onClose={() => setDialog({ open: false, edit: null, preset: null })} />
    </>
  );
}
