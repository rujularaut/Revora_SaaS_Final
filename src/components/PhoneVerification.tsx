import { useState } from "react";
import { Loader2 } from "lucide-react";
import { toast } from "sonner";
import { apiClient } from "@/lib/api";

const messageOf = (err: unknown) => (err instanceof Error ? err.message : "Something went wrong. Please try again.");
const button = "shrink-0 rounded-full border border-border px-4 py-2 text-xs font-medium inline-flex items-center gap-2 disabled:opacity-50";

/**
 * Proves control of a new phone number with a WhatsApp code. Render it with
 * `key={phone}` so that editing the number discards a code sent to the old one.
 */
export function PhoneVerification({ phone, onVerified }: { phone: string; onVerified: (token: string) => void }) {
  const [requested, setRequested] = useState(false);
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);

  const run = async (action: () => Promise<void>) => {
    setBusy(true);
    try {
      await action();
    } catch (err) {
      toast.error(messageOf(err));
    } finally {
      setBusy(false);
    }
  };

  const sendCode = () =>
    run(async () => {
      const res = await apiClient<{ message: string }>("/auth/send-otp", { method: "POST", data: { phone } });
      setRequested(true);
      toast.info(res.message);
    });

  const verify = () =>
    run(async () => {
      const res = await apiClient<{ phone_verification_token: string }>("/auth/verify-otp", {
        method: "POST",
        data: { phone, otp: code.trim() },
      });
      onVerified(res.phone_verification_token);
    });

  return (
    <div className="mt-2 rounded-xl border border-border bg-secondary/40 p-3 space-y-2 text-xs">
      <p className="text-muted-foreground">This is a new number. Verify it with a WhatsApp code before saving.</p>
      <div className="flex gap-2">
        {requested && (
          <input
            aria-label="Verification code"
            inputMode="numeric"
            autoComplete="one-time-code"
            maxLength={6}
            value={code}
            onChange={(e) => setCode(e.target.value)}
            placeholder="6-digit code"
            className="w-full rounded-xl border border-input bg-background px-3 py-2 font-mono"
          />
        )}
        {requested && (
          <button type="button" onClick={verify} disabled={busy || code.trim().length !== 6} className={button}>
            Verify
          </button>
        )}
        <button type="button" onClick={sendCode} disabled={busy} className={button}>
          {busy && <Loader2 className="size-3.5 animate-spin" />}
          {requested ? "Resend" : "Send code"}
        </button>
      </div>
    </div>
  );
}

/** True when both are the same number apart from spaces and punctuation. */
export const isSamePhone = (a?: string | null, b?: string | null) =>
  (a || "").replace(/\D/g, "") === (b || "").replace(/\D/g, "");
