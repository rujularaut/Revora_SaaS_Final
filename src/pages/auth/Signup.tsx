import { Link } from "react-router-dom";
import { AuthShell, Field, useMockLogin } from "@/components/auth/AuthShell";

const categories = ["Restaurant", "Salon", "Clinic", "Gym", "Coaching Class", "Hotel", "Local Store", "Other"];

export default function Signup() {
  const login = useMockLogin();
  return (
    <AuthShell title="Start your trial" subtitle="14 days free. No card required."
      footer={<>Already have an account? <Link to="/login" className="text-foreground underline">Sign in</Link></>}>
      <form onSubmit={e => { e.preventDefault(); login("owner"); }} className="space-y-4">
        <div className="grid grid-cols-2 gap-3">
          <Field label="Full name" placeholder="Aarav Mehta" />
          <Field label="Phone" placeholder="+91 98xxx 12345" />
        </div>
        <Field label="Email" type="email" placeholder="you@business.com" />
        <div className="grid grid-cols-2 gap-3">
          <Field label="Country" placeholder="India" />
          <Field label="Business name" placeholder="Glow Salon" />
        </div>
        <div>
          <label className="text-sm font-medium">Business category</label>
          <select className="mt-1.5 w-full rounded-lg border border-input bg-background px-3 py-2.5 text-sm">
            {categories.map(c => <option key={c}>{c}</option>)}
          </select>
        </div>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Password" type="password" placeholder="••••••••" />
          <Field label="Confirm" type="password" placeholder="••••••••" />
        </div>
        <button className="w-full rounded-full bg-primary text-primary-foreground py-3 font-medium">Create account</button>
      </form>
    </AuthShell>
  );
}
