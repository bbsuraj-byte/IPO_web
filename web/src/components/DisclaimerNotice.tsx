import { useEffect, useState } from "react";
import { Alert, AlertTitle, Snackbar } from "@mui/material";

const KEY = "ipo-intelligence.disclaimerShown";
const AUTO_HIDE_MS = 6000;

function alreadyShown(): boolean {
  try { return sessionStorage.getItem(KEY) === "1"; } catch { return false; }
}

/** The disclaimer, shown once per browser session (sessionStorage: survives reloads in the same tab,
 *  a new tab or window counts as a new session). Closes after 6 s (the timer pauses while hovered)
 *  or with the close button.                                                                        */
export function DisclaimerNotice({ text, modelVersion, corner = "right" }: {
  text?: string;
  modelVersion?: string;
  corner?: "left" | "right"; // keep it clear of the navigation
}) {
  const [open, setOpen] = useState(false);

  useEffect(() => {
    if (!text || alreadyShown()) return;
    try { sessionStorage.setItem(KEY, "1"); } catch { /* storage blocked: shown once per page load instead */ }
    setOpen(true);
  }, [text]);

  if (!text) return null;
  return (
    <Snackbar open={open} autoHideDuration={AUTO_HIDE_MS}
      onClose={(_e, reason) => { if (reason !== "clickaway") setOpen(false); }}
      anchorOrigin={{ vertical: "bottom", horizontal: corner }}
      sx={{ maxWidth: { sm: 520 } }}>
      <Alert severity="info" variant="outlined" onClose={() => setOpen(false)}
        sx={{ bgcolor: "background.paper", boxShadow: 6, "& .MuiAlert-message": { fontSize: 13, lineHeight: 1.5 } }}>
        <AlertTitle sx={{ fontWeight: 700 }}>Research tool, not investment advice</AlertTitle>
        {text}
        {modelVersion && <><br /><b>Score model {modelVersion}</b></>}
      </Alert>
    </Snackbar>
  );
}
