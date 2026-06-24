import { ReactNode } from "react";
import { cn } from "@/lib/utils";

const tones: Record<string, string> = {
  default: "bg-secondary text-secondary-foreground",
  positive: "bg-teal/10 text-teal",
  negative: "bg-destructive/10 text-destructive",
  neutral: "bg-secondary text-muted-foreground",
  posted: "bg-success/10 text-success",
  pending: "bg-warning/15 text-warning",
  failed: "bg-destructive/10 text-destructive",
  skipped: "bg-muted text-muted-foreground",
  paid: "bg-success/10 text-success",
  trial: "bg-bloom-soft text-bloom",
  cancelled: "bg-muted text-muted-foreground",
  active: "bg-success/10 text-success",
  suspended: "bg-destructive/10 text-destructive",
  connected: "bg-success/10 text-success",
  reconnect: "bg-warning/15 text-warning",
  syncfailed: "bg-destructive/10 text-destructive",
  bloom: "bg-bloom-soft text-bloom",
};

export function StatusBadge({ children, tone = "default", className }: { children: ReactNode; tone?: keyof typeof tones; className?: string }) {
  return (
    <span className={cn("inline-flex items-center gap-1 px-2 py-0.5 rounded text-[10px] font-bold uppercase tracking-wider", tones[tone] || tones.default, className)}>
      {children}
    </span>
  );
}

export function autoTone(label: string): keyof typeof tones {
  const k = label.toLowerCase().replace(/\s/g, "");
  if (k in tones) return k as keyof typeof tones;
  if (k === "needsreconnect") return "reconnect";
  return "default";
}
