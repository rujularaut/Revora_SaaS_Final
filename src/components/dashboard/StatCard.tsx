import { ReactNode } from "react";
import type { LucideIcon } from "lucide-react";
import { cn } from "@/lib/utils";

export function StatCard({ label, value, hint, icon: Icon, trend, className }: { label: string; value: ReactNode; hint?: string; icon?: LucideIcon; trend?: string; className?: string }) {
  return (
    <div className={cn("card-soft p-5", className)}>
      <div className="flex items-center justify-between">
        <span className="text-xs font-medium uppercase tracking-wider text-muted-foreground">{label}</span>
        {Icon && <Icon className="size-4 text-muted-foreground" />}
      </div>
      <div className="mt-3 font-serif text-3xl tabular-nums">{value}</div>
      {(hint || trend) && (
        <div className="mt-1 text-xs flex justify-between">
          {hint && <span className="text-muted-foreground">{hint}</span>}
          {trend && <span className="text-teal font-medium">{trend}</span>}
        </div>
      )}
    </div>
  );
}

export function PageHeader({ title, subtitle, actions }: { title: string; subtitle?: string; actions?: ReactNode }) {
  return (
    <div className="flex flex-col md:flex-row md:items-end justify-between gap-4 mb-8">
      <div>
        <h1 className="font-serif text-3xl md:text-4xl">{title}</h1>
        {subtitle && <p className="mt-1.5 text-muted-foreground text-sm">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </div>
  );
}

export function EmptyState({ icon: Icon, title, message, action }: { icon?: LucideIcon; title: string; message: string; action?: ReactNode }) {
  return (
    <div className="card-soft p-12 text-center">
      {Icon && <div className="size-12 rounded-xl bg-bloom-soft text-bloom grid place-items-center mx-auto mb-4"><Icon className="size-6" /></div>}
      <h3 className="font-serif text-xl">{title}</h3>
      <p className="text-sm text-muted-foreground mt-2 max-w-sm mx-auto">{message}</p>
      {action && <div className="mt-6">{action}</div>}
    </div>
  );
}
