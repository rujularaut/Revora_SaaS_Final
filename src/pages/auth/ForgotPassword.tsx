import { useState } from "react";
import { Link } from "react-router-dom";
import { AuthShell, Field } from "@/components/auth/AuthShell";
import { apiClient } from "@/lib/api";
import { toast } from "sonner";
import { Loader2, MailCheck } from "lucide-react";

export default function ForgotPassword() {
  const [email, setEmail] = useState("");
  const [loading, setLoading] = useState(false);
  const [submitted, setSubmitted] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!email.trim()) {
      toast.error("Please enter your email address.");
      return;
    }

    setLoading(true);
    try {
      const res = await apiClient<{ message: string }>("/auth/forgot-password", {
        method: "POST",
        data: { email: email.trim() },
      });

      setSubmitted(true);
      toast.info(res.message);
    } catch (err) {
      toast.error((err instanceof Error && err.message) || "Failed to process request. Please try again.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <AuthShell
      title="Reset your password"
      subtitle="Enter your account email and we'll email you a secure password reset link."
      footer={
        <Link to="/login" className="text-foreground underline font-medium">
          Back to sign in
        </Link>
      }
    >
      {submitted ? (
        <div className="space-y-4 text-center py-2">
          <div className="size-12 rounded-full bg-emerald-500/10 text-emerald-600 flex items-center justify-center mx-auto">
            <MailCheck className="size-6" />
          </div>
          <div>
            <h3 className="font-semibold text-lg">Check Your Email</h3>
            <p className="text-xs text-muted-foreground mt-2 leading-relaxed">
              If an account exists for <strong className="text-foreground">{email}</strong>, a password reset link is on its way. Please check your inbox (and Spam folder if needed) and click the link to reset your password.
            </p>
          </div>

          <button
            onClick={() => {
              setSubmitted(false);
              setEmail("");
            }}
            className="w-full rounded-full border border-border py-2.5 text-xs font-medium hover:bg-muted/50 transition mt-2"
          >
            Send to a different email
          </button>
        </div>
      ) : (
        <form onSubmit={handleSubmit} className="space-y-4">
          <Field
            label="Email"
            type="email"
            name="email"
            value={email}
            onChange={(e: React.ChangeEvent<HTMLInputElement>) => setEmail(e.target.value)}
            placeholder="you@business.com"
            required
          />
          <button
            type="submit"
            disabled={loading}
            className="w-full rounded-full bg-primary text-primary-foreground py-3 text-xs font-semibold hover:opacity-90 transition flex items-center justify-center gap-2 disabled:opacity-50 shadow-sm"
          >
            {loading && <Loader2 className="size-4 animate-spin" />}
            {loading ? "Sending link to your email..." : "Send reset link"}
          </button>
        </form>
      )}
    </AuthShell>
  );
}
