import { Link } from "react-router-dom";
import { AuthShell, Field, useMockLogin } from "@/components/auth/AuthShell";

export default function Login() {
  const login = useMockLogin();
  return (
    <AuthShell title="Welcome back" subtitle="Sign in to your business owner dashboard."
      footer={<>New here? <Link to="/signup" className="text-foreground underline">Create an account</Link> · <Link to="/admin/login" className="text-foreground underline">Admin login</Link></>}>
      <form onSubmit={e => { e.preventDefault(); login("owner"); }} className="space-y-4">
        <Field label="Email" type="email" placeholder="you@business.com" defaultValue="aarav@glowsalon.in" />
        <Field label="Password" type="password" placeholder="••••••••" defaultValue="demo1234" />
        <div className="flex justify-between text-sm">
          <label className="flex items-center gap-2"><input type="checkbox" className="accent-bloom" /> Remember me</label>
          <Link to="/forgot-password" className="text-bloom">Forgot password?</Link>
        </div>
        <button className="w-full rounded-full bg-primary text-primary-foreground py-3 font-medium">Sign in</button>
      </form>
    </AuthShell>
  );
}
