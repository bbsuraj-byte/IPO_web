import { Fragment, useEffect, useState, type ReactNode } from "react";
import { useQueryClient } from "@tanstack/react-query";
import {
  Accordion, AccordionDetails, AccordionSummary, Alert, Box, Button, Card, Chip, CircularProgress, Stack, Tooltip,
  Typography,
} from "@mui/material";
import ExpandMore from "@mui/icons-material/ExpandMore";
import PlayArrow from "@mui/icons-material/PlayArrow";
import Refresh from "@mui/icons-material/Refresh";
import { api, useApi, type Json } from "../../api";
import { SimpleTable } from "../../components/SimpleTable";
import { ErrorBox, Loading, SectionTitle } from "../../components/ui";
import { when } from "../../format";

interface Job {
  kind: "full" | "subscription" | null;
  running: boolean;
  started_at: string | null;
  finished_at: string | null;
  messages: string[];
  error: string | null;
}

const JOB_LABEL = { full: "Monitor run", subscription: "Subscription update" } as const;

function Code({ children, maxHeight }: { children: ReactNode; maxHeight?: number }) {
  return (
    <Box component="pre" sx={{ m: 0, p: 1.5, bgcolor: "action.hover", borderRadius: 2, fontSize: 12.5, lineHeight: 1.5,
      overflow: "auto", maxHeight, whiteSpace: "pre-wrap", wordBreak: "break-word", fontFamily: "ui-monospace, Consolas, monospace" }}>
      {children}
    </Box>
  );
}

/** **bold** and _italic_ inside one line of the report. Underscores inside a word (file names such as
 *  ipo_tracker_20261221.db) are not italics. */
function inline(s: string): ReactNode[] {
  return s.split(/(\*\*[^*]+\*\*|(?<![A-Za-z0-9])_[^_]+_(?![A-Za-z0-9]))/g).map((p, i) =>
    p.startsWith("**") && p.endsWith("**") ? <b key={i}>{p.slice(2, -2)}</b>
      : p.length > 2 && p.startsWith("_") && p.endsWith("_") ? <i key={i}>{p.slice(1, -1)}</i>
        : <Fragment key={i}>{p}</Fragment>);
}

/** The daily report uses only headings, bullet lists and bold/italic text. */
function Report({ text }: { text: string }) {
  const out: ReactNode[] = [];
  let list: string[] = [];
  const flush = () => {
    if (list.length) out.push(<Box component="ul" key={out.length} sx={{ m: 0, mb: 1.5, pl: 2.5, "& li": { my: 0.25 } }}>
      {list.map((l, i) => <li key={i}>{inline(l)}</li>)}</Box>);
    list = [];
  };
  for (const line of text.split(/\r?\n/)) {
    const h = line.match(/^(#{1,4})\s+(.*)/);
    if (/^\s*[-*]\s+/.test(line)) { list.push(line.replace(/^\s*[-*]\s+/, "")); continue; }
    flush();
    if (h) out.push(<Typography key={out.length} sx={{ fontWeight: 700, fontSize: h[1].length === 1 ? 18 : 15.5, mt: 1.5, mb: 0.75 }}>{inline(h[2])}</Typography>);
    else if (line.trim()) out.push(<Typography key={out.length} variant="body2" sx={{ mb: 1 }}>{inline(line)}</Typography>);
  }
  flush();
  return <Box sx={{ fontSize: 14 }}>{out}</Box>;
}

export default function MonitorPage() {
  const qc = useQueryClient();
  const { data, isLoading, error, refetch } = useApi<Json>("/api/monitor/status");
  const [job, setJob] = useState<Job | null>(null);
  const [startError, setStartError] = useState<string | null>(null);

  // pick up a job that was started before this page was opened, then poll while it runs
  useEffect(() => { api<Job>("/api/monitor/job").then(setJob).catch(() => undefined); }, []);
  useEffect(() => {
    if (!job?.running) return;
    const id = setInterval(async () => {
      const j = await api<Job>("/api/monitor/job").catch(() => null);
      if (!j) return;
      setJob(j);
      if (!j.running) { await qc.invalidateQueries(); refetch(); }
    }, 2000);
    return () => clearInterval(id);
  }, [job?.running, qc, refetch]);

  const start = async (kind: "full" | "subscription") => {
    setStartError(null);
    try { setJob(await api<Job>(`/api/monitor/run/${kind}`, { method: "POST" })); }
    catch (e) { setStartError(e instanceof Error ? e.message : String(e)); }
  };

  const runs: Json[] = data?.runs ?? [];
  const last = runs[0];
  const failed = runs.filter((r) => r.status !== "ok");

  return (
    <Box sx={{ maxWidth: 1200 }}>
      <Typography variant="h4" sx={{ fontSize: 28, fontWeight: 800, mb: 0.5 }}>Daily monitor</Typography>
      <Typography color="text.secondary" sx={{ mb: 2 }}>
        Runs automatically every day via Windows Task Scheduler. You can also run it now.
      </Typography>

      <Stack direction="row" spacing={1.5} sx={{ flexWrap: "wrap", rowGap: 1, mb: 2 }}>
        <Button variant="contained" startIcon={<PlayArrow />} disabled={job?.running} onClick={() => start("full")}>
          Run monitor now
        </Button>
        <Tooltip title="Fetch the latest subscription figures for IPOs open for bidding, then recalculate scores. Skips backup, other collectors and the daily report.">
          <span>
            <Button variant="outlined" startIcon={<Refresh />} disabled={job?.running} onClick={() => start("subscription")}>
              Update subscription only
            </Button>
          </span>
        </Tooltip>
      </Stack>
      {startError && <Alert severity="error" sx={{ mb: 2 }}>{startError}</Alert>}
      {job?.kind && (job.running ? (
        <Alert severity="info" icon={<CircularProgress size={18} />} sx={{ mb: 2 }}>
          {JOB_LABEL[job.kind]} in progress (started {when(job.started_at)}). This can take a few minutes; you can leave the page.
        </Alert>
      ) : (
        <Card sx={{ p: 2, mb: 2 }}>
          <Typography sx={{ fontWeight: 700, mb: 1 }}>
            {JOB_LABEL[job.kind]} finished {when(job.finished_at)}
          </Typography>
          {job.error ? <Alert severity="error"><Code>{job.error}</Code></Alert>
            : <Code maxHeight={360}>{job.messages.join("\n") || "(no messages)"}</Code>}
        </Card>
      ))}

      {isLoading ? <Loading /> : error || !data ? <ErrorBox error={error} /> : (
        <>
          {last && (last.status === "ok"
            ? <Alert severity="success">Latest run {when(last.started_at)}: all steps OK</Alert>
            : <Alert severity="warning">Latest run {when(last.started_at)}: {last.status}</Alert>)}

          <SectionTitle>Recent runs (history, newest first)</SectionTitle>
          {runs.length === 0 ? <Typography color="text.secondary">No runs recorded yet.</Typography> : (
            <SimpleTable rows={runs} itemLabel="runs" rowTone={(r) => (r.status !== "ok" ? "red" : undefined)} cols={[
              { key: "run_id", label: "Run", align: "right" },
              { key: "started_at", label: "Started", render: (r) => when(r.started_at), search: (r) => when(r.started_at) },
              { key: "finished_at", label: "Finished", render: (r) => when(r.finished_at) },
              { key: "status", label: "Status", search: true, render: (r) => r.status === "ok"
                ? <Chip size="small" color="success" variant="outlined" label="✅ ok" />
                : <Chip size="small" color="warning" variant="outlined" label={`⚠ ${r.status}`} /> },
            ]} />
          )}
          {failed.map((r) => (
            <Accordion key={r.run_id} disableGutters sx={{ mt: 1 }}>
              <AccordionSummary expandIcon={<ExpandMore />}>
                Why run #{r.run_id} ({when(r.started_at)}) failed
              </AccordionSummary>
              <AccordionDetails><Code>{r.errors.join("\n") || "(no error lines recorded)"}</Code></AccordionDetails>
            </Accordion>
          ))}

          {data.report && (
            <>
              <SectionTitle>Latest report ({data.report.name})</SectionTitle>
              <Card sx={{ p: 2.5 }}><Report text={data.report.text} /></Card>
            </>
          )}
          {data.log != null && (
            <>
              <SectionTitle>Log (last 80 lines)</SectionTitle>
              <Code maxHeight={480}>{data.log}</Code>
            </>
          )}
        </>
      )}
    </Box>
  );
}
