import { createColumnHelper, createSortedRowModel, rowSortingFeature, sortFns, tableFeatures, useTable } from "@tanstack/react-table";
import type { ColumnDef, RowData, SortingState } from "@tanstack/react-table";
import { ArrowDown, ArrowUp } from "lucide-react";
import { useState } from "react";
import { cx } from "./index";

export const features = tableFeatures({ rowSortingFeature, sortedRowModel: createSortedRowModel(), sortFns });
export { createColumnHelper };
export type { RowData };
export type Col<T extends RowData> = ColumnDef<typeof features, T>;

/** Compact, sortable table. Rows scroll horizontally on small screens instead of breaking the layout. */
export function DataTable<T extends RowData>({ data, columns, onRow, empty, dense = true }: { data: T[]; columns: Col<T>[]; onRow?: (row: T) => void; empty?: string; dense?: boolean }) {
  const [sorting, setSorting] = useState<SortingState>([]);
  const table = useTable({
    features, columns, data,
    state: { sorting }, onSortingChange: setSorting,
  } as never);
  const rows = table.getRowModel().rows;
  return (
    <div className="overflow-x-auto rounded-md border border-line">
      <table className="w-full min-w-[640px] border-collapse text-sm">
        <thead className="bg-raised text-left text-xs uppercase tracking-wide text-muted">
          {table.getHeaderGroups().map((g) => (
            <tr key={g.id}>
              {g.headers.map((h) => {
                const dir = h.column.getIsSorted();
                return (
                  <th key={h.id} scope="col" aria-sort={dir === "asc" ? "ascending" : dir === "desc" ? "descending" : "none"} className="whitespace-nowrap px-3 py-2 font-medium">
                    {h.column.getCanSort() ? (
                      <button className="inline-flex items-center gap-1 hover:text-ink" onClick={h.column.getToggleSortingHandler()}>
                        <table.FlexRender header={h} />
                        {dir === "asc" ? <ArrowUp className="h-3 w-3" /> : dir === "desc" ? <ArrowDown className="h-3 w-3" /> : null}
                      </button>
                    ) : <table.FlexRender header={h} />}
                  </th>
                );
              })}
            </tr>
          ))}
        </thead>
        <tbody>
          {rows.length === 0 && <tr><td colSpan={columns.length} className="px-3 py-8 text-center text-muted">{empty ?? "Nothing to show."}</td></tr>}
          {rows.map((r) => (
            <tr key={r.id} onClick={onRow ? () => onRow(r.original as T) : undefined}
              className={cx("border-t border-line", onRow && "cursor-pointer hover:bg-raised/60")}>
              {r.getAllCells().map((c) => <td key={c.id} className={cx("px-3 align-middle", dense ? "py-1.5" : "py-3")}><table.FlexRender cell={c} /></td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
