import { ReactNode } from "react";
import { cn } from "@/lib/utils";

export interface Column<T> {
  head: string;
  cell: (row: T) => ReactNode;
  className?: string;
}

export function AdminTable<T>({ rows, columns, rowKey, empty }: {
  rows: T[];
  columns: Column<T>[];
  rowKey: (row: T) => string | number;
  empty: string;
}) {
  return (
    <div className="card-soft overflow-x-auto">
      <table className="w-full text-sm">
        <thead className="text-[11px] uppercase tracking-wider text-muted-foreground bg-secondary/40">
          <tr>
            {columns.map((c) => (
              <th key={c.head} className="text-left px-4 py-3 font-bold whitespace-nowrap">{c.head}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.length === 0 ? (
            <tr>
              <td colSpan={columns.length} className="px-4 py-8 text-center text-muted-foreground">{empty}</td>
            </tr>
          ) : (
            rows.map((row) => (
              <tr key={rowKey(row)} className="border-b border-border/50 last:border-0">
                {columns.map((c) => (
                  <td key={c.head} className={cn("px-4 py-3 tabular-nums", c.className)}>{c.cell(row)}</td>
                ))}
              </tr>
            ))
          )}
        </tbody>
      </table>
    </div>
  );
}
