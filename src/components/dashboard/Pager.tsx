import { ChevronLeft, ChevronRight } from "lucide-react";
import type { ReviewPage } from "@/lib/contracts";
import { cn } from "@/lib/utils";

const buttonClass = "p-1 rounded-md border border-border bg-card hover:bg-muted disabled:opacity-40";

interface PagerProps {
  data: ReviewPage;
  /** What is counted, such as "reviews". */
  noun: string;
  onPage: (page: number) => void;
  className?: string;
}

/** Nothing if one page is all. Without a total, as for Google reviews, it says only which page this is. */
export function Pager({ data: { items, page, page_size, has_next, total }, noun, onPage, className }: PagerProps) {
  if (page === 1 && !has_next) return null;
  const before = (page - 1) * page_size;
  return (
    <nav aria-label="Pages" className={cn("flex items-center justify-between px-5 py-3 text-xs text-muted-foreground", className)}>
      <span>{total === null ? `Page ${page}` : `Showing ${before + 1} to ${before + items.length} of ${total} ${noun}`}</span>
      <div className="flex items-center gap-2">
        <button aria-label="Previous page" onClick={() => onPage(page - 1)} disabled={page === 1} className={buttonClass}>
          <ChevronLeft className="size-4" />
        </button>
        {total !== null && (
          <span className="font-medium text-foreground">
            {page} / {Math.max(page, Math.ceil(total / page_size))}
          </span>
        )}
        <button aria-label="Next page" onClick={() => onPage(page + 1)} disabled={!has_next} className={buttonClass}>
          <ChevronRight className="size-4" />
        </button>
      </div>
    </nav>
  );
}
