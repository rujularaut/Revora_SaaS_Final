import { useState, useMemo } from "react";
import { Link, useNavigate, Navigate } from "react-router-dom";
import { AuthShell, Field } from "@/components/auth/AuthShell";
import { useAuth } from "@/lib/auth";
import { COUNTRIES, getCountryByName } from "@/lib/countries";
import { toast } from "sonner";
import { Loader2, Check, X, ShieldCheck } from "lucide-react";

const categories = ["Restaurant", "Salon", "Clinic", "Gym", "Coaching Class", "Hotel", "Local Store", "Other"];

export default function Signup() {
  const { signup, token, user } = useAuth();
  const navigate = useNavigate();
  const [loading, setLoading] = useState(false);
  const [agreedTerms, setAgreedTerms] = useState(false);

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

  // If already logged in, redirect
  if (token) {
    if (user?.role === "admin") {
      return <Navigate to="/admin" replace />;
    }
    return <Navigate to="/app" replace />;
  }

  // Password strength calculation
  const passwordCriteria = useMemo(() => {
    const p = form.password;
    return {
      length: p.length >= 8,
      hasUpper: /[A-Z]/.test(p),
      hasLower: /[a-z]/.test(p),
      hasNumber: /[0-9]/.test(p),
      hasSpecial: /[^A-Za-z0-9]/.test(p),
    };
  }, [form.password]);

  const passwordScore = useMemo(() => {
    return Object.values(passwordCriteria).filter(Boolean).length;
  }, [passwordCriteria]);

  const strengthColor = useMemo(() => {
    if (passwordScore <= 1) return "bg-destructive";
    if (passwordScore <= 3) return "bg-amber-500";
    if (passwordScore === 4) return "bg-blue-500";
    return "bg-emerald-500";
  }, [passwordScore]);

  const strengthLabel = useMemo(() => {
    if (!form.password) return "";
    if (passwordScore <= 1) return "Weak";
    if (passwordScore <= 3) return "Fair";
    if (passwordScore === 4) return "Good";
    return "Strong";
  }, [passwordScore, form.password]);

  const handleCountryChange = (e: React.ChangeEvent<HTMLSelectElement>) => {
    const selectedCountryName = e.target.value;
    const countryConfig = getCountryByName(selectedCountryName);
    
    // Auto-update phone prefix if phone is empty or only had old prefix
    setForm((prev) => {
      let updatedPhone = prev.phone;
      if (!prev.phone || /^\+\d{1,4}\s?$/.test(prev.phone)) {
        updatedPhone = `${countryConfig.dialCode} `;
      }
      return {
        ...prev,
        country: selectedCountryName,
        phone: updatedPhone,
      };
    });
  };

  const handleChange = (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => {
    setForm((prev) => ({ ...prev, [e.target.name]: e.target.value }));
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();

    // Validations
    if (!form.fullName.trim() || !form.email.trim() || !form.password || !form.businessName.trim()) {
      toast.error("Please fill in all required fields.");
      return;
    }

    // Email format validation
    const emailRegex = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
    if (!emailRegex.test(form.email.trim())) {
      toast.error("Please enter a valid email address.");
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

    if (!agreedTerms) {
      toast.error("Please agree to the Terms of Service and Privacy Policy.");
      return;
    }

    setLoading(true);
    try {
      await signup({
        fullName: form.fullName.trim(),
        email: form.email.trim(),
        password: form.password,
        phone: form.phone.trim() || undefined,
        country: form.country,
        businessName: form.businessName.trim(),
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
      subtitle="14 days free. No credit card required."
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
          <div>
            <label className="text-sm font-medium">Country *</label>
            <select
              name="country"
              value={form.country}
              onChange={handleCountryChange}
              className="mt-1.5 w-full rounded-lg border border-input bg-background px-3 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-ring"
            >
              {COUNTRIES.map((c) => (
                <option key={c.code} value={c.name}>
                  {c.flag} {c.name} ({c.dialCode})
                </option>
              ))}
            </select>
          </div>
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

        {/* Password Strength Meter */}
        {form.password.length > 0 && (
          <div className="p-3 bg-muted/40 rounded-lg border border-border/60 text-xs space-y-2">
            <div className="flex items-center justify-between">
              <span className="font-medium text-muted-foreground flex items-center gap-1.5">
                <ShieldCheck className="size-3.5 text-primary" /> Password Strength:
              </span>
              <span className="font-semibold">{strengthLabel}</span>
            </div>
            <div className="h-1.5 w-full bg-muted rounded-full overflow-hidden">
              <div
                className={`h-full transition-all duration-300 ${strengthColor}`}
                style={{ width: `${(passwordScore / 5) * 100}%` }}
              />
            </div>
            <div className="grid grid-cols-2 gap-x-2 gap-y-1 text-[11px] text-muted-foreground pt-1">
              <div className="flex items-center gap-1">
                {passwordCriteria.length ? <Check className="size-3 text-emerald-500" /> : <X className="size-3 text-muted-foreground" />}
                8+ characters
              </div>
              <div className="flex items-center gap-1">
                {passwordCriteria.hasUpper && passwordCriteria.hasLower ? <Check className="size-3 text-emerald-500" /> : <X className="size-3 text-muted-foreground" />}
                Upper & lower case
              </div>
              <div className="flex items-center gap-1">
                {passwordCriteria.hasNumber ? <Check className="size-3 text-emerald-500" /> : <X className="size-3 text-muted-foreground" />}
                Includes numbers
              </div>
              <div className="flex items-center gap-1">
                {passwordCriteria.hasSpecial ? <Check className="size-3 text-emerald-500" /> : <X className="size-3 text-muted-foreground" />}
                Special characters
              </div>
            </div>
          </div>
        )}

        {/* Terms and Conditions checkbox */}
        <div className="flex items-start gap-2.5 pt-1">
          <input
            type="checkbox"
            id="terms"
            checked={agreedTerms}
            onChange={(e) => setAgreedTerms(e.target.checked)}
            className="mt-1 size-4 rounded border-input text-primary focus:ring-ring"
          />
          <label htmlFor="terms" className="text-xs text-muted-foreground leading-snug cursor-pointer">
            I agree to the{" "}
            <a href="#/about" target="_blank" rel="noreferrer" className="text-foreground underline">
              Terms of Service
            </a>{" "}
            and{" "}
            <a href="#/about" target="_blank" rel="noreferrer" className="text-foreground underline">
              Privacy Policy
            </a>
            .
          </label>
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
