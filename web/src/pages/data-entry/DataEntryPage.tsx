import { useSearchParams } from "react-router-dom";
import { Box, Card, Tab, Tabs, Typography } from "@mui/material";
import { ErrorBox, Loading } from "../../components/ui";
import { useIpoOptions } from "./shared";
import IpoForm from "./IpoForm";
import AnchorsForm from "./AnchorsForm";
import SubscriptionForm from "./SubscriptionForm";
import ValuationForm from "./ValuationForm";
import ListingForm from "./ListingForm";

const TABS = [
  { key: "ipo", label: "IPO" },
  { key: "anchors", label: "Anchor allocations" },
  { key: "subscription", label: "Subscription" },
  { key: "valuation", label: "Valuation" },
  { key: "listing", label: "Listing result" },
];

/** Manual data entry. Entries are marked 'manually checked' and the collectors don't overwrite them. */
export default function DataEntryPage() {
  const [params, setParams] = useSearchParams();
  const tab = TABS.some((t) => t.key === params.get("tab")) ? params.get("tab")! : "ipo";
  const { data: options, isLoading, error } = useIpoOptions();

  const body = () => {
    if (tab === "ipo") return <IpoForm />;
    if (isLoading) return <Loading />;
    if (error || !options) return <ErrorBox error={error} />;
    if (tab === "anchors") return <AnchorsForm options={options} />;
    if (tab === "subscription") return <SubscriptionForm options={options} />;
    if (tab === "valuation") return <ValuationForm options={options} />;
    return <ListingForm options={options} />;
  };

  return (
    <>
      <Typography variant="h4" sx={{ fontSize: 28, fontWeight: 800, mb: 0.5 }}>Manual data entry</Typography>
      <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
        Manual entries are marked 'manually checked' and are not overwritten by the collectors.
      </Typography>
      <Card sx={{ overflow: "visible" }}>
        <Tabs value={tab} onChange={(_e, v) => setParams({ tab: v }, { replace: true })} variant="scrollable"
          allowScrollButtonsMobile sx={{ borderBottom: 1, borderColor: "divider", px: 1 }}>
          {TABS.map((t) => <Tab key={t.key} value={t.key} label={t.label} />)}
        </Tabs>
        <Box sx={{ p: { xs: 2, md: 3 } }}>{body()}</Box>
      </Card>
    </>
  );
}
