import type { ReactNode } from "react";
import { Alert, Box, Card, Chip, CircularProgress, Stack, Tooltip, Typography } from "@mui/material";
import { useColorScheme } from "@mui/material/styles";
import InfoOutlined from "@mui/icons-material/InfoOutlined";
import { BAND_TONE, chartColors, tones, type Tone } from "../theme";

/** Resolved colour mode ("system" -> the OS setting). */
export function useMode(): "light" | "dark" {
  const { mode, systemMode } = useColorScheme();
  const m = mode === "system" ? systemMode : mode;
  return m === "dark" ? "dark" : "light";
}

export function useTones() {
  return tones(useMode());
}

export function useChartColors() {
  return chartColors(useMode());
}

/** Small stat card: label, big value, optional sub-line and help tooltip. */
export function Metric({ label, value, sub, help, tone }: {
  label: ReactNode;
  value: ReactNode;
  sub?: ReactNode;
  help?: string;
  tone?: Tone;
}) {
  const t = useTones();
  const s = tone ? t[tone] : null;
  return (
    <Card sx={{ p: 1.75, height: "100%", ...(s ? { bgcolor: s.bg, borderColor: s.border } : {}) }}>
      <Stack direction="row" spacing={0.5} sx={{ alignItems: "center" }}>
        <Typography variant="caption" color="text.secondary" sx={{ fontWeight: 600, lineHeight: 1.3 }}>
          {label}
        </Typography>
        {help && (
          <Tooltip title={help} arrow>
            <InfoOutlined sx={{ fontSize: 14, color: "text.secondary", cursor: "help" }} />
          </Tooltip>
        )}
      </Stack>
      <Typography sx={{ fontSize: "clamp(1.05rem, 1.5vw, 1.45rem)", fontWeight: 700, mt: 0.5, lineHeight: 1.25,
        overflowWrap: "anywhere", color: s ? s.fg : "text.primary" }}>
        {value}
      </Typography>
      {sub && (
        <Typography variant="caption" color="text.secondary" component="div" sx={{ mt: 0.25 }}>
          {sub}
        </Typography>
      )}
    </Card>
  );
}

/** Responsive row of metric cards. */
export function MetricRow({ children, min = 170 }: { children: ReactNode; min?: number }) {
  return (
    <Box sx={{ display: "grid", gap: 1.5, gridTemplateColumns: `repeat(auto-fill, minmax(${min}px, 1fr))`, mb: 2 }}>
      {children}
    </Box>
  );
}

/** Coloured box for summaries, warnings and flags. */
export function Callout({ tone = "blue", title, icon, children }: {
  tone?: Tone;
  title?: ReactNode;
  icon?: ReactNode;
  children?: ReactNode;
}) {
  const s = useTones()[tone];
  return (
    <Box sx={{ bgcolor: s.bg, border: 1, borderColor: s.border, borderRadius: 3, px: 2, py: 1.5, my: 1.25 }}>
      {title && (
        <Stack direction="row" spacing={1} sx={{ alignItems: "center", mb: children ? 0.5 : 0 }}>
          {icon}
          <Typography sx={{ fontWeight: 700, color: s.fg }}>{title}</Typography>
        </Stack>
      )}
      {children && <Box sx={{ color: "text.primary", fontSize: 14.5 }}>{children}</Box>}
    </Box>
  );
}

export function BulletList({ items }: { items: ReactNode[] }) {
  return (
    <Box component="ul" sx={{ m: 0, pl: 2.5, "& li": { my: 0.25 } }}>
      {items.map((x, i) => (
        <li key={i}>{x}</li>
      ))}
    </Box>
  );
}

export function BandChip({ band, size = "small" }: { band: string | null | undefined; size?: "small" | "medium" }) {
  const t = useTones();
  if (!band) return null;
  const s = t[BAND_TONE[band] ?? "grey"];
  return (
    <Chip size={size} label={band}
      sx={{ bgcolor: s.bg, color: s.fg, border: 1, borderColor: s.border, maxWidth: "100%" }} />
  );
}

/** Green / red text for gains. */
export function Gain({ v, digits = 1, suffix = "%" }: { v: number | null | undefined; digits?: number; suffix?: string }) {
  const t = useTones();
  if (v === null || v === undefined || !Number.isFinite(v)) return <span>–</span>;
  const color = v > 0 ? t.green.fg : v < 0 ? t.red.fg : undefined;
  return (
    <Box component="span" sx={{ color, fontWeight: 600 }}>
      {v > 0 ? "+" : ""}
      {v.toFixed(digits)}
      {suffix}
    </Box>
  );
}

export function Caption({ children }: { children: ReactNode }) {
  return (
    <Typography variant="body2" color="text.secondary" sx={{ mt: 1, mb: 1.5, fontSize: 13 }}>
      {children}
    </Typography>
  );
}

export function SectionTitle({ children, sx }: { children: ReactNode; sx?: object }) {
  return (
    <Typography variant="h6" sx={{ mt: 2.5, mb: 1.25, fontSize: 17, ...sx }}>
      {children}
    </Typography>
  );
}

export function Loading({ label = "Loading…" }: { label?: string }) {
  return (
    <Stack direction="row" spacing={1.5} sx={{ alignItems: "center", py: 4, justifyContent: "center", color: "text.secondary" }}>
      <CircularProgress size={20} />
      <Typography variant="body2">{label}</Typography>
    </Stack>
  );
}

export function ErrorBox({ error }: { error: unknown }) {
  return (
    <Alert severity="error" sx={{ my: 2 }}>
      Could not load data: {error instanceof Error ? error.message : String(error)}. Is the API server running?
    </Alert>
  );
}
