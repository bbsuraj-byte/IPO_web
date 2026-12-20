import { useState, type ReactNode } from "react";
import { useNavigate } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Badge, Box, Button, Divider, IconButton, List, ListItemButton, ListItemIcon, ListItemText, Popover, Stack, Tooltip,
  Typography,
} from "@mui/material";
import NotificationsNone from "@mui/icons-material/NotificationsNone";
import NotificationsActive from "@mui/icons-material/NotificationsActive";
import FiberNew from "@mui/icons-material/FiberNew";
import Anchor from "@mui/icons-material/Anchor";
import Star from "@mui/icons-material/Star";
import HelpOutline from "@mui/icons-material/HelpOutlined";
import Info from "@mui/icons-material/InfoOutlined";
import { api } from "../api";
import { when } from "../format";

interface AlertRow { alert_id: number; kind: string; created_at: string; message: string; ipo_id: number | null }

const KINDS: Record<string, { label: string; icon: ReactNode }> = {
  ipo_new: { label: "New IPO", icon: <FiberNew color="primary" /> },
  anchor_new: { label: "Anchor report", icon: <Anchor color="info" /> },
  anchor_match: { label: "Watchlist anchor", icon: <Star color="warning" /> },
  anchor_suggested: { label: "Name to review", icon: <HelpOutline color="secondary" /> },
};

const KEY = ["/api/alerts"];

/** Bell in the top bar: unseen alerts from the monitor, with a count badge. Clicking an alert opens its IPO. */
export function NotificationsBell() {
  const qc = useQueryClient();
  const nav = useNavigate();
  const [anchor, setAnchor] = useState<HTMLElement | null>(null);
  const { data = [] } = useQuery<AlertRow[]>({
    queryKey: KEY,
    queryFn: () => api<AlertRow[]>("/api/alerts"),
    refetchInterval: 60_000, // pick up alerts from the monitor without a reload
  });
  const n = data.length;

  const markSeen = async () => {
    await api("/api/alerts/mark-seen", { method: "POST" });
    await qc.invalidateQueries({ queryKey: KEY });
  };

  return (
    <>
      <Tooltip title={n ? `${n} new notification${n === 1 ? "" : "s"}` : "Notifications"}>
        <IconButton color="inherit" onClick={(e) => setAnchor(e.currentTarget)}
          aria-label={n ? `Notifications, ${n} new` : "Notifications"} aria-haspopup="dialog">
          <Badge badgeContent={n} color="error" max={99}>
            {n ? <NotificationsActive /> : <NotificationsNone />}
          </Badge>
        </IconButton>
      </Tooltip>
      <Popover open={!!anchor} anchorEl={anchor} onClose={() => setAnchor(null)}
        anchorOrigin={{ vertical: "bottom", horizontal: "right" }} transformOrigin={{ vertical: "top", horizontal: "right" }}
        slotProps={{ paper: { sx: { width: { xs: "calc(100vw - 32px)", sm: 400 }, maxHeight: 480, borderRadius: "16px", mt: 1,
          display: "flex", flexDirection: "column" } } }}>
        <Stack direction="row" sx={{ alignItems: "center", px: 2, py: 1.25 }}>
          <Typography sx={{ fontWeight: 700, flexGrow: 1 }}>Notifications</Typography>
          {n > 0 && <Button size="small" onClick={markSeen}>Mark all as seen</Button>}
        </Stack>
        <Divider />
        {!n ? (
          <Box sx={{ p: 4, textAlign: "center" }}>
            <NotificationsNone sx={{ fontSize: 36, color: "text.disabled" }} />
            <Typography variant="body2" color="text.secondary">You're all caught up.</Typography>
          </Box>
        ) : (
          <List dense disablePadding sx={{ overflowY: "auto" }}>
            {data.map((a) => {
              const k = KINDS[a.kind] ?? { label: a.kind, icon: <Info color="action" /> };
              return (
                <ListItemButton key={a.alert_id} divider
                  onClick={() => { if (a.ipo_id != null) { nav(`/ipos/${a.ipo_id}?view=all`); setAnchor(null); } }}
                  sx={{ alignItems: "flex-start", py: 1.25, cursor: a.ipo_id != null ? "pointer" : "default" }}>
                  <ListItemIcon sx={{ minWidth: 36, mt: 0.25 }}>{k.icon}</ListItemIcon>
                  <ListItemText
                    primary={a.message}
                    secondary={`${k.label} · ${when(a.created_at.slice(0, 16))}`}
                    slotProps={{ primary: { sx: { fontSize: 13.5, lineHeight: 1.45 } },
                      secondary: { sx: { fontSize: 12, mt: 0.25 } } }} />
                </ListItemButton>
              );
            })}
          </List>
        )}
      </Popover>
    </>
  );
}
