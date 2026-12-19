import { createTheme } from "@mui/material/styles";

/* ------------------------------------------------------------------ palettes
   Light: soft blue-white page, white cards, indigo primary, slate text.
   Dark: deep navy page, slate-navy cards, periwinkle primary, cool light text.  */
export const theme = createTheme({
  cssVariables: { colorSchemeSelector: "class" },
  colorSchemes: {
    light: {
      palette: {
        primary: { main: "#4F6BED", light: "#7C93F5", dark: "#3448B8", contrastText: "#FFFFFF" },
        secondary: { main: "#D9468F", contrastText: "#FFFFFF" },
        success: { main: "#16A34A" },
        warning: { main: "#D97706" },
        error: { main: "#E11D48" },
        info: { main: "#2563EB" },
        background: { default: "#F5F7FC", paper: "#FFFFFF" },
        text: { primary: "#1F2937", secondary: "#5B6478" },
        divider: "#E3E8F2",
      },
    },
    dark: {
      palette: {
        primary: { main: "#8AA4FF", light: "#B3C3FF", dark: "#5F7BE6", contrastText: "#0B1220" },
        secondary: { main: "#F48FB1", contrastText: "#0B1220" },
        success: { main: "#4ADE80" },
        warning: { main: "#FBBF24" },
        error: { main: "#FB7185" },
        info: { main: "#60A5FA" },
        background: { default: "#0B1220", paper: "#131C2E" },
        text: { primary: "#E2E8F0", secondary: "#94A3B8" },
        divider: "rgba(148,163,184,0.16)",
      },
    },
  },
  shape: { borderRadius: 12 },
  typography: {
    fontFamily: '"Inter", "Segoe UI", system-ui, -apple-system, Roboto, sans-serif',
    h4: { fontWeight: 700, letterSpacing: -0.4 },
    h5: { fontWeight: 700, letterSpacing: -0.2 },
    h6: { fontWeight: 650 },
    subtitle2: { fontWeight: 650 },
    button: { textTransform: "none", fontWeight: 600 },
  },
  components: {
    MuiCard: { defaultProps: { variant: "outlined" } },
    MuiPaper: { styleOverrides: { root: { backgroundImage: "none" } } },
    MuiButton: { styleOverrides: { root: { borderRadius: 999 } } },
    MuiTab: { styleOverrides: { root: { textTransform: "none", fontWeight: 600, minHeight: 44 } } },
    MuiChip: { styleOverrides: { root: { fontWeight: 600 } } },
  },
});

/* ------------------------------------------------------------------ signal tones
   Soft backgrounds for callouts, bands and gain/loss, tuned separately per mode so
   they stay readable in dark mode without glowing.                                   */
export type Tone = "green" | "blue" | "amber" | "orange" | "red" | "violet" | "grey";
type ToneStyle = { bg: string; fg: string; border: string; solid: string };

const LIGHT: Record<Tone, ToneStyle> = {
  green: { bg: "#E7F8EE", fg: "#14532D", border: "#A7E8C1", solid: "#22C55E" },
  blue: { bg: "#E8EEFF", fg: "#1E3A8A", border: "#BFCDFB", solid: "#4F6BED" },
  amber: { bg: "#FFF7DB", fg: "#78350F", border: "#FCE3A0", solid: "#F59E0B" },
  orange: { bg: "#FFEEDF", fg: "#7C2D12", border: "#FDCBA0", solid: "#F97316" },
  red: { bg: "#FFE9EC", fg: "#881337", border: "#FBB7C2", solid: "#F43F5E" },
  violet: { bg: "#F1ECFF", fg: "#4C1D95", border: "#D5C8FB", solid: "#8B5CF6" },
  grey: { bg: "#F1F4F9", fg: "#334155", border: "#DCE2EC", solid: "#94A3B8" },
};
const DARK: Record<Tone, ToneStyle> = {
  green: { bg: "rgba(34,197,94,0.13)", fg: "#86EFAC", border: "rgba(34,197,94,0.35)", solid: "#4ADE80" },
  blue: { bg: "rgba(138,164,255,0.14)", fg: "#B3C3FF", border: "rgba(138,164,255,0.35)", solid: "#8AA4FF" },
  amber: { bg: "rgba(251,191,36,0.12)", fg: "#FCD34D", border: "rgba(251,191,36,0.32)", solid: "#FBBF24" },
  orange: { bg: "rgba(251,146,60,0.13)", fg: "#FDBA74", border: "rgba(251,146,60,0.33)", solid: "#FB923C" },
  red: { bg: "rgba(251,113,133,0.13)", fg: "#FDA4AF", border: "rgba(251,113,133,0.35)", solid: "#FB7185" },
  violet: { bg: "rgba(167,139,250,0.14)", fg: "#C4B5FD", border: "rgba(167,139,250,0.35)", solid: "#A78BFA" },
  grey: { bg: "rgba(148,163,184,0.10)", fg: "#CBD5E1", border: "rgba(148,163,184,0.25)", solid: "#64748B" },
};
export const tones = (mode: "light" | "dark") => (mode === "dark" ? DARK : LIGHT);

export const BAND_TONE: Record<string, Tone> = {
  // model v5
  "Strong demand": "green",
  "Good demand": "blue",
  "Modest demand": "amber",
  "Weak demand": "orange",
  "Red flag – check first": "red",
  "Waiting for bidding data": "grey",
  // model v4 (older snapshots)
  "Strong screening candidate": "green",
  "Watch closely": "blue",
  "Higher risk / weak signal": "amber",
  "Avoid candidate": "red",
  "Insufficient data": "grey",
  "Bidding open – provisional": "violet",
};

/* chart series colours per mode */
export const chartColors = (mode: "light" | "dark") =>
  mode === "dark"
    ? ["#8AA4FF", "#F48FB1", "#4ADE80", "#FBBF24", "#A78BFA", "#FB923C", "#2DD4BF", "#FB7185"]
    : ["#4F6BED", "#D9468F", "#16A34A", "#D97706", "#7C3AED", "#EA580C", "#0D9488", "#E11D48"];
