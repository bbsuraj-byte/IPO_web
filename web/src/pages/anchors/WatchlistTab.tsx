import { useState } from "react";
import { Typography } from "@mui/material";
import { useApi, type Json } from "../../api";
import { SimpleTable } from "../../components/SimpleTable";
import { Caption, ErrorBox, Gain, Loading } from "../../components/ui";
import { pct } from "../../format";
import AnchorHistory from "../ipos/AnchorHistory";

/** Every investor with its track record; click one to see the IPOs it anchored. */
export default function WatchlistTab() {
  const { data, isLoading, error } = useApi<Json[]>("/api/anchors/investors");
  const [sel, setSel] = useState<number | null>(null);
  if (isLoading) return <Loading />;
  if (error || !data) return <ErrorBox error={error} />;
  const inv = sel != null ? data[sel] : null;
  return (
    <>
      <Typography variant="body2" sx={{ mb: 1 }}>👆 <b>Click an investor</b> to see every IPO they anchored and its listing gain.</Typography>
      <SimpleTable rows={data} itemLabel="investors" selected={sel} onRowClick={(_r, i) => setSel(i === sel ? null : i)} cols={[
        { key: "investor", label: "Investor", search: true },
        { key: "watchlist", label: "Watchlist", render: (r) => (r.watchlist ? "⭐ yes" : "no") },
        { key: "list", label: "List", search: true },
        { key: "participations", label: "IPOs", align: "right" },
        { key: "with_listing_result", label: "Listed", align: "right" },
        { key: "positive_listings", label: "Positive", align: "right" },
        { key: "negative_listings", label: "Negative", align: "right" },
        { key: "hit_rate_pct", label: "Hit rate", align: "right", render: (r) => pct(r.hit_rate_pct as number | null, 1) },
        { key: "avg_listing_return_pct", label: "Avg gain", align: "right", render: (r) => <Gain v={r.avg_listing_return_pct as number | null} digits={2} /> },
        { key: "median_listing_return_pct", label: "Median gain", align: "right", render: (r) => <Gain v={r.median_listing_return_pct as number | null} digits={2} /> },
      ]} />
      {inv && (
        <>
          <AnchorHistory key={inv.investor_id} name={inv.investor} investorId={inv.investor_id} title={inv.investor}
            onClose={() => setSel(null)} />
          <Caption>
            Names counted as {inv.investor} (reviewed aliases): {(inv.aliases as string[]).join("; ") || "only the exact name"}
          </Caption>
        </>
      )}
    </>
  );
}
