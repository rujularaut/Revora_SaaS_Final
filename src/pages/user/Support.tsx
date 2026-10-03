import { useState, useEffect } from "react";
import { PageHeader } from "@/components/dashboard/StatCard";
import { MessageCircle, Mail, Phone, Loader2, CheckCircle2, Clock, Send, LifeBuoy } from "lucide-react";
import { apiClient } from "@/lib/api";
import { toast } from "sonner";

interface TicketItem {
  id: number;
  subject: string;
  category: string;
  description: string;
  priority: string;
  status: string;
  user_email: string;
  created_at: string;
}

export default function Support() {
  const [tickets, setTickets] = useState<TicketItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);

  const [form, setForm] = useState({
    subject: "",
    category: "Technical Support",
    priority: "Normal",
    description: "",
  });

  const fetchTickets = async () => {
    try {
      setLoading(true);
      const data = await apiClient<TicketItem[]>("/support/tickets");
      setTickets(data);
    } catch {
      // ignore
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchTickets();
  }, []);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!form.subject.trim() || !form.description.trim()) {
      toast.error("Please fill in both subject and description.");
      return;
    }

    setSubmitting(true);
    try {
      const created = await apiClient<TicketItem>("/support/tickets", {
        method: "POST",
        data: form,
      });
      setTickets((prev) => [created, ...prev]);
      toast.success("Support ticket logged! Our engineering team will review it.");
      setForm({
        subject: "",
        category: "Technical Support",
        priority: "Normal",
        description: "",
      });
    } catch (err: any) {
      toast.error(err.message || "Failed to submit support ticket.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <>
      <PageHeader
        title="Help & Support Desk"
        subtitle="Dedicated assistance for your account, Google integrations, and billing queries."
      />

      {/* Support Channels */}
      <div className="grid md:grid-cols-3 gap-4 mb-8">
        <Channel
          icon={MessageCircle}
          label="Priority WhatsApp Support"
          value="+91 91234 56789"
          sub="Response within 15 mins"
        />
        <Channel
          icon={Mail}
          label="Official Email Desk"
          value="support@tickreply.ai"
          sub="Tickets answered 24/7"
        />
        <Channel
          icon={Phone}
          label="Account Escalation"
          value="+91 80000 12345"
          sub="Mon–Fri, 9am–7pm IST"
        />
      </div>

      <div className="grid lg:grid-cols-3 gap-6">
        {/* Ticket Creation Form */}
        <div className="lg:col-span-2 card-soft p-6 border border-border/80">
          <div className="mb-4">
            <h3 className="font-serif text-xl font-semibold flex items-center gap-2">
              <LifeBuoy className="size-4 text-primary" /> Open a Support Ticket
            </h3>
            <p className="text-xs text-muted-foreground mt-0.5">
              Submit your request and track resolution progress directly from your dashboard.
            </p>
          </div>

          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label className="text-xs font-semibold text-muted-foreground">Subject *</label>
              <input
                type="text"
                value={form.subject}
                onChange={(e) => setForm({ ...form, subject: e.target.value })}
                placeholder="e.g. Issue connecting Bandra branch Google OAuth"
                className="mt-1 w-full rounded-xl border border-input bg-background px-3 py-2 text-xs focus:outline-none focus:ring-2 focus:ring-primary"
                required
              />
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="text-xs font-semibold text-muted-foreground">Category</label>
                <select
                  value={form.category}
                  onChange={(e) => setForm({ ...form, category: e.target.value })}
                  className="mt-1 w-full rounded-xl border border-input bg-background px-3 py-2 text-xs focus:outline-none focus:ring-2 focus:ring-primary"
                >
                  <option value="Technical Support">Technical Support</option>
                  <option value="Google OAuth / Sync">Google OAuth / Sync</option>
                  <option value="Billing & Invoicing">Billing & Invoicing</option>
                  <option value="Feature Request">Feature Request</option>
                </select>
              </div>

              <div>
                <label className="text-xs font-semibold text-muted-foreground">Priority Level</label>
                <select
                  value={form.priority}
                  onChange={(e) => setForm({ ...form, priority: e.target.value })}
                  className="mt-1 w-full rounded-xl border border-input bg-background px-3 py-2 text-xs focus:outline-none focus:ring-2 focus:ring-primary"
                >
                  <option value="Normal">Normal</option>
                  <option value="Urgent">Urgent (Immediate Review)</option>
                  <option value="Low">Low</option>
                </select>
              </div>
            </div>

            <div>
              <label className="text-xs font-semibold text-muted-foreground">Description of the Issue *</label>
              <textarea
                rows={4}
                value={form.description}
                onChange={(e) => setForm({ ...form, description: e.target.value })}
                placeholder="Provide details about what happened, steps to reproduce, or any relevant outlet names..."
                className="mt-1 w-full rounded-2xl border border-input bg-background p-3 text-xs focus:outline-none focus:ring-2 focus:ring-primary"
                required
              />
            </div>

            <button
              type="submit"
              disabled={submitting}
              className="rounded-full bg-primary text-primary-foreground px-6 py-2.5 text-xs font-semibold hover:opacity-90 transition flex items-center gap-2 disabled:opacity-50 shadow-sm"
            >
              {submitting ? <Loader2 className="size-3.5 animate-spin" /> : <Send className="size-3.5" />}
              {submitting ? "Submitting Ticket..." : "Submit Support Ticket"}
            </button>
          </form>
        </div>

        {/* Ticket History */}
        <div className="card-soft p-6 border border-border/80 h-fit space-y-4">
          <h3 className="font-serif text-lg font-semibold flex items-center gap-2">
            <Clock className="size-4 text-primary" /> Submitted Tickets
          </h3>

          {loading ? (
            <div className="py-8 text-center text-xs text-muted-foreground flex items-center justify-center gap-2">
              <Loader2 className="size-4 animate-spin" /> Loading history...
            </div>
          ) : tickets.length === 0 ? (
            <div className="text-center py-8 text-xs text-muted-foreground bg-muted/20 rounded-xl border border-dashed border-border p-4">
              You haven't submitted any support tickets yet.
            </div>
          ) : (
            <div className="space-y-3 max-h-[360px] overflow-y-auto pr-1">
              {tickets.map((t) => (
                <div key={t.id} className="p-3 rounded-xl border border-border bg-card/60 space-y-1.5 text-xs">
                  <div className="flex items-center justify-between">
                    <span className="font-semibold text-foreground truncate max-w-[150px]">{t.subject}</span>
                    <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-primary/10 text-primary">
                      {t.status}
                    </span>
                  </div>
                  <p className="text-[11px] text-muted-foreground line-clamp-2">{t.description}</p>
                  <div className="text-[10px] text-muted-foreground flex items-center justify-between pt-1 border-t border-border/40">
                    <span>{t.category}</span>
                    <span>{new Date(t.created_at).toLocaleDateString()}</span>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </>
  );
}

function Channel({ icon: Icon, label, value, sub }: { icon: any; label: string; value: string; sub: string }) {
  return (
    <div className="card-soft p-5 flex items-center gap-4 border border-border/80">
      <div className="size-10 rounded-2xl bg-primary/10 text-primary grid place-items-center shrink-0">
        <Icon className="size-5" />
      </div>
      <div>
        <div className="text-[10px] uppercase tracking-wider text-muted-foreground font-semibold">{label}</div>
        <div className="font-semibold text-sm text-foreground">{value}</div>
        <div className="text-[11px] text-muted-foreground mt-0.5">{sub}</div>
      </div>
    </div>
  );
}
