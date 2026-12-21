import { useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { Alert } from "@mui/material";

export type Msg = { severity: "success" | "error" | "info" | "warning"; text: string } | null;

/** Run a write, then refresh every query. Tracks busy state and a result message. */
export function useAction() {
  const qc = useQueryClient();
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<Msg>(null);
  const run = async <T,>(fn: () => Promise<T>, ok?: (r: T) => string) => {
    setBusy(true);
    setMsg(null);
    try {
      const r = await fn();
      await qc.invalidateQueries();
      if (ok) setMsg({ severity: "success", text: ok(r) });
      return r;
    } catch (e) {
      setMsg({ severity: "error", text: e instanceof Error ? e.message : String(e) });
      return undefined;
    } finally {
      setBusy(false);
    }
  };
  return { busy, msg, setMsg, run };
}

export function MsgBox({ msg, onClose }: { msg: Msg; onClose?: () => void }) {
  if (!msg) return null;
  return <Alert severity={msg.severity} onClose={onClose} sx={{ my: 1.5 }}>{msg.text}</Alert>;
}

export const post = (body: unknown) => ({ method: "POST", body: JSON.stringify(body) });
export const put = (body: unknown) => ({ method: "PUT", body: JSON.stringify(body) });
