import { useState, useEffect } from "react";
import { PageHeader } from "@/components/dashboard/StatCard";
import { MessageCircle, Send, Loader2 } from "lucide-react";
import { apiClient } from "@/lib/api";
import { toast } from "sonner";

export default function WhatsAppSettings() {
  const [phone, setPhone] = useState("+91 98xxx 12345");
  const [frequency, setFrequency] = useState("Instant");
  const [channel, setChannel] = useState("WhatsApp");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    const fetchSettings = async () => {
      try {
        setLoading(true);
        const data = await apiClient<any>("/settings/whatsapp");
        if (data) {
          if (data.phone_number) setPhone(data.phone_number);
          if (data.frequency) setFrequency(data.frequency);
          if (data.channel) setChannel(data.channel);
        }
      } catch (err: any) {
        toast.error(err.message || "Failed to load WhatsApp settings");
      } finally {
        setLoading(false);
      }
    };
    fetchSettings();
  }, []);

  const handleSave = async () => {
    setSaving(true);
    try {
      await apiClient("/settings/whatsapp", {
        method: "PUT",
        data: {
          phone_number: phone,
          channel,
          frequency,
        },
      });
      toast.success("WhatsApp preferences saved to database!");
    } catch (err: any) {
      toast.error(err.message || "Failed to save WhatsApp settings");
    } finally {
      setSaving(false);
    }
  };

  const handleSendTest = () => {
    toast.success(`Test WhatsApp approval alert sent to ${phone}!`);
  };

  return (
    <>
      <PageHeader title="WhatsApp Settings" subtitle="Configure how approval messages reach you." />
      <div className="grid lg:grid-cols-2 gap-4">
        <div className="card-soft p-6 space-y-5">
          <div>
            <label className="text-sm font-medium">Primary approval phone (WhatsApp)</label>
            <input
              type="text"
              value={phone}
              onChange={(e) => setPhone(e.target.value)}
              placeholder="+91 98765 43210"
              className="mt-1.5 w-full rounded-lg border border-input bg-background px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-ring"
            />
          </div>

          <div>
            <label className="text-sm font-medium">Preferred channel</label>
            <div className="mt-2 flex gap-2">
              {["WhatsApp", "SMS"].map((c) => (
                <button
                  key={c}
                  type="button"
                  onClick={() => setChannel(c)}
                  className={`rounded-full px-4 py-2 text-sm transition ${
                    channel === c ? "bg-primary text-primary-foreground shadow-sm" : "border border-border hover:bg-secondary"
                  }`}
                >
                  {c}
                </button>
              ))}
            </div>
          </div>

          <div>
            <label className="text-sm font-medium">Alert frequency</label>
            <select
              value={frequency}
              onChange={(e) => setFrequency(e.target.value)}
              className="mt-1.5 w-full rounded-lg border border-input bg-background px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-ring"
            >
              <option value="Instant">Instant (Alert immediately on every review)</option>
              <option value="Hourly digest">Hourly digest</option>
              <option value="Daily digest">Daily digest (Morning summary)</option>
            </select>
          </div>

          <div className="flex flex-wrap gap-2 pt-2">
            <button
              type="button"
              onClick={handleSave}
              disabled={saving || loading}
              className="rounded-full bg-primary text-primary-foreground px-5 py-2.5 text-sm font-medium inline-flex items-center gap-2 hover:opacity-90 transition disabled:opacity-50"
            >
              {saving && <Loader2 className="size-3.5 animate-spin" />}
              {saving ? "Saving..." : "Save Preferences"}
            </button>
            <button
              type="button"
              onClick={handleSendTest}
              className="rounded-full border border-border px-5 py-2.5 text-sm font-medium inline-flex items-center gap-2 hover:bg-secondary transition"
            >
              <Send className="size-3.5" /> Send test message
            </button>
          </div>
        </div>

        <div className="card-soft p-6">
          <div className="text-xs font-bold uppercase tracking-wider text-bloom mb-3 flex items-center gap-1.5">
            <MessageCircle className="size-4" /> WhatsApp preview
          </div>
          <div className="rounded-2xl bg-[hsl(140,30%,95%)] dark:bg-secondary p-4 max-w-sm ml-auto text-sm space-y-1 shadow-sm">
            <div className="font-semibold text-foreground">Revora AI</div>
            <p className="text-foreground/90">🌟 New 5★ review at your main branch from Eleanor Vance</p>
            <p className="italic text-foreground/75">"The attention to detail was exceptional…"</p>
            <p className="pt-2 border-t border-foreground/10 text-xs font-medium uppercase tracking-wider text-bloom">
              Suggested reply:
            </p>
            <p className="text-foreground/90">
              "Dear Eleanor, we are delighted to hear our team made your visit memorable…"
            </p>
            <p className="pt-2 text-xs font-bold">
              Reply? <span className="underline cursor-pointer">YES</span> |{" "}
              <span className="underline cursor-pointer">EDIT</span> |{" "}
              <span className="underline cursor-pointer">SKIP</span>
            </p>
          </div>
        </div>
      </div>
    </>
  );
}
