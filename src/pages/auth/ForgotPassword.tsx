import { Link } from "react-router-dom";
import { AuthShell, Field } from "@/components/auth/AuthShell";

export default function ForgotPassword() {
  return (
    <AuthShell title="Reset your password" subtitle="We'll email you a secure reset link."
      footer={<><Link to="/login" className="text-foreground underline">Back to sign in</Link></>}>
      <form onSubmit={e => e.preventDefault()} className="space-y-4">
        <Field label="Email" type="email" placeholder="you@business.com" />
        <button className="w-full rounded-full bg-primary text-primary-foreground py-3 font-medium">Send reset link</button>
      </form>
    </AuthShell>
  );
}
