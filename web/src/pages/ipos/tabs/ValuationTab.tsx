import { Alert, Button, Typography } from "@mui/material";
import PictureAsPdf from "@mui/icons-material/PictureAsPdf";
import { useApi, type Json } from "../../../api";
import { SimpleTable } from "../../../components/SimpleTable";
import { Caption, ErrorBox, Loading, Metric, MetricRow } from "../../../components/ui";
import { fmtNum } from "../../../format";
import type { TabProps } from "./types";

const f1 = (v: number | null | undefined) => (v == null ? "–" : v.toFixed(1));

export default function ValuationTab({ ipoId }: TabProps) {
  const { data: v, isLoading, error } = useApi<Json>(`/api/ipos/${ipoId}/valuation`);
  if (isLoading) return <Loading />;
  if (error || !v) return <ErrorBox error={error} />;
  const chk = v.check ?? {};
  const [lo, hi] = v.same_size_range;
  return (
    <>
      <MetricRow>
        <Metric label="Issue P/E" value={f1(v.pe_issue)} />
        <Metric label="Same-size peers P/E" value={f1(v.peer_pe_same_size)} />
        <Metric label="All peers P/E" value={f1(v.peer_pe_all)} />
        <Metric label="EPS ₹" value={v.eps == null ? "–" : v.eps.toFixed(2)} />
      </MetricRow>
      <Typography variant="body2" sx={{ mb: 1.5 }}><b>How it's scored:</b> {v.note}</Typography>
      {chk.status === "verified" && <Alert severity="success" sx={{ mb: 1 }}>Peer table read verified: {chk.reason}.</Alert>}
      {chk.status === "needs_check" && (
        <Alert severity="warning" sx={{ mb: 1 }}>
          Peer P/E <b>needs checking</b> — {chk.reason}. It is not used in the score; check the table in the RHP and enter
          the peer P/E on Data entry → Valuation.
        </Alert>
      )}
      {chk.stated && (
        <Caption>
          RHP's own peer P/E summary: {Object.entries(chk.stated).filter(([, x]) => x != null).map(([k, x]) => `${k} ${x}`).join(", ")}
          {" "}· read from the table: high {chk.parsed_high}, low {chk.parsed_low}, average {chk.parsed_avg}
        </Caption>
      )}
      {v.eps_source && (
        <Caption>
          EPS ₹{v.eps} from the {v.eps_source}. The RHP leaves the issue P/E blank until the price band is fixed, so it is
          computed the way the price-band advert does: upper price band ÷ basic EPS of the latest full year.
        </Caption>
      )}
      {v.no_peers ? (
        <Alert severity="info">The RHP says there are no comparable listed peers, so valuation can't be benchmarked.</Alert>
      ) : v.peers ? (
        <>
          <SimpleTable rows={v.peers} itemLabel="companies" rowTone={(r) => (r.is_issuer ? "blue" : undefined)} cols={[
            { key: "name", label: "Company", search: true, searchLabel: "company" },
            { key: "revenue", label: "Revenue", align: "right", render: (r) => (r.revenue == null ? "–" : fmtNum(r.revenue as number, 0)) },
            { key: "eps", label: "EPS", align: "right", render: (r) => (r.eps == null ? "–" : (r.eps as number).toFixed(2)) },
            { key: "pe", label: "P/E", align: "right", render: (r) => f1(r.pe as number | null) },
            { key: "size_ratio", label: "Size vs IPO", align: "right", render: (r) => (r.size_ratio == null ? "–" : `${(r.size_ratio as number).toFixed(1)}×`) },
            { key: "same_size", label: "Same size?", align: "center", render: (r) => (r.same_size ? "✅" : "") },
          ]} />
          <Caption>
            Peers and figures from the RHP (revenue in the RHP's units). Same size = revenue {lo}×–{hi}× the issuer's.
            Issue P/E = upper price band ÷ EPS.
          </Caption>
        </>
      ) : !v.analysed ? (
        <Alert severity="info">Not analysed yet — the daily check reads the RHP for IPOs opening within a week.</Alert>
      ) : null}
      {(v.risks || v.use_of_proceeds) && (
        <>
          <Typography variant="body2" sx={{ mt: 1 }}><b>Risks:</b> {v.risks || "-"}</Typography>
          <Typography variant="body2"><b>Use of proceeds:</b> {v.use_of_proceeds || "-"}</Typography>
        </>
      )}
      {v.has_pdf && (
        <Button variant="outlined" startIcon={<PictureAsPdf />} sx={{ mt: 2 }} href={`/api/ipos/${ipoId}/rhp.pdf`} target="_blank">
          Red Herring Prospectus (PDF)
        </Button>
      )}
    </>
  );
}
