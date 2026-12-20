import { useEffect, useMemo, useState } from "react";
import { useNavigate, useParams, useSearchParams } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import {
  Accordion, AccordionDetails, AccordionSummary, Box, Button, Card, LinearProgress, Link, Stack, ToggleButton,
  ToggleButtonGroup, Typography,
} from "@mui/material";
import { DataGrid, type GridColDef } from "@mui/x-data-grid";
import ExpandMore from "@mui/icons-material/ExpandMore";
import NotificationsActive from "@mui/icons-material/NotificationsActive";
import OpenInNew from "@mui/icons-material/OpenInNew";
import { api, useApi, type IpoRow } from "../../api";
import { BandChip, ErrorBox, Gain, Loading, useTones } from "../../components/ui";
import { shortDate, shortName } from "../../format";
import { PAGE_SIZES, TablePager, usePager } from "../../components/TablePager";
import { matchesQuery, searchPlaceholder, TableSearch } from "../../components/TableSearch";

const SEARCH_LABELS = ["IPO", "NSE symbol", "status", "band", "bidding dates"];
const searchText = (r: IpoRow) => [r.company_name, r.symbol, r.status, r.band,
  r.open_date, r.close_date, shortDate(r.open_date), shortDate(r.close_date)];
import IpoDetail from "./IpoDetail";

const VIEWS = [
  { key: "open", label: "Open & upcoming" },
  { key: "recent", label: "Recently listed (60 days)" },
  { key: "all", label: "All" },
];

function Alerts() {
  const qc = useQueryClient();
  const { data } = useApi<{ alert_id: number; kind: string; created_at: string; message: string }[]>("/api/alerts");
  if (!data?.length) return null;
  return (
    <Accordion disableGutters sx={{ mb: 2, border: 1, borderColor: "divider", borderRadius: 3, "&:before": { display: "none" } }}
      elevation={0}>
      <AccordionSummary expandIcon={<ExpandMore />}>
        <Stack direction="row" spacing={1} sx={{ alignItems: "center" }}>
          <NotificationsActive color="warning" fontSize="small" />
          <Typography sx={{ fontWeight: 600 }}>{data.length} new alert(s)</Typography>
        </Stack>
      </AccordionSummary>
      <AccordionDetails>
        {data.map((a) => (
          <Typography key={a.alert_id} variant="body2" sx={{ mb: 0.75 }}>
            <b>{a.kind}</b> · {a.created_at.slice(0, 16).replace("T", " ")} · {a.message}
          </Typography>
        ))}
        <Button size="small" variant="outlined" sx={{ mt: 1 }}
          onClick={async () => { await api("/api/alerts/mark-seen", { method: "POST" }); qc.invalidateQueries({ queryKey: ["/api/alerts"] }); }}>
          Mark all as seen
        </Button>
      </AccordionDetails>
    </Accordion>
  );
}

function ScoreBar({ v }: { v: number | null }) {
  if (v === null || v === undefined) return <Typography variant="body2" color="text.secondary">–</Typography>;
  return (
    <Stack direction="row" spacing={1} sx={{ alignItems: "center", width: "100%" }}>
      <LinearProgress variant="determinate" value={Math.max(0, Math.min(100, v))}
        sx={{ flexGrow: 1, height: 7, borderRadius: 4 }} />
      <Typography variant="body2" sx={{ fontWeight: 700, minWidth: 24, textAlign: "right" }}>{v.toFixed(0)}</Typography>
    </Stack>
  );
}

export default function IposPage() {
  const { id } = useParams();
  const [sp, setSp] = useSearchParams();
  const view = sp.get("view") ?? "open";
  const nav = useNavigate();
  const t = useTones();
  const { data, isLoading, error } = useApi<IpoRow[]>(`/api/ipos?view=${view}`);

  const selected = id ? Number(id) : data?.[0]?.ipo_id;
  const [query, setQuery] = useState("");
  const rows = useMemo(() => (data ?? []).filter((r) => matchesQuery(searchText(r), query)), [data, query]);
  const pager = usePager(rows.length, 10);
  useEffect(() => pager.setPage(0), [query, view]); // eslint-disable-line react-hooks/exhaustive-deps
  const rowsOnPage = Math.max(1, pager.end - pager.start);

  const columns = useMemo<GridColDef<IpoRow>[]>(() => [
    { field: "stars", headerName: "⭐", width: 76, renderCell: (p) => (p.value ? "⭐".repeat(p.value) : "") },
    { field: "company_name", headerName: "IPO", flex: 1.6, minWidth: 190,
      renderCell: (p) => <Typography variant="body2" sx={{ fontWeight: 600 }} noWrap>{shortName(p.value)}</Typography> },
    { field: "status", headerName: "Status", width: 108 },
    { field: "open_date", headerName: "Dates", width: 132,
      valueGetter: (_v, r) => `${shortDate(r.open_date)} → ${shortDate(r.close_date)}` },
    { field: "price_band_high", headerName: "Price ₹", width: 96,
      valueGetter: (_v, r) => (r.price_band_high ? `${r.price_band_low ?? "?"}–${r.price_band_high}` : "") },
    { field: "normalized_score", headerName: "Score", width: 132, renderCell: (p) => <ScoreBar v={p.value} /> },
    { field: "band", headerName: "Band", flex: 1.2, minWidth: 200, renderCell: (p) => <BandChip band={p.value} /> },
    { field: "flags", headerName: "⚠ Flags", width: 84,
      renderCell: (p) => (p.value ? <Box component="span" sx={{ color: t.red.fg, fontWeight: 700 }}>⚠ {p.value}</Box> : "") },
    { field: "gain", headerName: "Listing gain", width: 108, renderCell: (p) => <Gain v={p.value} /> },
    { field: "nse_url", headerName: "NSE", width: 70, sortable: false,
      renderCell: (p) => p.value && (
        <Link href={p.value} target="_blank" rel="noreferrer" onClick={(e) => e.stopPropagation()}
          sx={{ display: "inline-flex" }} aria-label="Open NSE page">
          <OpenInNew fontSize="small" />
        </Link>
      ) },
  ], [t]);

  return (
    <Box>
      <Alerts />
      <Stack direction={{ xs: "column", sm: "row" }} spacing={2} sx={{ alignItems: { sm: "center" }, mb: 1.5 }}>
        <Typography variant="h4" sx={{ fontSize: { xs: 24, md: 28 } }}>Mainboard IPOs</Typography>
        <ToggleButtonGroup size="small" exclusive value={view} color="primary" sx={{ ml: { sm: "auto" } }}
          onChange={(_e, v) => { if (v) { setSp({ view: v }); nav(`/ipos?view=${v}`); } }}>
          {VIEWS.map((v) => <ToggleButton key={v.key} value={v.key}>{v.label}</ToggleButton>)}
        </ToggleButtonGroup>
      </Stack>
      {error ? <ErrorBox error={error} /> : (
        <Card sx={{ mb: 3 }}>
          {isLoading ? <Loading /> : !data?.length ? (
            <Typography sx={{ p: 3 }} color="text.secondary">
              No IPOs in this view. Try <b>All</b>, or run the monitor.
            </Typography>
          ) : (
            <>
            <Box sx={{ p: 1.25, borderBottom: 1, borderColor: "divider" }}>
              <TableSearch value={query} onChange={setQuery} placeholder={searchPlaceholder(SEARCH_LABELS)} />
            </Box>
            {!rows.length ? (
              <Typography sx={{ p: 3, textAlign: "center" }} color="text.secondary">
                No IPOs match “{query.trim()}”.
              </Typography>
            ) : (
            <>
            <Box sx={{ height: Math.min(560, 58 + 46 * rowsOnPage + 4) }}>
              <DataGrid rows={rows} columns={columns} getRowId={(r) => r.ipo_id} rowHeight={46} columnHeaderHeight={44}
                hideFooter disableColumnMenu disableRowSelectionOnClick
                pageSizeOptions={PAGE_SIZES}
                paginationModel={{ page: pager.page, pageSize: pager.pageSize }}
                onPaginationModelChange={(m) => {
                  if (m.pageSize !== pager.pageSize) pager.setPageSize(m.pageSize); else pager.setPage(m.page);
                }}
                onRowClick={(p) => nav(`/ipos/${p.id}?view=${view}`)}
                getRowClassName={(p) => (p.id === selected ? "row-selected" : "")}
                sx={{ border: 0, "& .MuiDataGrid-row": { cursor: "pointer" },
                  "& .MuiDataGrid-cell": { display: "flex", alignItems: "center" },
                  "& .row-selected": { bgcolor: "action.selected" },
                  "& .MuiDataGrid-columnHeaderTitle": { fontWeight: 700 },
                  "& .MuiDataGrid-cell:focus, & .MuiDataGrid-cell:focus-within": { outline: "none" } }} />
            </Box>
            <Box sx={{ borderTop: 1, borderColor: "divider" }}>
              <TablePager count={rows.length} page={pager.page} pageSize={pager.pageSize} itemLabel="IPOs"
                onPageChange={pager.setPage} onPageSizeChange={pager.setPageSize} />
            </Box>
            </>
            )}
            </>
          )}
        </Card>
      )}
      {selected && data?.length ? <IpoDetail key={selected} ipoId={selected} /> : null}
    </Box>
  );
}
