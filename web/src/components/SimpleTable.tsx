import { useEffect, useMemo, useState, type ReactNode } from "react";
import {
  Box,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
} from "@mui/material";
import { useTones } from "./ui";
import { PAGE_SIZES, TablePager, usePager } from "./TablePager";
import { matchesQuery, searchPlaceholder, TableSearch } from "./TableSearch";
import type { Tone } from "../theme";

export interface Col<R> {
  key: string;
  label: ReactNode;
  align?: "left" | "right" | "center";
  render?: (r: R) => ReactNode;
  width?: number | string;
  /** Include this column in the table's search. `true` searches the raw value; a function returns the
   *  text to search (e.g. the displayed date as well as the raw one). */
  search?: true | ((r: R) => string | null | undefined);
  /** Name used in the search placeholder; defaults to the column label when it is plain text. */
  searchLabel?: string;
}

/** Compact read-only table, searched and paged in the browser. `rowTone` tints whole rows (e.g. watchlist anchors).
 *  `onRowClick` and `selected` use the row's index in `rows`, not its index on the page or in the search results.
 *  The search box appears when a column has `search`; the pager when the rows don't fit on the smallest page. */
export function SimpleTable<R extends Record<string, unknown>>({
  rows,
  cols,
  rowTone,
  onRowClick,
  selected,
  maxHeight,
  pageSize = 10,
  itemLabel = "rows",
}: {
  rows: R[];
  cols: Col<R>[];
  rowTone?: (r: R) => Tone | undefined;
  onRowClick?: (r: R, i: number) => void;
  selected?: number | null;
  maxHeight?: number;
  pageSize?: number;
  itemLabel?: string;
}) {
  const t = useTones();
  const [query, setQuery] = useState("");

  const searchCols = cols.filter((c) => c.search);
  const placeholder = searchPlaceholder(
    searchCols.map(
      (c) => c.searchLabel ?? (typeof c.label === "string" ? c.label : c.key)
    )
  );

  // Keep each row's index in `rows` so clicks and selection still point at the right row.
  const matches = useMemo(() => {
    const all = rows.map((r, i) => ({ r, i }));
    if (!query.trim() || !searchCols.length) return all;
    return all.filter(({ r }) =>
      matchesQuery(
        searchCols.map((c) => {
          const raw = r[c.key];
          const text = c.search === true ? undefined : c.search!(r);
          return [raw == null ? "" : String(raw), text ?? ""].join(" ");
        }),
        query
      )
    );
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [rows, query, cols]);

  const pager = usePager(matches.length, pageSize);
  useEffect(() => pager.setPage(0), [query]); // eslint-disable-line react-hooks/exhaustive-deps
  const paged = rows.length > PAGE_SIZES[0];
  const shown = paged ? matches.slice(pager.start, pager.end) : matches;

  return (
    <Box
      sx={{
        border: 1,
        borderColor: "divider",
        borderRadius: 3,
        my: 1,
        overflow: "hidden",
      }}
    >
      {searchCols.length > 0 && (
        <Box
          sx={{ p: 1.25, borderBottom: 1, borderColor: "divider", width: "100%" }}
        >
          <TableSearch value={query} onChange={setQuery} placeholder={placeholder} />
        </Box>
      )}
      <TableContainer sx={{ maxHeight }}>
        <Table size="small" stickyHeader>
          <TableHead>
            <TableRow>
              {cols.map((c) => (
                <TableCell
                  key={c.key}
                  align={c.align}
                  sx={{
                    fontWeight: 700,
                    whiteSpace: "nowrap",
                    width: c.width,
                    bgcolor: "background.paper",
                  }}
                >
                  {c.label}
                </TableCell>
              ))}
            </TableRow>
          </TableHead>
          <TableBody>
            {shown.length === 0 && (
              <TableRow>
                <TableCell
                  colSpan={cols.length}
                  align="center"
                  sx={{ py: 3, color: "text.secondary", borderBottom: 0 }}
                >
                  No {itemLabel} match “{query.trim()}”.
                </TableCell>
              </TableRow>
            )}
            {shown.map(({ r, i }) => {
              const tone = rowTone?.(r);
              return (
                <TableRow
                  key={i}
                  hover={!!onRowClick}
                  onClick={onRowClick ? () => onRowClick(r, i) : undefined}
                  selected={selected === i}
                  sx={{
                    cursor: onRowClick ? "pointer" : undefined,
                    ...(tone ? { bgcolor: t[tone].bg } : {}),
                    "&:last-child td": { borderBottom: 0 },
                  }}
                >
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
      {paged && matches.length > 0 && (
        <Box sx={{ borderTop: 1, borderColor: "divider" }}>
          <TablePager
            count={matches.length}
            page={pager.page}
            pageSize={pager.pageSize}
            itemLabel={itemLabel}
            onPageChange={pager.setPage}
            onPageSizeChange={pager.setPageSize}
          />
        </Box>
      )}
    </Box>
  );
}
