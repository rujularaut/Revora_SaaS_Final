import { useState, useEffect } from "react";
import { PageHeader } from "@/components/dashboard/StatCard";
import { MessageCircle, Send, Loader2, ShieldCheck, FileText } from "lucide-react";
import { apiClient } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { PhoneVerification, isSamePhone } from "@/components/PhoneVerification";
import { messageOf } from "@/hooks/use-load";
import { toast } from "sonner";

export default function WhatsAppSettings() {
  const { user } = useAuth();
  const [phone, setPhone] = useState(user?.phone || "");
  const [savedPhone, setSavedPhone] = useState<string | null>(null);
  // Valid for one specific number only.
  const [verifiedPhone, setVerifiedPhone] = useState({ phone: "", token: "" });
  const isNewNumber = phone.trim() !== "" && !isSamePhone(phone, user?.phone) && !isSamePhone(phone, savedPhone);
  const isVerified = verifiedPhone.token !== "" && isSamePhone(verifiedPhone.phone, phone);
  const [channel, setChannel] = useState("WhatsApp");
  const [alertTemplate, setAlertTemplate] = useState(
    "🚨 TICKREPLY URGENT REVIEW ALERT 🚨\nLocation: {location}\nCustomer: {customer}\nRating: {rating}/5 stars\nReview: \"{review_text}\"\nSuggested AI Draft: {ai_reply}"
  );
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [sendingTest, setSendingTest] = useState(false);

  useEffect(() => {
    const fetchSettings = async () => {
      try {
        setLoading(true);
        const data = await apiClient<{ phone_number?: string; channel?: string; alert_template?: string }>("/settings/whatsapp");
        if (data) {
          if (data.phone_number) {
            setPhone(data.phone_number);
            setSavedPhone(data.phone_number);
          }
          // SMS is no longer offered in this tab; ignore any previously saved
          // value so the channel control never renders with nothing selected.
          if (data.channel === "WhatsApp") setChannel(data.channel);
          if (data.alert_template) setAlertTemplate(data.alert_template);
        }
      } catch (err) {
        toast.error(messageOf(err));
      } finally {
        setLoading(false);
      }
    };
    fetchSettings();
  }, []);

  const handleSave = async () => {
    if (!phone.trim()) {
      toast.error("Please enter a valid phone number.");
      return;
    }
    if (isNewNumber && !isVerified) {
      toast.error("Please verify the new phone number first.");
      return;
    }

    setSaving(true);
    try {
      await apiClient("/settings/whatsapp", {
        method: "PUT",
        data: {
          phone_number: phone,
          phone_verification_token: isNewNumber ? verifiedPhone.token : null,
          channel,
          alert_template: alertTemplate,
        },
      });
      setSavedPhone(phone);
      toast.success("WhatsApp alert preferences & custom template saved!");
    } catch (err) {
      toast.error(messageOf(err));
    } finally {
      setSaving(false);
    }
  };

  const handleSendTest = async () => {
    if (!phone.trim()) {
      toast.error("Please specify a phone number first.");
      return;
    }

    setSendingTest(true);
    try {
      const res = await apiClient<{ success: boolean; message: string }>("/settings/whatsapp/test", {
        method: "POST",
        data: {
          phone_number: phone,
          sample_text: alertTemplate
            .replace("{location}", "Main Branch")
            .replace("{customer}", "Eleanor Vance")
            .replace("{rating}", "5")
            .replace("{review_text}", "Exceptional service!")
            .replace("{ai_reply}", "Thank you so much for your kind words, Eleanor!"),
        },
      });
      // `success` means accepted by Twilio; anything else was not sent at all.
      if (res.success) toast.info(res.message);
      else toast.error(res.message);
    } catch (err) {
      toast.error(messageOf(err));
    } finally {
      setSendingTest(false);
    }
  };

  return (
    <>
      <PageHeader
        title="WhatsApp Alerts"
        subtitle="Get a message when a negative review is added manually, and answer it with YES, EDIT or SKIP. Reviews imported from Google do not send alerts yet."
      />

      <div className="grid lg:grid-cols-2 gap-6">
        <div className="card-soft p-6 space-y-5 border border-border/80">
          <div>
            <label className="text-xs font-semibold text-muted-foreground">
              Primary Alert Phone Number (WhatsApp Enabled)
            </label>
            <input
              type="text"
              value={phone}
              onChange={(e) => setPhone(e.target.value)}
              placeholder="+91 98765 43210"
              className="mt-1 w-full rounded-xl border border-input bg-background px-3 py-2 text-xs focus:outline-none focus:ring-2 focus:ring-primary font-mono"
            />
            <p className="text-[11px] text-muted-foreground mt-1">
              Include country dial code (e.g. +91 for India, +1 for US/Canada).
            </p>
            {!loading && isNewNumber && !isVerified && (
              <PhoneVerification
                key={phone}
                phone={phone}
                onVerified={(token) => setVerifiedPhone({ phone, token })}
              />
            )}
          </div>

          <div>
            <label className="text-xs font-semibold text-muted-foreground">Notification Channel</label>
            <div className="mt-2 flex gap-2">
              {["WhatsApp"].map((c) => (
                <button
                  key={c}
                  type="button"
                  onClick={() => setChannel(c)}
                  className={`rounded-full px-4 py-2 text-xs font-semibold transition ${
                    channel === c ? "bg-primary text-primary-foreground shadow-sm" : "border border-border hover:bg-muted text-muted-foreground"
                  }`}
                >
                  {c}
                </button>
              ))}
            </div>
          </div>

          <div>
            <div className="flex items-center justify-between mb-1">
              <label className="text-xs font-semibold text-muted-foreground flex items-center gap-1.5">
                <FileText className="size-3.5 text-primary" /> Customizable Alert Message Template
              </label>
            </div>
            <textarea
              rows={4}
              value={alertTemplate}
              onChange={(e) => setAlertTemplate(e.target.value)}
              className="w-full rounded-xl border border-input bg-background p-3 text-xs focus:outline-none focus:ring-2 focus:ring-primary font-mono text-foreground"
            />
            <p className="text-[11px] text-muted-foreground mt-1">
              Dynamic placeholders: <code className="bg-muted px-1 rounded text-primary font-mono">{`{location}`}</code>, <code className="bg-muted px-1 rounded text-primary font-mono">{`{customer}`}</code>, <code className="bg-muted px-1 rounded text-primary font-mono">{`{rating}`}</code>, <code className="bg-muted px-1 rounded text-primary font-mono">{`{review_text}`}</code>, <code className="bg-muted px-1 rounded text-primary font-mono">{`{ai_reply}`}</code>.
            </p>
          </div>

          <div className="flex items-center gap-2 pt-2 border-t border-border/60">
            <button
              type="button"
              onClick={handleSave}
              disabled={saving || loading}
              className="rounded-full bg-primary text-primary-foreground px-5 py-2.5 text-xs font-semibold inline-flex items-center gap-2 hover:opacity-90 transition disabled:opacity-50 shadow-sm"
            >
              {saving && <Loader2 className="size-3.5 animate-spin" />}
              {saving ? "Saving..." : "Save Preferences"}
            </button>
            <button
              type="button"
              onClick={handleSendTest}
              disabled={sendingTest || loading || isNewNumber}
              className="rounded-full border border-border px-5 py-2.5 text-xs font-medium inline-flex items-center gap-2 hover:bg-muted transition"
            >
              {sendingTest ? <Loader2 className="size-3.5 animate-spin text-primary" /> : <Send className="size-3.5" />}
              <span>{sendingTest ? "Sending..." : "Send Test Message"}</span>
            </button>
          </div>
        </div>

        {/* Live Phone Mockup Preview */}
        <div className="card-soft p-6 border border-border/80 flex flex-col justify-between">
          <div>
            <div className="text-xs font-bold uppercase tracking-wider text-emerald-600 mb-3 flex items-center gap-1.5">
              <MessageCircle className="size-4" /> Customized Alert Preview
            </div>

            <div className="rounded-3xl bg-[#efeae2] dark:bg-zinc-900 border border-border/80 p-4 max-w-sm ml-auto text-xs space-y-2 shadow-md">
              <div className="flex items-center justify-between pb-2 border-b border-zinc-300 dark:border-zinc-800">
                <div className="flex items-center gap-2">
                  <div className="size-7 rounded-full bg-emerald-600 text-white font-bold flex items-center justify-center text-[10px]">
                    R
                  </div>
                  <div>
                    <div className="font-bold text-zinc-900 dark:text-zinc-100 text-xs">TickReply AI Assistant</div>
                    <div className="text-[10px] text-zinc-500">Example</div>
                  </div>
                </div>
                <span className="text-[10px] text-zinc-400">Just now</span>
              </div>

              <div className="bg-white dark:bg-zinc-800 p-3 rounded-2xl shadow-xs space-y-1.5 text-zinc-800 dark:text-zinc-200 whitespace-pre-wrap font-sans text-xs">
                {alertTemplate
                  .replace("{location}", "Main Branch")
                  .replace("{customer}", "Eleanor Vance")
                  .replace("{rating}", "1")
                  .replace("{review_text}", "Order took over 45 minutes to arrive.")
                  .replace("{ai_reply}", "Dear Eleanor, we apologize for the delay...")}
              </div>

              <div className="flex items-center gap-1.5 pt-1 text-center font-bold text-[11px]">
                <button
                  type="button"
                  onClick={() => toast.info("Preview only: YES approves the suggested reply.")}
                  className="flex-1 py-1.5 bg-emerald-600 text-white rounded-xl shadow-xs hover:bg-emerald-700 transition"
                >
                  YES
                </button>
                <button
                  type="button"
                  onClick={() => toast.info("Preview only: EDIT lets you write your own reply.")}
                  className="flex-1 py-1.5 bg-white dark:bg-zinc-800 border border-zinc-300 dark:border-zinc-700 text-zinc-800 dark:text-zinc-200 rounded-xl"
                >
                  EDIT
                </button>
                <button
                  type="button"
                  onClick={() => toast.info("Preview only: SKIP leaves the review unanswered.")}
                  className="flex-1 py-1.5 bg-zinc-200 dark:bg-zinc-700 text-zinc-700 dark:text-zinc-300 rounded-xl"
                >
                  SKIP
                </button>
              </div>
            </div>
          </div>

          <div className="text-[11px] text-muted-foreground mt-4 flex items-center gap-1.5">
            <ShieldCheck className="size-3.5 text-emerald-500 shrink-0" />
            <span>Replying with "YES" approves the suggested reply. Posting to Google is not available yet.</span>
          </div>
        </div>
      </div>
    </>
  );
}
