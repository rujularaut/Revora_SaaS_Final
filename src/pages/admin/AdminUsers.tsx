import { useEffect, useState } from "react";
import { PageHeader } from "@/components/dashboard/StatCard";
import { StatusBadge } from "@/components/dashboard/StatusBadge";
import { Loader2, Power } from "lucide-react";
import { apiClient } from "@/lib/api";

interface AdminUser {
  id: string;
  name: string;
  email: string;
  role: string;
  business_name?: string;
  business_category?: string;
  locations_count: number;
  plan: string;
  payment_status: string;
  connected: boolean;
  country: string;
  status: string;
  created_at?: string;
}

export default function AdminUsers() {
  const [users, setUsers] = useState<AdminUser[]>([]);
  const [loading, setLoading] = useState(true);
  const [actionLoading, setActionLoading] = useState<string | null>(null);

  async function loadUsers() {
    try {
      const res = await apiClient<AdminUser[]>("/admin/users");
      setUsers(res);
    } catch (err) {
      console.error("Failed to load users:", err);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadUsers();
  }, []);

  async function toggleStatus(userId: string) {
    try {
      setActionLoading(userId);
      await apiClient(`/admin/users/${userId}/status`, { method: "PUT" });
      await loadUsers();
    } catch (err) {
      console.error("Failed to toggle status:", err);
    } finally {
      setActionLoading(null);
    }
  }

  return (
    <>
      <PageHeader title="Users" subtitle="Every user and business on the platform." />
      <div className="card-soft overflow-hidden">
        {loading ? (
          <div className="flex items-center justify-center p-12 text-muted-foreground">
            <Loader2 className="size-6 animate-spin mr-2" /> Loading platform users...
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm min-w-[900px]">
              <thead className="text-[11px] uppercase tracking-wider text-muted-foreground bg-secondary/40">
                <tr>
                  {["Name", "Business", "Country", "Plan", "Payment", "Connected", "Locations", "Status", "Action"].map(h => (
                    <th key={h} className="text-left px-4 py-3 font-bold">{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {users.length === 0 ? (
                  <tr>
                    <td colSpan={9} className="px-4 py-8 text-center text-muted-foreground">
                      No users registered yet.
                    </td>
                  </tr>
                ) : (
                  users.map(u => (
                    <tr key={u.id} className="border-b border-border/50 last:border-0 hover:bg-secondary/30">
                      <td className="px-4 py-3">
                        <div className="font-medium">{u.name}</div>
                        <div className="text-xs text-muted-foreground">{u.email}</div>
                      </td>
                      <td className="px-4 py-3 text-muted-foreground">
                        {u.business_name || "—"}
                      </td>
                      <td className="px-4 py-3 text-muted-foreground">{u.country}</td>
                      <td className="px-4 py-3"><StatusBadge tone="bloom">{u.plan}</StatusBadge></td>
                      <td className="px-4 py-3"><StatusBadge tone={u.payment_status.toLowerCase() as any}>{u.payment_status}</StatusBadge></td>
                      <td className="px-4 py-3">{u.connected ? "✓" : "—"}</td>
                      <td className="px-4 py-3 tabular-nums">{u.locations_count}</td>
                      <td className="px-4 py-3"><StatusBadge tone={u.status.toLowerCase() as any}>{u.status}</StatusBadge></td>
                      <td className="px-4 py-3">
                        <button
                          onClick={() => toggleStatus(u.id)}
                          disabled={actionLoading === u.id}
                          className="px-2.5 py-1 text-xs rounded border border-border hover:bg-secondary flex items-center gap-1.5 transition-colors disabled:opacity-50"
                          title="Toggle Active/Suspended"
                        >
                          {actionLoading === u.id ? (
                            <Loader2 className="size-3 animate-spin" />
                          ) : (
                            <Power className="size-3" />
                          )}
                          {u.status === "Active" ? "Suspend" : "Activate"}
                        </button>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </>
  );
}
