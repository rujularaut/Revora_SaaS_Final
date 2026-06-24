import { Link } from "react-router-dom";
import { AuthShell, Field, useMockLogin } from "@/components/auth/AuthShell";
import { ShieldCheck } from "lucide-react";

export default function AdminLogin() {
  const login = useMockLogin();
  return (
    <AuthShell title="Admin console" subtitle="Restricted access for ReviewPilot staff."
      footer={<><Link to="/login" className="text-foreground underline">Owner sign in</Link></>}>
      <form onSubmit={e => { e.preventDefault(); login("admin"); }} className="space-y-4">
        <div className="card-soft p-3 flex items-center gap-3 text-xs text-muted-foreground bg-secondary/40">
          <ShieldCheck className="size-4 text-bloom" /> 2FA enforced for all admin sessions.
        </div>
        <Field label="Admin email" type="email" defaultValue="founder@reviewpilot.ai" />
        <Field label="Password" type="password" defaultValue="demo1234" />
        <Field label="2FA code" placeholder="6-digit code" defaultValue="123456" />
        <button className="w-full rounded-full bg-primary text-primary-foreground py-3 font-medium">Enter console</button>
      </form>
    </AuthShell>
  );
}
