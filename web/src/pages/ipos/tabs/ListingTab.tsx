import { Alert } from "@mui/material";
import { useApi, type Json } from "../../../api";
import { Caption, ErrorBox, Loading, Metric, MetricRow } from "../../../components/ui";
import { signedPct, when } from "../../../format";
import type { TabProps } from "./types";

const tone = (v: number | null) => (v == null ? undefined : v > 0 ? "green" : v < 0 ? "red" : undefined);

export default function ListingTab({ ipoId }: TabProps) {
  const { data, isLoading, error } = useApi<Json>(`/api/ipos/${ipoId}/listing`);
  if (isLoading) return <Loading />;
  if (error || !data) return <ErrorBox error={error} />;
  const r = data.listing;
  if (!r)
    return <Alert severity="info">Not listed yet{data.expected_date ? ` (expected ${when(data.expected_date)})` : ""}.</Alert>;
  return (
    <>
      <MetricRow>
        <Metric label="Listed on" value={when(r.listing_date)} />
        <Metric label="Listing gain" value={signedPct(r.listing_day_return_percent)} tone={tone(r.listing_day_return_percent)} />
        <Metric label="Day-1 close" value={signedPct(r.close_day1_return_percent)} tone={tone(r.close_day1_return_percent)} />
        <Metric label="Latest" value={signedPct(r.latest_return_percent)} tone={tone(r.latest_return_percent)} />
      </MetricRow>
      <Caption>
        Issue ₹{r.issue_price} · listing open ₹{r.listing_price} · latest ₹{r.latest_price} ({when(r.latest_price_date)}) ·
        source {r.source}
      </Caption>
    </>
  );
}
