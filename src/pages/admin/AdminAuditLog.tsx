import { useState } from "react";
import { Loader2 } from "lucide-react";
import { toast } from "sonner";
import { LoadState } from "@/components/dashboard/LoadState";
import { PageHeader } from "@/components/dashboard/StatCard";
import { StatusBadge } from "@/components/dashboard/StatusBadge";
import { messageOf, useLoad } from "@/hooks/use-load";
import { apiClient } from "@/lib/api";
import type { AuditEntry } from "@/lib/contracts";
import { AdminTable } from "@/pages/admin/AdminTable";

const PAGE = 100;

const ACTIONS: Record<string, string> = {
  "admin.login": "Admin sign-in",
  "admin.access": "Admin area opened without permission",
  "admin.password_change": "Admin password changed",
  "admin.password_reset": "Admin password reset by email",
  "admin.deactivate_own_account": "Admin closed own account",
  "customer_data.view": "Customer data opened",
  "user.suspend": "User suspended",
  "user.reactivate": "User reactivated",
  "user.toggle_status": "User status change",
  "plan.create": "Plan created",
  "coupon.create": "Coupon created",
  "coupon.delete": "Coupon deleted",
  "coupon.switch_off": "Coupon switched off",
  "payment.activate": "Payment accepted, plan started",
  "payment.end_plan": "Plan ended",
  "payment.check_dispute": "Dispute checked at Razorpay",
  "payment.dispute_restore": "Closed dispute: plan restored",
  "payment.dispute_end": "Closed dispute: plan ended",
};

const OUTCOMES = {
  success: { label: "Done", tone: "active" },
  unchanged: { label: "No change", tone: "bloom" },
  refused: { label: "Refused", tone: "cancelled" },
  failed: { label: "Failed", tone: "failed" },
} as const;

export default function AdminAuditLog() {
  const load = useLoad<AuditEntry[]>(`/admin/audit-log?limit=${PAGE}`);
  const [older, setOlder] = useState<AuditEntry[]>([]);
  const [complete, setComplete] = useState(false);
  const [busy, setBusy] = useState(false);

  const showOlder = async (last: number) => {
    setBusy(true);
    try {
      const rows = await apiClient<AuditEntry[]>(`/admin/audit-log?limit=${PAGE}&before=${last}`);
      setOlder((current) => [...current, ...rows]);
      setComplete(rows.length < PAGE);
    } catch (err) {
      toast.error(messageOf(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <PageHeader title="Audit Log" subtitle="What administrators did, newest first. Entries cannot be changed or deleted." />
      <LoadState load={load} loading="Loading the audit log...">
        {(first) => {
          const rows = [...first, ...older];
          return (
            <>
              <AdminTable
                rows={rows}
                rowKey={(e) => e.id}
                empty="Nothing recorded yet."
                columns={[
                  { head: "Time", cell: (e) => new Date(e.occurred_at).toLocaleString(), className: "whitespace-nowrap" },
                  { head: "Who", cell: (e) => e.actor_email ?? (e.actor_id === null ? "Not signed in" : `User ${e.actor_id}`) },
                  { head: "Action", cell: (e) => ACTIONS[e.action] ?? e.action, className: "font-medium" },
                  { head: "Target", cell: (e) => [e.target_type, e.target_id].filter(Boolean).join(" ") || "—", className: "text-muted-foreground" },
                  { head: "Result", cell: (e) => <StatusBadge tone={OUTCOMES[e.outcome].tone}>{OUTCOMES[e.outcome].label}</StatusBadge> },
                ]}
              />
              {first.length === PAGE && !complete && (
                <button
                  onClick={() => showOlder(rows[rows.length - 1].id)}
                  disabled={busy}
                  className="mt-4 rounded-full border border-border px-4 py-2 text-xs font-medium hover:bg-secondary transition inline-flex items-center gap-2 disabled:opacity-50"
                >
                  {busy && <Loader2 className="size-3 animate-spin" />} Show older entries
                </button>
              )}
            </>
          );
        }}
      </LoadState>
    </>
  );
}
