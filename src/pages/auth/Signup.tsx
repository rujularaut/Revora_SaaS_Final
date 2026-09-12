import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { AuthShell, Field } from "@/components/auth/AuthShell";
import { useAuth } from "@/lib/auth";
import { toast } from "sonner";
import { Loader2 } from "lucide-react";

const categories = ["Restaurant", "Salon", "Clinic", "Gym", "Coaching Class", "Hotel", "Local Store", "Other"];

export default function Signup() {
  const { signup } = useAuth();
  const navigate = useNavigate();
  const [loading, setLoading] = useState(false);

  const [form, setForm] = useState({
    fullName: "",
    phone: "",
    email: "",
    country: "India",
    businessName: "",
    businessCategory: "Restaurant",
    password: "",
    confirmPassword: "",
  });

  const handleChange = (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => {
    setForm((prev) => ({ ...prev, [e.target.name]: e.target.value }));
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();

    if (!form.fullName.trim() || !form.email.trim() || !form.password || !form.businessName.trim()) {
      toast.error("Please fill in all required fields.");
      return;
    }

    if (form.password !== form.confirmPassword) {
      toast.error("Passwords do not match.");
      return;
    }

    if (form.password.length < 8) {
      toast.error("Password must be at least 8 characters long.");
      return;
    }

    setLoading(true);
    try {
      await signup({
        fullName: form.fullName,
        email: form.email,
        password: form.password,
        phone: form.phone,
        country: form.country,
        businessName: form.businessName,
        businessCategory: form.businessCategory,
      });

      toast.success("Account created successfully! Welcome to Revora.");
      navigate("/app");
    } catch (err: any) {
      toast.error(err.message || "Failed to create account. Please try again.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <AuthShell
      title="Start your trial"
      subtitle="14 days free. No card required."
      footer={
        <>
          Already have an account?{" "}
          <Link to="/login" className="text-foreground underline font-medium">
            Sign in
          </Link>
        </>
      }
    >
      <form onSubmit={handleSubmit} className="space-y-4">
        <div className="grid grid-cols-2 gap-3">
          <Field
            label="Full name *"
            name="fullName"
            value={form.fullName}
            onChange={handleChange}
            placeholder="Aarav Mehta"
            required
          />
          <Field
            label="Phone"
            name="phone"
            value={form.phone}
            onChange={handleChange}
            placeholder="+91 98xxx 12345"
          />
        </div>

        <Field
          label="Email *"
          type="email"
          name="email"
          value={form.email}
          onChange={handleChange}
          placeholder="you@business.com"
          required
        />

        <div className="grid grid-cols-2 gap-3">
          <Field
            label="Country"
            name="country"
            value={form.country}
            onChange={handleChange}
            placeholder="India"
          />
          <Field
            label="Business name *"
            name="businessName"
            value={form.businessName}
            onChange={handleChange}
            placeholder="Glow Salon"
            required
          />
        </div>

        <div>
          <label className="text-sm font-medium">Business category</label>
          <select
            name="businessCategory"
            value={form.businessCategory}
            onChange={handleChange}
            className="mt-1.5 w-full rounded-lg border border-input bg-background px-3 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-ring"
          >
            {categories.map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>
        </div>

        <div className="grid grid-cols-2 gap-3">
          <Field
            label="Password *"
            type="password"
            name="password"
            value={form.password}
            onChange={handleChange}
            placeholder="••••••••"
            required
          />
          <Field
            label="Confirm *"
            type="password"
            name="confirmPassword"
            value={form.confirmPassword}
            onChange={handleChange}
            placeholder="••••••••"
            required
          />
        </div>

        <button
          type="submit"
          disabled={loading}
          className="w-full rounded-full bg-primary text-primary-foreground py-3 font-medium hover:opacity-90 transition flex items-center justify-center gap-2 disabled:opacity-50"
        >
          {loading && <Loader2 className="size-4 animate-spin" />}
          {loading ? "Creating account..." : "Create account"}
        </button>
      </form>
    </AuthShell>
  );
}
