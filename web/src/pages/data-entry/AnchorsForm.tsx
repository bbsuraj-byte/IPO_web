import { useState } from "react";
import {
  Accordion, AccordionDetails, AccordionSummary, Alert, Box, Button, IconButton, MenuItem, Stack, Table, TableBody,
  TableCell, TableContainer, TableHead, TableRow, TextField, ToggleButton, ToggleButtonGroup, Tooltip, Typography,
} from "@mui/material";
import Add from "@mui/icons-material/Add";
import DeleteOutline from "@mui/icons-material/DeleteOutlined";
import ExpandMore from "@mui/icons-material/ExpandMore";
import UploadFile from "@mui/icons-material/UploadFile";
import { api } from "../../api";
import { DateField, FieldRow, IpoPicker, today, toNum, useSave, type IpoOption } from "./shared";

interface Row {
  disclosed_investor_name: string;
  shares_allocated: string;
  allocation_percent: string;
  allocation_amount: string;
}

const blank = (): Row => ({ disclosed_investor_name: "", shares_allocated: "", allocation_percent: "", allocation_amount: "" });
const str = (v: unknown) => (v == null ? "" : String(v));
const fromParsed = (rows: Record<string, unknown>[]): Row[] =>
  rows.length
    ? rows.map((r) => ({
      disclosed_investor_name: str(r.disclosed_investor_name), shares_allocated: str(r.shares_allocated),
      allocation_percent: str(r.allocation_percent), allocation_amount: str(r.allocation_amount),
    }))
    : [blank()];

type Mode = "paste" | "pdf" | "type";

export default function AnchorsForm({ options }: { options: IpoOption[] }) {
  const [ipoId, setIpoId] = useState<number | null>(options[0]?.ipo_id ?? null);
  const [mode, setMode] = useState<Mode>("paste");
  const [text, setText] = useState("");
  const [pdfText, setPdfText] = useState<string | null>(null);
  const [rows, setRows] = useState<Row[]>([blank()]);
  const [docUrl, setDocUrl] = useState("");
  const [discDate, setDiscDate] = useState(today());
  const [vstat, setVstat] = useState("manually checked");
  const [parsing, setParsing] = useState(false);
  const [parseMsg, setParseMsg] = useState<{ kind: "info" | "error"; text: string } | null>(null);
  const { run, busy, box, clear } = useSave();

  if (!options.length) return <Alert severity="info">Add an IPO first.</Alert>;

  const parsed = (r: { rows: Record<string, unknown>[] }) => {
    setRows(fromParsed(r.rows));
    setParseMsg(r.rows.length
      ? { kind: "info", text: `Read ${r.rows.length} row(s). Check them below before saving.` }
      : { kind: "error", text: "No rows recognised. Type them in the table below instead." });
  };

  const parseText = async () => {
    if (!ipoId || !text.trim()) return;
    setParsing(true); setParseMsg(null); clear();
    try {
      parsed(await api("/api/data-entry/anchors/parse-text", { method: "POST", body: JSON.stringify({ ipo_id: ipoId, text }) }));
    } catch (e) {
      setParseMsg({ kind: "error", text: e instanceof Error ? e.message : String(e) });
    } finally {
      setParsing(false);
    }
  };

  const parsePdf = async (file: File) => {
    if (!ipoId) return;
    setParsing(true); setParseMsg(null); setPdfText(null); clear();
    try {
      const fd = new FormData();
      fd.append("ipo_id", String(ipoId));
      fd.append("file", file);
      const r = await fetch("/api/data-entry/anchors/parse-pdf", { method: "POST", body: fd });
      const b = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(b?.detail ?? `${r.status} ${r.statusText}`);
      setPdfText(b.text);
      parsed(b);
    } catch (e) {
      setParseMsg({ kind: "error", text: e instanceof Error ? e.message : String(e) });
    } finally {
      setParsing(false);
    }
  };

  const setCell = (i: number, k: keyof Row, v: string) => setRows((rs) => rs.map((r, j) => (j === i ? { ...r, [k]: v } : r)));
  const filled = rows.filter((r) => r.disclosed_investor_name.trim());

  const save = () => {
    if (!ipoId) return;
    run(() => api("/api/data-entry/anchors", {
      method: "POST",
      body: JSON.stringify({
        ipo_id: ipoId, document_url: docUrl || null, disclosure_date: discDate || null, verification_status: vstat,
        rows: filled.map((r) => ({
          disclosed_investor_name: r.disclosed_investor_name.trim(), shares_allocated: toNum(r.shares_allocated),
          allocation_percent: toNum(r.allocation_percent), allocation_amount: toNum(r.allocation_amount),
        })),
      }),
    }));
  };

  return (
    <>
      <IpoPicker options={options} value={ipoId} onChange={(id) => { setIpoId(id); clear(); }} />
      <ToggleButtonGroup exclusive size="small" value={mode} onChange={(_e, m) => m && setMode(m)} sx={{ mb: 2 }}>
        <ToggleButton value="paste">Paste table text</ToggleButton>
        <ToggleButton value="pdf">Upload PDF</ToggleButton>
        <ToggleButton value="type">Type rows</ToggleButton>
      </ToggleButtonGroup>

      {mode === "paste" && (
        <Box sx={{ mb: 2 }}>
          <TextField multiline minRows={7} fullWidth value={text} onChange={(e) => setText(e.target.value)}
            label="Paste rows from the anchor allocation document (name, shares, %, amount — one investor per line)" />
          <Button sx={{ mt: 1 }} variant="outlined" onClick={parseText} disabled={parsing || !text.trim() || !ipoId}>
            {parsing ? "Reading…" : "Read rows"}
          </Button>
        </Box>
      )}
      {mode === "pdf" && (
        <Box sx={{ mb: 2 }}>
          <Button component="label" variant="outlined" startIcon={<UploadFile />} disabled={parsing || !ipoId}>
            {parsing ? "Reading…" : "Choose anchor allocation PDF"}
            <input hidden type="file" accept="application/pdf,.pdf"
              onChange={(e) => { const f = e.target.files?.[0]; if (f) parsePdf(f); e.target.value = ""; }} />
          </Button>
          {pdfText != null && (
            <Accordion sx={{ mt: 1.5 }} disableGutters>
              <AccordionSummary expandIcon={<ExpandMore />}>Extracted text</AccordionSummary>
              <AccordionDetails>
                <Box component="pre" sx={{ m: 0, fontSize: 12, whiteSpace: "pre-wrap", maxHeight: 320, overflow: "auto" }}>
                  {pdfText || "(no text in this PDF — it may be scanned; type the rows instead)"}
                </Box>
              </AccordionDetails>
            </Accordion>
          )}
        </Box>
      )}
      {parseMsg && <Alert severity={parseMsg.kind} sx={{ mb: 2 }}>{parseMsg.text}</Alert>}

      <Typography sx={{ fontWeight: 700, mb: 1 }}>
        Review and correct before saving (names are stored exactly as written here):
      </Typography>
      <TableContainer sx={{ border: 1, borderColor: "divider", borderRadius: 3, mb: 1 }}>
        <Table size="small">
          <TableHead>
            <TableRow>
              <TableCell sx={{ fontWeight: 700 }}>Investor name (as disclosed)</TableCell>
              <TableCell sx={{ fontWeight: 700, width: 150 }}>Shares</TableCell>
              <TableCell sx={{ fontWeight: 700, width: 120 }}>% of anchor</TableCell>
              <TableCell sx={{ fontWeight: 700, width: 170 }}>Amount ₹</TableCell>
              <TableCell sx={{ width: 48 }} />
            </TableRow>
          </TableHead>
          <TableBody>
            {rows.map((r, i) => (
              <TableRow key={i}>
                <TableCell>
                  <TextField variant="standard" fullWidth value={r.disclosed_investor_name}
                    onChange={(e) => setCell(i, "disclosed_investor_name", e.target.value)}
                    slotProps={{ htmlInput: { "aria-label": `Row ${i + 1} investor name` } }} />
                </TableCell>
                {(["shares_allocated", "allocation_percent", "allocation_amount"] as const).map((k) => (
                  <TableCell key={k}>
                    <TextField variant="standard" type="number" fullWidth value={r[k]} onChange={(e) => setCell(i, k, e.target.value)}
                      slotProps={{ htmlInput: { step: "any", "aria-label": `Row ${i + 1} ${k.replace(/_/g, " ")}` } }} />
                  </TableCell>
                ))}
                <TableCell>
                  <Tooltip title="Remove row">
                    <IconButton size="small" aria-label={`Remove row ${i + 1}`}
                      onClick={() => setRows((rs) => (rs.length > 1 ? rs.filter((_, j) => j !== i) : [blank()]))}>
                      <DeleteOutline fontSize="small" />
                    </IconButton>
                  </Tooltip>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </TableContainer>
      <Button size="small" startIcon={<Add />} onClick={() => setRows((rs) => [...rs, blank()])} sx={{ mb: 2 }}>
        Add row
      </Button>

      <FieldRow min={240}>
        <TextField label="Document URL / reference" size="small" value={docUrl} onChange={(e) => setDocUrl(e.target.value)} />
        <DateField label="Disclosure date" value={discDate} onChange={setDiscDate} />
        <TextField select label="Verification" size="small" value={vstat} onChange={(e) => setVstat(e.target.value)}>
          {["manually checked", "official", "parsed - needs review"].map((v) => <MenuItem key={v} value={v}>{v}</MenuItem>)}
        </TextField>
      </FieldRow>
      <Stack direction="row" spacing={2} sx={{ alignItems: "center" }}>
        <Button variant="contained" onClick={save} disabled={busy || !ipoId}>
          {busy ? "Saving…" : "Save anchor allocations"}
        </Button>
        <Typography variant="body2" color="text.secondary">{filled.length} row(s) with a name will be saved.</Typography>
      </Stack>
      {box}
    </>
  );
}
