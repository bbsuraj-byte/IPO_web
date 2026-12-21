import { useEffect, useState } from "react";
import {
  Box, Button, Card, Checkbox, Stack, Table, TableBody, TableCell, TableContainer, TableHead, TableRow, TextField,
} from "@mui/material";
import { api, useApi, type Json } from "../../api";
import { ErrorBox, Loading, SectionTitle } from "../../components/ui";
import { MsgBox, post, put, useAction } from "./shared";

interface Row {
  investor_id: number;
  canonical_display_name: string;
  on_watchlist: boolean;
  list_type: string;
  aliases: string;
  notes: string;
}

/** Edit the watchlist (watchlist flag, list type, reviewed aliases as JSON, notes) and add investors. */
export default function ManageWatchlistTab() {
  const { data, isLoading, error } = useApi<Json[]>("/api/anchors/watchlist");
  const act = useAction();
  const [rows, setRows] = useState<Row[]>([]);
  const [dirty, setDirty] = useState(false);
  const [name, setName] = useState("");
  const [note, setNote] = useState("");
  useEffect(() => {
    if (data) {
      setRows(data.map((r) => ({ investor_id: r.investor_id, canonical_display_name: r.canonical_display_name,
        on_watchlist: !!r.on_watchlist, list_type: r.list_type ?? "", aliases: r.aliases ?? "[]", notes: r.notes ?? "" })));
      setDirty(false);
    }
  }, [data]);
  if (isLoading) return <Loading />;
  if (error || !data) return <ErrorBox error={error} />;

  const edit = (i: number, patch: Partial<Row>) => {
    setRows((rs) => rs.map((r, j) => (j === i ? { ...r, ...patch } : r)));
    setDirty(true);
  };
  const badJson = (s: string) => {
    try { return !Array.isArray(JSON.parse(s || "[]")); } catch { return true; }
  };

  return (
    <>
      <MsgBox msg={act.msg} onClose={() => act.setMsg(null)} />
      <Card>
        <TableContainer sx={{ maxHeight: 560 }}>
          <Table size="small" stickyHeader>
            <TableHead>
              <TableRow>
                {["ID", "Investor", "Watchlist", "List type", "Aliases (JSON list)", "Notes"].map((h) => (
                  <TableCell key={h} sx={{ fontWeight: 700, bgcolor: "background.paper", whiteSpace: "nowrap" }}>{h}</TableCell>
                ))}
              </TableRow>
            </TableHead>
            <TableBody>
              {rows.map((r, i) => (
                <TableRow key={r.investor_id}>
                  <TableCell>{r.investor_id}</TableCell>
                  <TableCell sx={{ fontWeight: 600, minWidth: 200 }}>{r.canonical_display_name}</TableCell>
                  <TableCell padding="checkbox">
                    <Checkbox checked={r.on_watchlist} onChange={(e) => edit(i, { on_watchlist: e.target.checked })}
                      slotProps={{ input: { "aria-label": `${r.canonical_display_name} on watchlist` } }} />
                  </TableCell>
                  <TableCell sx={{ minWidth: 120 }}>
                    <TextField size="small" variant="standard" value={r.list_type} fullWidth
                      onChange={(e) => edit(i, { list_type: e.target.value })} />
                  </TableCell>
                  <TableCell sx={{ minWidth: 280 }}>
                    <TextField size="small" variant="standard" value={r.aliases} fullWidth multiline maxRows={4}
                      error={badJson(r.aliases)} helperText={badJson(r.aliases) ? 'e.g. ["Name A", "Name B"]' : undefined}
                      onChange={(e) => edit(i, { aliases: e.target.value })} />
                  </TableCell>
                  <TableCell sx={{ minWidth: 220 }}>
                    <TextField size="small" variant="standard" value={r.notes} fullWidth multiline maxRows={4}
                      onChange={(e) => edit(i, { notes: e.target.value })} />
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </TableContainer>
      </Card>
      <Box sx={{ mt: 1.5 }}>
        <Button variant="contained" disabled={!dirty || act.busy} onClick={() => act.run(
          () => api<Json>("/api/anchors/watchlist", put(rows.map(({ canonical_display_name: _n, ...r }) => r))),
          (r) => "Saved." + (r.invalid_aliases.length ? ` Invalid alias JSON for: ${r.invalid_aliases.join(", ")}` : ""))}>
          Save watchlist changes
        </Button>
      </Box>

      <SectionTitle>Add investor</SectionTitle>
      <Stack direction={{ xs: "column", md: "row" }} spacing={1.5} sx={{ maxWidth: 900 }}>
        <TextField size="small" label="Exact disclosed legal name" value={name} onChange={(e) => setName(e.target.value)} sx={{ flexGrow: 1 }} />
        <TextField size="small" label="Evidence / notes" value={note} onChange={(e) => setNote(e.target.value)} sx={{ flexGrow: 1 }} />
        <Button variant="outlined" disabled={!name.trim() || act.busy} onClick={() => act.run(
          () => api<Json>("/api/anchors/investors", post({ name, notes: note })),
          (r) => { const n = name.trim(); setName(""); setNote(""); return r.added ? `Added ${n} to the watchlist.` : `${n} is already listed.`; })}>
          Add
        </Button>
      </Stack>
    </>
  );
}
