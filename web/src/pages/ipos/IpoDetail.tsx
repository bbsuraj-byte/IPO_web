import { useNavigate, useSearchParams } from "react-router-dom";
import { Box, Button, Card, Divider, Link, Stack, Tab, Tabs, Typography } from "@mui/material";
import AssignmentTurnedIn from "@mui/icons-material/AssignmentTurnedIn";
import Business from "@mui/icons-material/Business";
import ReportProblem from "@mui/icons-material/ReportProblem";
import TrackChanges from "@mui/icons-material/TrackChanges";
import TrendingUp from "@mui/icons-material/TrendingUp";
import ManageSearch from "@mui/icons-material/ManageSearch";
import { useApi, type Expected, type Json, type SimilarSummary } from "../../api";
import { BAND_TONE } from "../../theme";
import { BulletList, Callout, ErrorBox, Loading, Metric, MetricRow, useTones } from "../../components/ui";
import { crore, rupees, shortDate, signedPct } from "../../format";
import ScoreTab from "./tabs/ScoreTab";
import SimilarTab from "./tabs/SimilarTab";
import FinancialsTab from "./tabs/FinancialsTab";
import OfferTab from "./tabs/OfferTab";
import AnchorsTab from "./tabs/AnchorsTab";
import SubscriptionTab from "./tabs/SubscriptionTab";
import ValuationTab from "./tabs/ValuationTab";
import GovernanceTab from "./tabs/GovernanceTab";
import ListingTab from "./tabs/ListingTab";

const TABS = [
  { key: "score", label: "📊 Score", C: ScoreTab },
  { key: "similar", label: "🔍 Similar past IPOs", C: SimilarTab },
  { key: "financials", label: "💰 Financials", C: FinancialsTab },
  { key: "offer", label: "🎯 Offer & use of money", C: OfferTab },
  { key: "anchors", label: "⚓ Anchor book", C: AnchorsTab },
  { key: "subscription", label: "📈 Subscription", C: SubscriptionTab },
  { key: "valuation", label: "⚖️ Valuation & peers", C: ValuationTab },
  { key: "governance", label: "🧑‍⚖️ Promoter & litigation", C: GovernanceTab },
  { key: "listing", label: "🏁 Listing", C: ListingTab },
];

function ScoreBanner({ score }: { score: Json }) {
  const t = useTones();
  const s = t[BAND_TONE[score.band] ?? "grey"];
  return (
    <Box sx={{ bgcolor: s.bg, border: 1, borderColor: s.border, borderRadius: 3.5, px: 2.5, py: 1.5, my: 1.5,
      display: "flex", flexWrap: "wrap", alignItems: "baseline", columnGap: 1.5, rowGap: 0.5 }}>
      <Typography component="span" sx={{ fontSize: 30, fontWeight: 800, color: s.fg, lineHeight: 1 }}>
        {score.normalized_score == null ? "–" : score.normalized_score.toFixed(0)}
      </Typography>
      <Typography component="span" color="text.secondary">/ 100</Typography>
      <Typography component="span" sx={{ fontWeight: 700, color: s.fg }}>{score.band}</Typography>
      <Typography component="span" variant="body2" color="text.secondary">
        {score.band_meaning ? <>· {score.band_meaning} · </> : "· "}
        {score.normalized_score == null
          ? "scored once QIB and big-HNI subscription figures are out"
          : `data for ${Number(score.available_weight).toFixed(0)}% of the model`} · screening label, not investment advice
      </Typography>
    </Box>
  );
}

function ExpectedBanner({ e }: { e: Expected }) {
  const tone = e.estimate >= 10 ? "green" : e.estimate >= 0 ? "amber" : "red";
  return (
    <Callout tone={tone} icon={<TrackChanges fontSize="small" />}
      title={<>Expected listing gain: {signedPct(e.estimate, 0)}</>}>
      <Typography variant="body2" component="div">
        Likely range <b>{signedPct(e.low, 0)} to {signedPct(e.high, 0)}</b> · chance of listing in profit:{" "}
        <b>{e.odds}</b> ({e.in10})
        {e.actual !== null && (
          <> · <b>Actual: {signedPct(e.actual)}</b> ({e.inside ? "inside" : "outside"} the range)</>
        )}
      </Typography>
      <Typography variant="caption" color="text.secondary" component="div" sx={{ mt: 0.5 }}>
        From {e.final ? "final subscription" : "partial figures so far, read as “if it closed now”"}; {e.method},
        learned from {e.n_train} listed IPOs. About 2 in 3 past IPOs listed inside the range. Not in it: market
        mood on listing day, valuation, news. Details in the <i>Similar past IPOs</i> tab.
      </Typography>
    </Callout>
  );
}

function BusinessCard({ b }: { b: Json }) {
  return (
    <Callout tone="blue" icon={<Business fontSize="small" />} title="What the company does">
      {b.kind === "summary" ? (
        <>
          <Typography sx={{ fontSize: 15.5, mb: 1 }}>{b.one_line}</Typography>
          <Box sx={{ display: "grid", gap: 2, gridTemplateColumns: "repeat(auto-fit, minmax(250px, 1fr))" }}>
            {b.sections.map(([h, bullets]: [string, string[]]) => (
              <Box key={h}>
                <Typography variant="subtitle2" color="primary" sx={{ mb: 0.25 }}>{h}</Typography>
                <Typography variant="body2" component="div"><BulletList items={bullets} /></Typography>
              </Box>
            ))}
          </Box>
          <Typography variant="caption" color="text.secondary" component="div" sx={{ mt: 1 }}>
            Summarised in plain words from {b.source}: the company's own claims, not verified.
          </Typography>
        </>
      ) : (
        <>
          <Typography variant="body2">{b.text}</Typography>
          <Typography variant="caption" color="text.secondary" component="div" sx={{ mt: 0.75 }}>
            From the company's own description in the {b.source}, not verified.
          </Typography>
        </>
      )}
    </Callout>
  );
}

export default function IpoDetail({ ipoId }: { ipoId: number }) {
  const [sp, setSp] = useSearchParams();
  const nav = useNavigate();
  const tab = Math.max(0, TABS.findIndex((x) => x.key === sp.get("tab")));
  const setTab = (i: number) => setSp((p) => { const n = new URLSearchParams(p); n.set("tab", TABS[i].key); return n; }, { replace: true });
  const { data: o, isLoading, error } = useApi<Json>(`/api/ipos/${ipoId}`);
  if (isLoading) return <Loading label="Loading IPO…" />;
  if (error || !o) return <ErrorBox error={error} />;
  const ipo = o.ipo;
  const sim: SimilarSummary | null = o.similar_summary;
  const T = TABS[tab].C;

  return (
    <Box>
      <Stack direction="row" sx={{ alignItems: "center", gap: 1.5, flexWrap: "wrap", mb: 0.5 }}>
        <Typography variant="h5" sx={{ flexGrow: 1 }}>{ipo.company_name}</Typography>
        <Button size="small" variant="outlined" startIcon={<AssignmentTurnedIn />}
          onClick={() => nav(`/my-applications?ipo=${ipoId}`)}>
          Log my application
        </Button>
      </Stack>
      {o.links && (
        <Stack direction="row" spacing={2} sx={{ mb: 2, flexWrap: "wrap" }}>
          <Link href={o.links.nse} target="_blank" rel="noreferrer">NSE issue page</Link>
          <Link href={o.links.rhp} target="_blank" rel="noreferrer">RHP (prospectus)</Link>
          <Link href={o.links.anchor} target="_blank" rel="noreferrer">Anchor allocation report</Link>
        </Stack>
      )}
      <MetricRow min={150}>
        <Metric label="Bidding" value={`${shortDate(ipo.open_date)} → ${shortDate(ipo.close_date)}`} />
        <Metric label="Price band ₹" value={`${ipo.price_band_low ?? "-"}–${ipo.price_band_high ?? "-"}`} />
        <Metric label="Lot" value={ipo.lot_size ? `${ipo.lot_size} sh` : "-"} />
        <Metric label="Min. investment" value={rupees(o.min_investment)} />
        <Metric label="Issue size" value={crore(ipo.issue_size_cr)} />
        <Metric label="Status" value={ipo.status ?? "-"} />
      </MetricRow>

      {o.business && <BusinessCard b={o.business} />}
      <ScoreBanner score={o.score} />
      {o.score.provisional_band && (
        <Callout tone="violet" title="Bidding is still open">
          At the current subscription figures this would be <b>{o.score.provisional_band}</b>, but QIBs and big HNIs
          (&gt;₹10 lakh) usually bid mostly on the <b>last day</b>, so scores normally rise sharply on the closing day.
          The band is final after 17:00 on the close date ({ipo.close_date}).
        </Callout>
      )}
      {o.closing_trend_summary && (
        <Callout tone="blue" icon={<TrendingUp fontSize="small" />} title="Closing-day trend">
          {o.closing_trend_summary} (details in the Subscription tab)
        </Callout>
      )}
      {o.flags?.length > 0 && (
        <Callout tone="red" icon={<ReportProblem fontSize="small" />} title="Red flags">
          <BulletList items={o.flags} />
        </Callout>
      )}
      {o.expected && <ExpectedBanner e={o.expected} />}
      {sim && (
        <Stack direction="row" spacing={1} sx={{ alignItems: "center", my: 1.5, color: "text.secondary" }}>
          <ManageSearch fontSize="small" />
          <Typography variant="body2">
            <b>Similar past IPOs</b> ({sim.match} match{sim.final ? "" : ", at current partial figures"}):{" "}
            <b>{sim.in_profit} of {sim.n}</b> listed in profit · median <b>{signedPct(sim.median)}</b> · range{" "}
            {signedPct(sim.low, 0)} to {signedPct(sim.high, 0)}
          </Typography>
        </Stack>
      )}

      <Card sx={{ mt: 2 }}>
        <Tabs value={tab} onChange={(_e, v) => setTab(v)} variant="scrollable" scrollButtons="auto" allowScrollButtonsMobile
          sx={{ px: 1, borderBottom: 1, borderColor: "divider" }}>
          {TABS.map((x) => <Tab key={x.key} label={x.label} />)}
        </Tabs>
        <Divider sx={{ display: "none" }} />
        <Box sx={{ p: { xs: 2, md: 2.5 } }}>
          <T ipoId={ipoId} ipo={ipo} />
        </Box>
      </Card>
    </Box>
  );
}
