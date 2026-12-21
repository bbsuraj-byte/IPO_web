import { useEffect, useState } from "react";
import { Alert, Box, Slider, Stack, TextField, Typography } from "@mui/material";
import { useApi, type Json } from "../../api";
import { SimpleTable } from "../../components/SimpleTable";
import { Caption, ErrorBox, Gain, Loading } from "../../components/ui";
import { pct } from "../../format";
import AnchorHistory from "../ipos/AnchorHistory";

/** Every disclosed anchor name, grouped by normalized name, with its listing record. */
export default function DiscoverTab() {
  const [minN, setMinN] = useState(4);
  const [contains, setContains] = useState("");
  const [typed, setTyped] = useState("");
  const [sel, setSel] = useState<string | null>(null);
  useEffect(() => {
    const h = setTimeout(() => setContains(typed.trim()), 350);
    return () => clearTimeout(h);
  }, [typed]);
  const qs = new URLSearchParams({ min_n: String(minN), contains });
  const { data, isLoading, error } = useApi<Json>(`/api/anchors/discover?${qs}`);

  return (
    <>
      <Typography variant="body2" sx={{ mb: 1.5 }}>
        Every disclosed anchor name across all collected IPOs, grouped by exact normalized name. Use this to find
        candidates for the watchlist — then verify the exact legal entity.
      </Typography>
      <Stack direction={{ xs: "column", md: "row" }} spacing={3} sx={{ mb: 1, alignItems: { md: "center" } }}>
        <Box sx={{ minWidth: 280, px: 1 }}>
          <Typography variant="caption" color="text.secondary">Minimum IPOs with listing result: <b>{minN}</b></Typography>
          <Slider size="small" min={1} max={15} step={1} value={minN} marks valueLabelDisplay="auto"
            onChange={(_e, v) => setMinN(v as number)} />
        </Box>
        <TextField size="small" label="Name contains (optional)" value={typed} onChange={(e) => setTyped(e.target.value)}
          sx={{ minWidth: 300 }} />
      </Stack>
      {isLoading ? <Loading /> : error || !data ? <ErrorBox error={error} /> : !data.available ? (
        <Alert severity="info">No anchor data yet.</Alert>
      ) : (
        <>
          {data.baseline && (
            <Caption>
              Baseline across all collected IPOs: hit rate {data.baseline.hit_rate.toFixed(1)}%, median listing return{" "}
              {data.baseline.median.toFixed(2)}% (n={data.baseline.n}). Compare investors against this, and mind small samples.
            </Caption>
          )}
          <Typography variant="body2" sx={{ mb: 1 }}>👆 <b>Click a name</b> to see its IPOs and listing gains.</Typography>
          <SimpleTable rows={data.rows as Json[]} itemLabel="names" onRowClick={(r) => setSel(r.example_name === sel ? null : r.example_name)}
            selected={(data.rows as Json[]).findIndex((r) => r.example_name === sel)} cols={[
              { key: "example_name", label: "Name", search: true },
              { key: "ipos", label: "IPOs", align: "right" },
              { key: "with_result", label: "With result", align: "right" },
              { key: "hit_rate_pct", label: "Hit rate", align: "right", render: (r) => pct(r.hit_rate_pct as number | null, 1) },
              { key: "avg_return_pct", label: "Avg return", align: "right", render: (r) => <Gain v={r.avg_return_pct as number | null} digits={2} /> },
              { key: "median_return_pct", label: "Median return", align: "right", render: (r) => <Gain v={r.median_return_pct as number | null} digits={2} /> },
              { key: "ocr_rows", label: "OCR rows", align: "right" },
            ]} />
          {sel && <AnchorHistory key={sel} name={sel} title={sel} onClose={() => setSel(null)} />}
        </>
      )}
    </>
  );
}
