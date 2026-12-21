import { useEffect, useState } from "react";
import { Box, ButtonBase, MenuItem, Select, Stack, Typography } from "@mui/material";
import usePagination from "@mui/material/usePagination";
import ChevronLeft from "@mui/icons-material/ChevronLeft";
import ChevronRight from "@mui/icons-material/ChevronRight";

export const PAGE_SIZES = [5, 10, 25, 50];

/** Front-end paging state for `count` rows. Goes back to the first page when the
 *  rows change size (e.g. another view) and keeps the page in range.            */
export function usePager(count: number, initialSize = 10) {
  const [pageSize, setPageSize] = useState(initialSize);
  const [page, setPage] = useState(0); // zero-based
  useEffect(() => setPage(0), [count]);
  const last = Math.max(0, Math.ceil(count / pageSize) - 1);
  const safePage = Math.min(page, last);
  return {
    page: safePage,
    pageSize,
    start: safePage * pageSize,
    end: Math.min(count, (safePage + 1) * pageSize),
    setPage,
    setPageSize: (n: number) => { setPageSize(n); setPage(0); },
  };
}

const square = {
  minWidth: 36, height: 36, px: 1, borderRadius: 2, fontSize: 14, fontWeight: 600,
  border: 1, borderColor: "divider", color: "text.primary", bgcolor: "background.paper",
  transition: "background-color .15s, border-color .15s",
  "&:hover": { bgcolor: "action.hover" },
  "&.Mui-disabled": { color: "text.disabled", opacity: 0.6 },
} as const;

/** "Showing 1–5 of 12 IPOs   Rows per page [5 ▾]   ‹ 1 2 3 ›" */
export function TablePager({ count, page, pageSize, onPageChange, onPageSizeChange, itemLabel = "rows",
  pageSizes = PAGE_SIZES }: {
  count: number;
  page: number;
  pageSize: number;
  onPageChange: (page: number) => void;
  onPageSizeChange: (size: number) => void;
  itemLabel?: string;
  pageSizes?: number[];
}) {
  const pages = Math.max(1, Math.ceil(count / pageSize));
  const { items } = usePagination({
    count: pages, page: page + 1, siblingCount: 1, boundaryCount: 1,
    onChange: (_e, p) => onPageChange(p - 1),
  });
  const from = count ? page * pageSize + 1 : 0;
  const to = Math.min(count, (page + 1) * pageSize);
  const sizes = pageSizes.includes(pageSize) ? pageSizes : [...pageSizes, pageSize].sort((a, b) => a - b);

  return (
    <Stack direction={{ xs: "column", sm: "row" }} spacing={1.5}
      sx={{ alignItems: { xs: "flex-start", sm: "center" }, justifyContent: "space-between", px: 1.5, py: 1.25 }}>
      <Typography variant="body2" color="text.secondary">
        Showing <Box component="b" sx={{ color: "text.primary" }}>{from}–{to}</Box> of{" "}
        <Box component="b" sx={{ color: "text.primary" }}>{count}</Box> {itemLabel}
      </Typography>

      <Stack direction="row" spacing={2} sx={{ alignItems: "center", flexWrap: "wrap", rowGap: 1 }}>
        <Stack direction="row" spacing={1.25} sx={{ alignItems: "center" }}>
          <Typography variant="body2" color="text.secondary" sx={{ whiteSpace: "nowrap" }}>Rows per page</Typography>
          <Select size="small" value={pageSize} onChange={(e) => onPageSizeChange(Number(e.target.value))}
            inputProps={{ "aria-label": "Rows per page" }}
            sx={{ minWidth: 84, height: 36, borderRadius: 2, fontSize: 14, bgcolor: "background.paper",
              "& .MuiOutlinedInput-notchedOutline": { borderColor: "divider" } }}>
            {sizes.map((n) => <MenuItem key={n} value={n}>{n}</MenuItem>)}
          </Select>
        </Stack>

        <Stack component="nav" aria-label="Table pages" direction="row" spacing={0.75} sx={{ alignItems: "center" }}>
          {items.map(({ page: p, type, selected, ...item }, i) => {
            if (type === "start-ellipsis" || type === "end-ellipsis") {
              return <Typography key={i} color="text.secondary" sx={{ px: 0.5 }}>…</Typography>;
            }
            if (type === "previous" || type === "next") {
              return (
                <ButtonBase key={i} {...item} aria-label={type === "previous" ? "Previous page" : "Next page"} sx={square}>
                  {type === "previous" ? <ChevronLeft fontSize="small" /> : <ChevronRight fontSize="small" />}
                </ButtonBase>
              );
            }
            if (type !== "page") return null;
            return (
              <ButtonBase key={i} {...item} aria-current={selected ? "page" : undefined} sx={{
                ...square,
                ...(selected ? {
                  bgcolor: "primary.main", borderColor: "primary.main", color: "primary.contrastText",
                  "&:hover": { bgcolor: "primary.dark" },
                } : {}),
              }}>
                {p}
              </ButtonBase>
            );
          })}
        </Stack>
      </Stack>
    </Stack>
  );
}
