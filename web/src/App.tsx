import { useState } from "react";
import { Navigate, Route, Routes, useLocation, useNavigate } from "react-router-dom";
import {
  AppBar, Box, Divider, Drawer, IconButton, List, ListItemButton, ListItemIcon, ListItemText, Stack, Toolbar,
  Tooltip, Typography, useMediaQuery,
} from "@mui/material";
import { useColorScheme, useTheme } from "@mui/material/styles";
import MenuIcon from "@mui/icons-material/Menu";
import ShowChart from "@mui/icons-material/ShowChart";
import Anchor from "@mui/icons-material/Anchor";
import EditNote from "@mui/icons-material/EditNote";
import Insights from "@mui/icons-material/Insights";
import MonitorHeart from "@mui/icons-material/MonitorHeart";
import AssignmentTurnedIn from "@mui/icons-material/AssignmentTurnedIn";
import DarkMode from "@mui/icons-material/DarkMode";
import LightMode from "@mui/icons-material/LightMode";
import SwapHoriz from "@mui/icons-material/SwapHoriz";
import { useApi } from "./api";
import { useMode } from "./components/ui";
import { DisclaimerNotice } from "./components/DisclaimerNotice";
import { useNavSide } from "./components/NavDock";
import { NotificationsBell } from "./components/NotificationsBell";
import IposPage from "./pages/ipos/IposPage";
import AnchorsPage from "./pages/anchors/AnchorsPage";
import DataEntryPage from "./pages/data-entry/DataEntryPage";
import BacktestPage from "./pages/backtest/BacktestPage";
import MonitorPage from "./pages/monitor/MonitorPage";
import MyApplicationsPage from "./pages/my-applications/MyApplicationsPage";

const DRAWER = 236;
const NAV = [
  { path: "/ipos", label: "IPOs", icon: <ShowChart /> },
  { path: "/my-applications", label: "My applications", icon: <AssignmentTurnedIn /> },
  { path: "/anchors", label: "Anchor investors", icon: <Anchor /> },
  { path: "/data-entry", label: "Data entry", icon: <EditNote /> },
  { path: "/backtest", label: "Backtest", icon: <Insights /> },
  { path: "/monitor", label: "Monitor & logs", icon: <MonitorHeart /> },
];

function ThemeToggle() {
  const { setMode } = useColorScheme();
  const mode = useMode();
  const next = mode === "dark" ? "light" : "dark";
  return (
    <Tooltip title={`Switch to ${next} mode`}>
      <IconButton onClick={() => setMode(next)} color="inherit" aria-label="toggle light/dark mode">
        {mode === "dark" ? <LightMode /> : <DarkMode />}
      </IconButton>
    </Tooltip>
  );
}

export default function App() {
  const theme = useTheme();
  const wide = useMediaQuery(theme.breakpoints.up("lg"));
  const [open, setOpen] = useState(false);
  const nav = useNavigate();
  const loc = useLocation();
  const [side, setSide] = useNavSide();
  const other = side === "left" ? "right" : "left";
  const { data: meta } = useApi<{ disclaimer: string; model_version: string }>("/api/meta");

  const drawer = (
    <Box sx={{ display: "flex", flexDirection: "column", height: "100%" }}>
      <Toolbar sx={{ gap: 1.25, pr: 1 }}>
        <Box component="img" src="/favicon.svg" sx={{ width: 30, height: 30 }} />
        <Typography sx={{ fontWeight: 800, letterSpacing: -0.3, flexGrow: 1 }} noWrap>IPO Intelligence</Typography>
        <Tooltip title={`Move navigation to the ${other}`}>
          <IconButton size="small" onClick={() => setSide(other)} aria-label={`Move navigation to the ${other}`}>
            <SwapHoriz fontSize="small" />
          </IconButton>
        </Tooltip>
      </Toolbar>
      <Divider />
      <List sx={{ px: 1, py: 1.5 }}>
        {NAV.map((n) => (
          <ListItemButton key={n.path} selected={loc.pathname.startsWith(n.path)}
            onClick={() => { nav(n.path); setOpen(false); }}
            sx={{ borderRadius: 2.5, mb: 0.5, "&.Mui-selected": { bgcolor: "action.selected" } }}>
            <ListItemIcon sx={{ minWidth: 38, color: loc.pathname.startsWith(n.path) ? "primary.main" : undefined }}>
              {n.icon}
            </ListItemIcon>
            <ListItemText primary={n.label} slotProps={{ primary: { sx: { fontWeight: 600, fontSize: 14.5 } } }} />
          </ListItemButton>
        ))}
      </List>
    </Box>
  );

  return (
    <Box sx={{ display: "flex", flexDirection: side === "right" ? "row-reverse" : "row", minHeight: "100vh",
      bgcolor: "background.default" }}>
      <AppBar position="fixed" color="inherit" elevation={0}
        sx={{ borderBottom: 1, borderColor: "divider", [side === "left" ? "ml" : "mr"]: { lg: `${DRAWER}px` }, width: { lg: `calc(100% - ${DRAWER}px)` },
          bgcolor: "background.paper" }}>
        <Toolbar>
          {!wide && side === "left" && (
            <IconButton edge="start" onClick={() => setOpen(true)} sx={{ mr: 1 }} aria-label="menu">
              <MenuIcon />
            </IconButton>
          )}
          <Typography variant="h6" sx={{ fontSize: 18 }}>
            {NAV.find((n) => loc.pathname.startsWith(n.path))?.label ?? "IPO Intelligence"}
          </Typography>
          <Stack direction="row" sx={{ ml: "auto" }}>
            <NotificationsBell />
            <ThemeToggle />
            {!wide && side === "right" && (
              <IconButton edge="end" onClick={() => setOpen(true)} sx={{ ml: 0.5 }} aria-label="menu">
                <MenuIcon />
              </IconButton>
            )}
          </Stack>
        </Toolbar>
      </AppBar>
      <Box component="nav" sx={{ width: { lg: DRAWER }, flexShrink: { lg: 0 } }}>
        {wide ? (
          <Drawer variant="permanent" open anchor={side}
            sx={{ "& .MuiDrawer-paper": { width: DRAWER, boxSizing: "border-box", borderColor: "divider" } }}>
            {drawer}
          </Drawer>
        ) : (
          <Drawer variant="temporary" anchor={side} open={open} onClose={() => setOpen(false)}
            sx={{ "& .MuiDrawer-paper": { width: DRAWER } }}>
            {drawer}
          </Drawer>
        )}
      </Box>
      <Box component="main" sx={{ flexGrow: 1, minWidth: 0, p: { xs: 2, md: 3 }, pt: { xs: 10, md: 11 } }}>
        <Routes>
          <Route path="/" element={<Navigate to="/ipos" replace />} />
          <Route path="/ipos" element={<IposPage />} />
          <Route path="/ipos/:id" element={<IposPage />} />
          <Route path="/anchors" element={<AnchorsPage />} />
          <Route path="/data-entry" element={<DataEntryPage />} />
          <Route path="/backtest" element={<BacktestPage />} />
          <Route path="/monitor" element={<MonitorPage />} />
          <Route path="/my-applications" element={<MyApplicationsPage />} />
          <Route path="*" element={<Navigate to="/ipos" replace />} />
        </Routes>
      </Box>
      <DisclaimerNotice text={meta?.disclaimer} modelVersion={meta?.model_version} corner={other} />
    </Box>
  );
}
