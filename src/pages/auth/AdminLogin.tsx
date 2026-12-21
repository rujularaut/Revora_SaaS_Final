import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { AuthShell, Field } from "@/components/auth/AuthShell";
import { useAuth } from "@/lib/auth";
import { ShieldCheck, Loader2 } from "lucide-react";
import { messageOf } from "@/hooks/use-load";
import { toast } from "sonner";

export default function AdminLogin() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    setLoading(true);
    try {
      await login({ email: email.trim(), password });
      navigate("/admin");
    } catch (err) {
      toast.error(messageOf(err));
    } finally {
      setLoading(false);
    }
  };

  return (
    <AuthShell title="Admin console" subtitle="Restricted access for TickReply staff."
      footer={<><Link to="/login" className="text-foreground underline">User sign in</Link></>}>
      <form onSubmit={handleSubmit} className="space-y-4">
        <div className="card-soft p-3 flex items-center gap-3 text-xs text-muted-foreground bg-secondary/40">
          <ShieldCheck className="size-4 text-bloom" /> Sign in with an authorized TickReply account.
        </div>
        <Field label="Admin email" type="email" value={email} onChange={(event: React.ChangeEvent<HTMLInputElement>) => setEmail(event.target.value)} required />
        <Field label="Password" type="password" value={password} onChange={(event: React.ChangeEvent<HTMLInputElement>) => setPassword(event.target.value)} required />
        <button disabled={loading} className="w-full rounded-full bg-primary text-primary-foreground py-3 font-medium flex items-center justify-center gap-2 disabled:opacity-50">
          {loading && <Loader2 className="size-4 animate-spin" />}
          {loading ? "Signing in..." : "Enter console"}
        </button>
      </form>
    </AuthShell>
  );
}
