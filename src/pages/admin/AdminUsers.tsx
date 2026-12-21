import { useState } from "react";
import { PageHeader } from "@/components/dashboard/StatCard";
import { StatusBadge, autoTone } from "@/components/dashboard/StatusBadge";
import { LoadState } from "@/components/dashboard/LoadState";
import { Loader2, Power } from "lucide-react";
import { toast } from "sonner";
import { apiClient } from "@/lib/api";
import { messageOf, useLoad } from "@/hooks/use-load";
import { AdminTable } from "@/pages/admin/AdminTable";
import { PAYMENT_TONES } from "@/lib/admin";

interface AdminUser {
  id: string;
  name: string;
  email: string;
  business_name?: string | null;
  locations_count: number;
  plan: string | null;
  payment_status: string | null;
  connected: boolean;
  country: string;
  status: string;
}

export default function AdminUsers() {
  const load = useLoad<AdminUser[]>("/admin/users");
  const [busyId, setBusyId] = useState<string | null>(null);

  async function setActive(userId: string, active: boolean) {
    setBusyId(userId);
    try {
      await apiClient(`/admin/users/${userId}/status?active=${active}`, { method: "PUT" });
      await load.reload();
    } catch (err) {
      toast.error(messageOf(err));
    } finally {
      setBusyId(null);
    }
  }

  return (
    <>
      <PageHeader title="Users" subtitle="Every user and business on the platform." />
      <LoadState load={load} loading="Loading platform users...">
        {(users) => (
          <AdminTable
            rows={users}
            rowKey={(u) => u.id}
            empty="No users registered yet."
            columns={[
              {
                head: "Name",
                cell: (u) => (
                  <>
                    <div className="font-medium">{u.name}</div>
                    <div className="text-xs text-muted-foreground">{u.email}</div>
                  </>
                ),
              },
              { head: "Business", cell: (u) => u.business_name || "—", className: "text-muted-foreground" },
              { head: "Country", cell: (u) => u.country, className: "text-muted-foreground" },
              { head: "Plan", cell: (u) => (u.plan ? <StatusBadge tone="bloom">{u.plan}</StatusBadge> : "—") },
              {
                head: "Payment",
                cell: (u) => (u.payment_status ? <StatusBadge tone={PAYMENT_TONES[u.payment_status]}>{u.payment_status}</StatusBadge> : "—"),
              },
              { head: "Google", cell: (u) => (u.connected ? "Connected" : "—") },
              { head: "Locations", cell: (u) => u.locations_count },
              { head: "Status", cell: (u) => <StatusBadge tone={autoTone(u.status)}>{u.status}</StatusBadge> },
              {
                head: "Action",
                cell: (u) => (
                  <button
                    onClick={() => setActive(u.id, u.status !== "Active")}
                    disabled={busyId !== null}
                    className="px-2.5 py-1 text-xs rounded border border-border hover:bg-secondary flex items-center gap-1.5 transition-colors disabled:opacity-50"
                  >
                    {busyId === u.id ? <Loader2 className="size-3 animate-spin" /> : <Power className="size-3" />}
                    {u.status === "Active" ? "Suspend" : "Activate"}
                  </button>
                ),
              },
            ]}
          />
        )}
      </LoadState>
    </>
  );
}
