import { useSearchParams } from "react-router-dom";
import { Box, Card, Tab, Tabs, Typography } from "@mui/material";
import { useApi, type Json } from "../../api";
import { Caption, Metric, MetricRow } from "../../components/ui";
import WatchlistTab from "./WatchlistTab";
import SuggestionsTab from "./SuggestionsTab";
import DiscoverTab from "./DiscoverTab";
import ManageWatchlistTab from "./ManageWatchlistTab";
import SpellingsTab from "./SpellingsTab";

const TABS = [
  { key: "watchlist", label: "⭐ Watchlist & track record", C: WatchlistTab },
  { key: "suggestions", label: "🧐 Review suggested matches", C: SuggestionsTab },
  { key: "discover", label: "🔭 Discover investors", C: DiscoverTab },
  { key: "manage", label: "✏️ Manage watchlist", C: ManageWatchlistTab },
  { key: "spellings", label: "🔤 Name spellings", C: SpellingsTab },
];

/** Anchor investor intelligence: coverage of anchor reports, then the five tabs. */
export default function AnchorsPage() {
  const [sp, setSp] = useSearchParams();
  const tab = Math.max(0, TABS.findIndex((x) => x.key === sp.get("tab")));
  const setTab = (i: number) => setSp((p) => { const n = new URLSearchParams(p); n.set("tab", TABS[i].key); return n; }, { replace: true });
  const { data: cov } = useApi<Json>("/api/anchors/coverage");
  const C = TABS[tab].C;

  return (
    <>
      <Typography variant="h4" sx={{ fontSize: { xs: 24, md: 28 }, fontWeight: 800, mb: 0.5 }}>Anchor investor intelligence</Typography>
      <Caption>
        Participation is a signal only — an anchor investor does not cause or guarantee listing gains. Only confirmed
        ('matched') allocations count.
      </Caption>
      {cov?.has_documents && (
        <MetricRow min={150}>
          <Metric label="Reports parsed" value={cov.parsed} />
          <Metric label="Scanned (OCR)" value={cov.ocr} />
          <Metric label="Need manual entry" value={cov.needs_manual} tone={cov.needs_manual ? "amber" : undefined} />
          <Metric label="Not on NSE" value={cov.not_published} />
          <Metric label="Allocation rows" value={cov.allocations.toLocaleString("en-IN")} />
        </MetricRow>
      )}
      <Card>
        <Box sx={{ borderBottom: 1, borderColor: "divider" }}>
          <Tabs value={tab} onChange={(_e, v) => setTab(v)} variant="scrollable" scrollButtons="auto" allowScrollButtonsMobile>
            {TABS.map((x) => <Tab key={x.key} label={x.label} sx={{ textTransform: "none", fontWeight: 600 }} />)}
          </Tabs>
        </Box>
        <Box sx={{ p: { xs: 1.5, md: 2.5 } }}>
          <C />
        </Box>
      </Card>
    </>
  );
}
