import { PageHeader } from "@/components/dashboard/StatCard";
import { StatusBadge } from "@/components/dashboard/StatusBadge";
import { adminUsers } from "@/lib/mock-data";
import { MoreHorizontal } from "lucide-react";

export default function AdminUsers() {
  return (
    <>
      <PageHeader title="Users" subtitle="Every business owner on the platform." />
      <div className="card-soft overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-sm min-w-[900px]">
            <thead className="text-[11px] uppercase tracking-wider text-muted-foreground bg-secondary/40">
              <tr>{["Name", "Country", "Plan", "Payment", "Connected", "Locations", "Last active", "Status", ""].map(h => <th key={h} className="text-left px-4 py-3 font-bold">{h}</th>)}</tr>
            </thead>
            <tbody>
              {adminUsers.map(u => (
                <tr key={u.id} className="border-b border-border/50 last:border-0 hover:bg-secondary/30">
                  <td className="px-4 py-3"><div className="font-medium">{u.name}</div><div className="text-xs text-muted-foreground">{u.email}</div></td>
                  <td className="px-4 py-3 text-muted-foreground">{u.country}</td>
                  <td className="px-4 py-3"><StatusBadge tone="bloom">{u.plan}</StatusBadge></td>
                  <td className="px-4 py-3"><StatusBadge tone={u.payment.toLowerCase() as any}>{u.payment}</StatusBadge></td>
                  <td className="px-4 py-3">{u.connected ? "✓" : "—"}</td>
                  <td className="px-4 py-3 tabular-nums">{u.locations}</td>
                  <td className="px-4 py-3 text-muted-foreground">{u.lastActive}</td>
                  <td className="px-4 py-3"><StatusBadge tone={u.status.toLowerCase() as any}>{u.status}</StatusBadge></td>
                  <td className="px-4 py-3"><button className="p-1 hover:bg-secondary rounded"><MoreHorizontal className="size-4" /></button></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </>
  );
}
