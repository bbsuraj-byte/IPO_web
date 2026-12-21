import { useEffect, useState } from "react";
import {
  Alert, Box, Button, Card, Checkbox, Slider, Table, TableBody, TableCell, TableContainer, TableHead, TableRow, Typography,
} from "@mui/material";
import Search from "@mui/icons-material/Search";
import Save from "@mui/icons-material/Save";
import { api, useApi, type Json } from "../../api";
import { SimpleTable } from "../../components/SimpleTable";
import { Caption, ErrorBox, Loading, SectionTitle } from "../../components/ui";
import { MsgBox, post, useAction } from "./shared";

type Decision = "same" | "different";

/** Linked spellings of the same fund, and look-alike pairs waiting for review. */
export default function SpellingsTab() {
  const { data, isLoading, error } = useApi<Json>("/api/anchors/name-links");
  const act = useAction();
  const [show, setShow] = useState(60);
  const [dec, setDec] = useState<Record<number, Decision>>({});
  useEffect(() => setDec({}), [data]);

  const pending = (data?.pending ?? []) as Json[];
  const shown = pending.slice(0, show);
  const toggle = (i: number, d: Decision) => setDec((x) => {
    const n = { ...x };
    if (n[i] === d) delete n[i]; else n[i] = d;
    return n;
  });
  const chosen = Object.entries(dec).map(([i, d]) => ({ ...pending[Number(i)], d }));

  return (
    <>
      <Typography variant="body2" sx={{ mb: 1 }}>
        Anchor reports — especially scanned ones — spell the same fund in different ways ('MUTUL FUND', 'UITY FUND',
        'INNOV ATION', 'MIDCAP' / 'MID CAP'). Linked spellings count as one investor for watchlist matches and for the
        'proven anchor' record.
      </Typography>
      <Caption>
        Linked automatically: spacing, filler words (MF, A/C, &amp;) and small letter typos only. Never linked
        automatically: a different word or ending (LARGE CAP / LARGE MID CAP, SERIES V / SERIES VI, HDFC / IDFC) — those
        wait for your review below.
      </Caption>
      <Button variant="outlined" startIcon={<Search />} disabled={act.busy} title="Run after new anchor reports (the daily monitor also does this)."
        onClick={() => act.run(() => api<Json>("/api/anchors/name-links/find", post({})),
          (r) => `${r.auto_new} new spelling link(s) made automatically; ${r.rematched} allocation(s) re-matched.`)}>
        {act.busy ? "Working…" : "Find new spellings"}
      </Button>
      <MsgBox msg={act.msg} onClose={() => act.setMsg(null)} />

      {isLoading ? <Loading label="Comparing anchor names…" /> : error || !data ? <ErrorBox error={error} /> : (
        <>
          <SectionTitle>Review look-alike names ({pending.length})</SectionTitle>
          {pending.length === 0 ? <Alert severity="success">Nothing to review.</Alert> : (
            <>
              <Caption>
                Tick <b>Same investor</b> or <b>Different</b> for the pairs you are sure about, then save. Unticked pairs
                stay here. Typical traps: different scheme sizes (large / mid / small cap), series numbers, one-letter
                fund-house changes (UTI / ITI is usually OCR, HDFC / IDFC is not).
              </Caption>
              {pending.length > 20 && (
                <Box sx={{ maxWidth: 360, px: 1 }}>
                  <Typography variant="caption" color="text.secondary">Pairs to show: <b>{Math.min(show, pending.length)}</b></Typography>
                  <Slider size="small" min={20} max={Math.max(20, pending.length)} step={20} value={show}
                    onChange={(_e, v) => setShow(v as number)} valueLabelDisplay="auto" />
                </Box>
              )}
              <Card>
                <TableContainer sx={{ maxHeight: 560 }}>
                  <Table size="small" stickyHeader>
                    <TableHead>
                      <TableRow>
                        {["Same investor", "Different", "Name A", "Name B", "Similarity", "Uses A", "Uses B"].map((h) => (
                          <TableCell key={h} sx={{ fontWeight: 700, bgcolor: "background.paper", whiteSpace: "nowrap" }}>{h}</TableCell>
                        ))}
                      </TableRow>
                    </TableHead>
                    <TableBody>
                      {shown.map((p, i) => (
                        <TableRow key={`${p.key_a}|${p.key_b}`} hover>
                          <TableCell padding="checkbox" align="center">
                            <Checkbox color="success" checked={dec[i] === "same"} onChange={() => toggle(i, "same")}
                              slotProps={{ input: { "aria-label": "Same investor" } }} />
                          </TableCell>
                          <TableCell padding="checkbox" align="center">
                            <Checkbox color="error" checked={dec[i] === "different"} onChange={() => toggle(i, "different")}
                              slotProps={{ input: { "aria-label": "Different" } }} />
                          </TableCell>
                          <TableCell>{p.name_a}</TableCell>
                          <TableCell>{p.name_b}</TableCell>
                          <TableCell align="right">{Number(p.similarity).toFixed(3)}</TableCell>
                          <TableCell align="right">{p.uses_a}</TableCell>
                          <TableCell align="right">{p.uses_b}</TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                </TableContainer>
              </Card>
              <Button variant="contained" startIcon={<Save />} sx={{ mt: 1.5 }} disabled={!chosen.length || act.busy}
                onClick={() => act.run(
                  () => api<Json>("/api/anchors/name-links/decide", post(chosen.map((c) => ({
                    key_a: c.key_a, key_b: c.key_b, similarity: c.similarity, same: c.d === "same" })))),
                  (r) => `Saved: ${r.linked} linked, ${r.different} marked different; ${r.rematched} allocation(s) re-matched. ` +
                    "Past scores update with Backtest → Rebuild reconstructed scores.")}>
                Save decisions{chosen.length ? ` (${chosen.length})` : ""}
              </Button>
            </>
          )}
          <SectionTitle>Linked spellings ({(data.groups as Json[]).length} groups)</SectionTitle>
          {(data.groups as Json[]).length > 0 && (
            <SimpleTable rows={data.groups as Json[]} itemLabel="groups" cols={[
              { key: "main", label: "Main spelling", search: true },
              { key: "others", label: "Other spellings", search: true },
              { key: "spellings", label: "Spellings", align: "right" },
              { key: "allocations", label: "Allocations", align: "right" },
            ]} />
          )}
        </>
      )}
    </>
  );
}
