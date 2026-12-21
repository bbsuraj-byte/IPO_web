import { IconButton, InputAdornment, TextField } from "@mui/material";
import SearchIcon from "@mui/icons-material/Search";
import Close from "@mui/icons-material/Close";

/** "Search by IPO, symbol or band" from the searchable column names. */
export function searchPlaceholder(labels: string[]): string {
  const l = labels.filter(Boolean);
  if (!l.length) return "Search";
  return `Search by ${l.length === 1 ? l[0] : `${l.slice(0, -1).join(", ")} or ${l[l.length - 1]}`}`;
}

/** True when every word of `query` appears somewhere in `texts` (case-insensitive). Empty query matches all. */
export function matchesQuery(
  texts: (string | null | undefined)[],
  query: string
): boolean {
  const words = query.toLowerCase().split(/\s+/).filter(Boolean);
  if (!words.length) return true;
  const hay = texts.filter(Boolean).join(" \u0000 ").toLowerCase();
  return words.every((w) => hay.includes(w));
}

/** Search box for a table, with a clear button. The placeholder names the columns it searches. */
export function TableSearch({
  value,
  onChange,
  placeholder,
}: {
  value: string;
  onChange: (v: string) => void;
  placeholder: string;
}) {
  return (
    <TextField
      size="small"
      value={value}
      onChange={(e) => onChange(e.target.value)}
      placeholder={placeholder}
      onKeyDown={(e) => {
        if (e.key === "Escape" && value) {
          e.stopPropagation();
          onChange("");
        }
      }}
      sx={{
        width: { xs: "100%", sm: 380, md:"40%" },
        "& .MuiOutlinedInput-root": {
          borderRadius: 2,
          fontSize: 14,
          bgcolor: "background.paper",
        },
        "& .MuiOutlinedInput-notchedOutline": { borderColor: "divider" },
      }}
      slotProps={{
        htmlInput: { "aria-label": placeholder, enterKeyHint: "search" },
        input: {
          startAdornment: (
            <InputAdornment position="start">
              <SearchIcon fontSize="small" sx={{ color: "text.secondary" }} />
            </InputAdornment>
          ),
          endAdornment: value ? (
            <InputAdornment position="end">
              <IconButton
                size="small"
                edge="end"
                aria-label="Clear search"
                onClick={() => onChange("")}
              >
                <Close fontSize="small" />
              </IconButton>
            </InputAdornment>
          ) : null,
        },
      }}
    />
  );
}
