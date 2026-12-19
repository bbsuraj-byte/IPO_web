import type { ReactNode } from "react";
import { Table, TableBody, TableCell, TableContainer, TableHead, TableRow } from "@mui/material";
import { useTones } from "./ui";
import type { Tone } from "../theme";

export interface Col<R> {
  key: string;
  label: ReactNode;
  align?: "left" | "right" | "center";
  render?: (r: R) => ReactNode;
  width?: number | string;
}

/** Compact read-only table. `rowTone` tints whole rows (e.g. watchlist anchors). */
export function SimpleTable<R extends Record<string, unknown>>({ rows, cols, rowTone, onRowClick, selected, maxHeight }: {
  rows: R[];
  cols: Col<R>[];
  rowTone?: (r: R) => Tone | undefined;
  onRowClick?: (r: R, i: number) => void;
  selected?: number | null;
  maxHeight?: number;
}) {
  const t = useTones();
  return (
    <TableContainer sx={{ border: 1, borderColor: "divider", borderRadius: 3, maxHeight, my: 1 }}>
      <Table size="small" stickyHeader>
        <TableHead>
          <TableRow>
            {cols.map((c) => (
              <TableCell key={c.key} align={c.align} sx={{ fontWeight: 700, whiteSpace: "nowrap", width: c.width,
                bgcolor: "background.paper" }}>
                {c.label}
              </TableCell>
            ))}
          </TableRow>
        </TableHead>
        <TableBody>
          {rows.map((r, i) => {
            const tone = rowTone?.(r);
            return (
              <TableRow key={i} hover={!!onRowClick} onClick={onRowClick ? () => onRowClick(r, i) : undefined}
                selected={selected === i}
                sx={{ cursor: onRowClick ? "pointer" : undefined, ...(tone ? { bgcolor: t[tone].bg } : {}),
                  "&:last-child td": { borderBottom: 0 } }}>
                {cols.map((c) => (
                  <TableCell key={c.key} align={c.align}>
                    {c.render ? c.render(r) : ((r[c.key] as ReactNode) ?? "–")}
                  </TableCell>
                ))}
              </TableRow>
            );
          })}
        </TableBody>
      </Table>
    </TableContainer>
  );
}
