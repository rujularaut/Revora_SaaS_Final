import { useState, useMemo } from "react";
import { Link, useNavigate, Navigate } from "react-router-dom";
import { AuthShell, Field } from "@/components/auth/AuthShell";
import { useAuth } from "@/lib/auth";
import { COUNTRIES, getCountryByName } from "@/lib/countries";
import { apiClient, ApiRequestError } from "@/lib/api";
import { messageOf, useLoad } from "@/hooks/use-load";
import { LoadState } from "@/components/dashboard/LoadState";
import { toast } from "sonner";
import { Loader2, Check, X, ShieldCheck, PhoneCall, CheckCircle2, MessageSquare } from "lucide-react";

const categories = ["Restaurant", "Salon", "Clinic", "Gym", "Coaching Class", "Hotel", "Local Store", "Other"];

/** Both addresses are missing in development, where nothing is published to agree to. */
interface SignupStatus {
  open: boolean;
  terms_url: string | null;
  privacy_url: string | null;
}

export default function Signup() {
  const status = useLoad<SignupStatus>("/auth/signup-status");
  if (status.data?.open) return <SignupForm termsUrl={status.data.terms_url} privacyUrl={status.data.privacy_url} />;
  return (
    <AuthShell
      title={status.data ? "Signup is not open yet" : "Start your trial"}
      subtitle={status.data ? "New accounts cannot be created at the moment." : ""}
      footer={
        <>
          Already have an account?{" "}
          <Link to="/login" className="text-foreground underline font-medium">
            Sign in
          </Link>
        </>
      }
    >
      <LoadState load={status} loading="One moment...">
        {() => null}
      </LoadState>
    </AuthShell>
  );
}

function SignupForm({ termsUrl, privacyUrl }: { termsUrl: string | null; privacyUrl: string | null }) {
  const hasDocuments = Boolean(termsUrl && privacyUrl);
  const { signup, user } = useAuth();
  const navigate = useNavigate();
  const [loading, setLoading] = useState(false);
  const [agreedTerms, setAgreedTerms] = useState(false);

  // OTP State
  const [otpSent, setOtpSent] = useState(false);
  const [otpCode, setOtpCode] = useState("");
  // Proof from the server that this phone was verified; signup is refused without it.
  const [verificationToken, setVerificationToken] = useState("");
  const isVerified = verificationToken !== "";
  const [sendingOtp, setSendingOtp] = useState(false);
  const [verifyingOtp, setVerifyingOtp] = useState(false);
  // TEMPORARY, development server only; the backend decides whether it is allowed.
  const [skipOtp, setSkipOtp] = useState(false);

  const [form, setForm] = useState({
    fullName: "",
    phone: "+91 ",
    email: "",
    country: "India",
    businessName: "",
    businessCategory: "Restaurant",
    customBusinessCategory: "",
    password: "",
    confirmPassword: "",
  });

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

  // If already logged in, redirect properly once user profile is loaded
  if (user) {
    if (user.role === "admin") {
      return <Navigate to="/admin" replace />;
    }
    return <Navigate to="/app" replace />;
  }

  const handleCountryChange = (e: React.ChangeEvent<HTMLSelectElement>) => {
    const selectedCountryName = e.target.value;
    const countryConfig = getCountryByName(selectedCountryName);
    
    setVerificationToken("");
    setOtpSent(false);

    setForm((prev) => {
      // Extract subscriber digits if user already typed digits after dial code
      const rawDigits = prev.phone.replace(/^\+\d{1,4}\s?/, "").trim();
      const updatedPhone = rawDigits ? `${countryConfig.dialCode} ${rawDigits}` : `${countryConfig.dialCode} `;

      return {
        ...prev,
        country: selectedCountryName,
        phone: updatedPhone,
      };
    });
  };

  const handleChange = (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => {
    if (e.target.name === "phone") {
      setVerificationToken("");
    }
    setForm((prev) => ({ ...prev, [e.target.name]: e.target.value }));
  };

  const handleSendOTP = async () => {
    if (!form.phone.trim() || form.phone.trim().length < 7) {
      toast.error("Please enter a valid phone number with dial code first.");
      return;
    }
    setSendingOtp(true);
    try {
      const res = await apiClient<{ message: string }>("/auth/send-otp", {
        method: "POST",
        data: { phone: form.phone.trim() },
      });
      setOtpSent(true);
      toast.info(res.message);
    } catch (err) {
      toast.error(messageOf(err));
    } finally {
      setSendingOtp(false);
    }
  };

  const handleVerifyOTP = async () => {
    if (!otpCode.trim() || otpCode.trim().length < 4) {
      toast.error("Please enter the 6-digit OTP code.");
      return;
    }
    setVerifyingOtp(true);
    try {
      const res = await apiClient<{ phone_verification_token: string }>("/auth/verify-otp", {
        method: "POST",
        data: { phone: form.phone.trim(), otp: otpCode.trim() },
      });
      setVerificationToken(res.phone_verification_token);
      toast.success("Phone number verified successfully! ✓");
    } catch (err) {
      toast.error(messageOf(err));
    } finally {
      setVerifyingOtp(false);
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();

    // Validations
    if (!form.fullName.trim() || !form.email.trim() || !form.password || !form.businessName.trim()) {
      toast.error("Please fill in all required fields.");
      return;
    }

    if (form.businessCategory === "Other" && !form.customBusinessCategory.trim()) {
      toast.error("Please enter your business category.");
      return;
    }

    if (form.businessCategory === "Other" && form.customBusinessCategory.trim().length > 100) {
      toast.error("Business category must be 100 characters or fewer.");
      return;
    }

    if (!isVerified && !skipOtp) {
      toast.error("Please verify your phone number via OTP before completing signup.");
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

    if (hasDocuments && !agreedTerms) {
      toast.error("Please agree to the Terms of Service and Privacy Policy.");
      return;
    }

    setLoading(true);
    try {
      await signup({
        fullName: form.fullName.trim(),
        email: form.email.trim(),
        password: form.password,
        phone: form.phone.trim(),
        phoneVerificationToken: verificationToken,
        acceptedDocuments: hasDocuments && agreedTerms,
        skipPhoneVerification: skipOtp && !isVerified,
        country: form.country,
        businessName: form.businessName.trim(),
        businessCategory:
          form.businessCategory === "Other"
            ? form.customBusinessCategory.trim()
            : form.businessCategory,
      });

      toast.success(
        isVerified
          ? "Account created & phone verified! Welcome to TickReply."
          : "Account created without phone verification (development)."
      );
      navigate("/app");
    } catch (err) {
      if (err instanceof ApiRequestError && err.code === "PHONE_NOT_VERIFIED") {
        // The proof expires after 30 minutes: let the user request a new code.
        setVerificationToken("");
        setOtpSent(false);
        setOtpCode("");
      }
      toast.error(
        skipOtp && !isVerified && err instanceof ApiRequestError && err.status === 404
          ? "The backend does not allow skipping verification. Set DEV_OTP_BYPASS=true and restart it."
          : messageOf(err)
      );
    } finally {
      setLoading(false);
    }
  };

  return (
    <AuthShell
      title="Start your trial"
      subtitle="14 days free. No card needed."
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
        <Field
          label="Full name *"
          name="fullName"
          value={form.fullName}
          onChange={handleChange}
          placeholder="Aarav Mehta"
          required
        />

        <div className="grid grid-cols-2 gap-3">
          <div>
            <label className="text-sm font-medium">Select Country *</label>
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

          <div>
            <label className="text-sm font-medium flex items-center justify-between">
              <span>WhatsApp Number *</span>
              {isVerified && (
                <span className="text-xs font-semibold text-emerald-600 dark:text-emerald-400 flex items-center gap-1">
                  <CheckCircle2 className="size-3.5" /> Verified
                </span>
              )}
            </label>
            <div className="mt-1.5 flex gap-2">
              <input
                type="text"
                name="phone"
                value={form.phone}
                onChange={handleChange}
                disabled={isVerified}
                placeholder="+91 9876543210"
                className="w-full rounded-lg border border-input bg-background px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-ring disabled:opacity-60 font-mono"
              />
              {!isVerified && (
                <button
                  type="button"
                  onClick={handleSendOTP}
                  disabled={sendingOtp}
                  className="shrink-0 rounded-lg bg-emerald-600 text-white px-3 py-2 text-xs font-semibold hover:bg-emerald-700 transition flex items-center gap-1 disabled:opacity-50"
                >
                  {sendingOtp ? <Loader2 className="size-3.5 animate-spin" /> : <MessageSquare className="size-3.5" />}
                  <span>{otpSent ? "Resend" : "Send OTP"}</span>
                </button>
              )}
            </div>
          </div>
        </div>

        {/* Real-Time OTP Verification Input Box */}
        {otpSent && !isVerified && (
          <div className="p-3 bg-emerald-500/10 border border-emerald-500/30 rounded-xl space-y-2 animate-in fade-in slide-in-from-top-2 duration-300">
            <div className="flex items-center justify-between">
              <label className="text-xs font-semibold text-emerald-700 dark:text-emerald-400 flex items-center gap-1.5">
                <PhoneCall className="size-3.5" /> Enter the 6-digit code from WhatsApp
              </label>
            </div>
            <div className="flex gap-2">
              <input
                type="text"
                maxLength={6}
                value={otpCode}
                onChange={(e) => setOtpCode(e.target.value)}
                placeholder="123456"
                className="w-full rounded-lg border border-emerald-500/40 bg-background px-3 py-2 text-center text-base tracking-widest font-mono font-bold focus:outline-none focus:ring-2 focus:ring-emerald-500"
              />
              <button
                type="button"
                onClick={handleVerifyOTP}
                disabled={verifyingOtp}
                className="shrink-0 rounded-lg bg-emerald-600 text-white px-4 py-2 text-xs font-semibold hover:bg-emerald-700 transition flex items-center gap-1.5 disabled:opacity-50"
              >
                {verifyingOtp && <Loader2 className="size-3.5 animate-spin" />}
                <span>Verify OTP</span>
              </button>
            </div>
          </div>
        )}

        {import.meta.env.DEV && !isVerified && (
          <label className="flex items-center gap-2 text-xs text-muted-foreground">
            <input type="checkbox" checked={skipOtp} onChange={(e) => setSkipOtp(e.target.checked)} />
            Development only: skip WhatsApp verification
          </label>
        )}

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
            label="Business name *"
            name="businessName"
            value={form.businessName}
            onChange={handleChange}
            placeholder="Glow Salon"
            required
          />
          <div>
            <label htmlFor="businessCategory" className="text-sm font-medium">Business category</label>
            <select
              id="businessCategory"
              name="businessCategory"
              value={form.businessCategory}
              onChange={handleChange}
              required
              className="mt-1.5 w-full rounded-lg border border-input bg-background px-3 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-ring"
            >
              {categories.map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </select>
          </div>
        </div>
        {form.businessCategory === "Other" && (
          <Field
            label="Custom business category *"
            name="customBusinessCategory"
            value={form.customBusinessCategory}
            onChange={handleChange}
            placeholder="Describe your business"
            maxLength={100}
            required
          />
        )}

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
        {hasDocuments ? (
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
              <a href={termsUrl!} target="_blank" rel="noopener noreferrer" className="text-foreground underline">Terms of Service</a>
              {" "}and the{" "}
              <a href={privacyUrl!} target="_blank" rel="noopener noreferrer" className="text-foreground underline">Privacy Policy</a>.
            </label>
          </div>
        ) : (
          <p className="text-xs text-muted-foreground">
            Development only: there are no Terms or Privacy Policy yet, so you are not agreeing to any.
          </p>
        )}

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
