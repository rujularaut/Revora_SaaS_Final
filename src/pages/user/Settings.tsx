import { useState } from "react";
import { PageHeader } from "@/components/dashboard/StatCard";
import { ConfirmActionDialog } from "@/components/dashboard/ConfirmActionDialog";
import { useAuth } from "@/lib/auth";
import { apiClient } from "@/lib/api";
import { COUNTRIES, getCountryByName } from "@/lib/countries";
import { PhoneVerification, isSamePhone } from "@/components/PhoneVerification";
import { messageOf } from "@/hooks/use-load";
import type { ReviewPage, ReviewResponse } from "@/lib/contracts";
import { toast } from "sonner";
import {
  Building2,
  User,
  Lock,
  Download,
  Trash2,
  Loader2,
  ShieldCheck,
  CheckCircle2,
} from "lucide-react";

export default function Settings() {
  const { user, refreshUser, forgetSession, sessionReplaced } = useAuth();
  const [activeTab, setActiveTab] = useState<"business" | "user" | "security" | "export" | "danger">("business");

  // Business form
  const [bizForm, setBizForm] = useState({
    name: user?.businessName || "",
    category: user?.businessCategory || "Restaurant",
  });
  const [savingBiz, setSavingBiz] = useState(false);

  // User profile form
  const [userForm, setUserForm] = useState({
    fullName: user?.name || "",
    phone: user?.phone || "",
    country: user?.country || "India",
  });
  const [savingUser, setSavingUser] = useState(false);
  // Valid for one specific number only.
  const [verifiedPhone, setVerifiedPhone] = useState({ phone: "", token: "" });
  const phoneChanged = userForm.phone.trim() !== "" && !isSamePhone(userForm.phone, user?.phone);
  const phoneVerified = verifiedPhone.token !== "" && isSamePhone(verifiedPhone.phone, userForm.phone);

  // Password change form
  const [pwdForm, setPwdForm] = useState({
    currentPassword: "",
    newPassword: "",
    confirmPassword: "",
  });
  const [savingPwd, setSavingPwd] = useState(false);

  // Danger zone
  const [deactivating, setDeactivating] = useState(false);
  const [confirmDeactivate, setConfirmDeactivate] = useState(false);

  const handleCountryChange = (countryName: string) => {
    const config = getCountryByName(countryName);
    setUserForm((prev) => {
      let updatedPhone = prev.phone;
      if (!prev.phone || /^\+\d{1,4}\s?$/.test(prev.phone)) {
        updatedPhone = `${config.dialCode} `;
      }
      return {
        ...prev,
        country: countryName,
        phone: updatedPhone,
      };
    });
  };

  const handleSaveBusiness = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!bizForm.name.trim()) {
      toast.error("Business name cannot be blank.");
      return;
    }

    setSavingBiz(true);
    try {
      await apiClient("/settings/business", {
        method: "PUT",
        data: {
          name: bizForm.name.trim(),
          category: bizForm.category,
        },
      });
      await refreshUser();
      toast.success("Business profile updated successfully in database!");
    } catch (err) {
      toast.error(messageOf(err));
    } finally {
      setSavingBiz(false);
    }
  };

  const handleSaveUser = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!userForm.fullName.trim()) {
      toast.error("Full name cannot be blank.");
      return;
    }
    if (phoneChanged && !phoneVerified) {
      toast.error("Please verify the new phone number first.");
      return;
    }

    setSavingUser(true);
    try {
      await apiClient("/auth/profile", {
        method: "PUT",
        data: {
          full_name: userForm.fullName.trim(),
          phone: userForm.phone.trim() || null,
          phone_verification_token: phoneChanged ? verifiedPhone.token : null,
          country: userForm.country,
        },
      });
      await refreshUser();
      toast.success("User profile updated successfully!");
    } catch (err) {
      toast.error(messageOf(err));
    } finally {
      setSavingUser(false);
    }
  };

  const handleChangePassword = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!pwdForm.currentPassword || !pwdForm.newPassword) {
      toast.error("Please fill in both current and new passwords.");
      return;
    }

    if (pwdForm.newPassword.length < 8) {
      toast.error("New password must be at least 8 characters long.");
      return;
    }

    if (pwdForm.newPassword !== pwdForm.confirmPassword) {
      toast.error("New passwords do not match.");
      return;
    }

    setSavingPwd(true);
    try {
      await apiClient("/auth/change-password", {
        method: "PUT",
        data: {
          current_password: pwdForm.currentPassword,
          new_password: pwdForm.newPassword,
        },
      });
      sessionReplaced();
      toast.success("Password changed. Other devices have been signed out.");
      setPwdForm({ currentPassword: "", newPassword: "", confirmPassword: "" });
    } catch (err) {
      toast.error(messageOf(err));
    } finally {
      setSavingPwd(false);
    }
  };

  const allReviews = async () => {
    const reviews: ReviewResponse[] = [];
    for (let page = 1; ; page++) {
      const answer = await apiClient<ReviewPage>(`/reviews?page_size=100&page=${page}`);
      reviews.push(...answer.items);
      if (!answer.has_next) return reviews;
    }
  };

  const handleExportData = async () => {
    try {
      const [reviews, locations] = await Promise.all([
        allReviews(),
        apiClient<unknown[]>("/locations"),
      ]);

      const exportObject = {
        export_date: new Date().toISOString(),
        user: { name: user?.name, email: user?.email, country: user?.country },
        business: { name: user?.businessName, category: user?.businessCategory },
        locations,
        reviews,
      };

      const blob = new Blob([JSON.stringify(exportObject, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `tickreply_backup_${new Date().toISOString().slice(0, 10)}.json`;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      toast.success("Your export was downloaded.");
    } catch {
      toast.error("The export failed, so nothing was downloaded. Please try again.");
    }
  };

  const handleDeactivateAccount = async () => {
    setDeactivating(true);
    try {
      await apiClient("/auth/account", { method: "DELETE" });
      toast.success("Account deactivated.");
      setConfirmDeactivate(false);
      forgetSession();
    } catch (err) {
      toast.error(messageOf(err));
    } finally {
      setDeactivating(false);
    }
  };

  return (
    <>
      <PageHeader
        title="Settings & Account Configuration"
        subtitle="Manage your business identity, user profile, security, and data."
      />

      <div className="grid lg:grid-cols-4 gap-6 items-start">
        {/* Navigation Sidebar Tabs */}
        <div className="card-soft p-2 space-y-1">
          <button
            onClick={() => setActiveTab("business")}
            className={`w-full text-left px-4 py-2.5 rounded-xl text-xs font-semibold flex items-center gap-2.5 transition ${
              activeTab === "business" ? "bg-primary text-primary-foreground shadow-xs" : "hover:bg-muted text-muted-foreground hover:text-foreground"
            }`}
          >
            <Building2 className="size-4" /> Business Profile
          </button>
          <button
            onClick={() => setActiveTab("user")}
            className={`w-full text-left px-4 py-2.5 rounded-xl text-xs font-semibold flex items-center gap-2.5 transition ${
              activeTab === "user" ? "bg-primary text-primary-foreground shadow-xs" : "hover:bg-muted text-muted-foreground hover:text-foreground"
            }`}
          >
            <User className="size-4" /> Personal Profile
          </button>
          <button
            onClick={() => setActiveTab("security")}
            className={`w-full text-left px-4 py-2.5 rounded-xl text-xs font-semibold flex items-center gap-2.5 transition ${
              activeTab === "security" ? "bg-primary text-primary-foreground shadow-xs" : "hover:bg-muted text-muted-foreground hover:text-foreground"
            }`}
          >
            <Lock className="size-4" /> Security & Password
          </button>
          <button
            onClick={() => setActiveTab("export")}
            className={`w-full text-left px-4 py-2.5 rounded-xl text-xs font-semibold flex items-center gap-2.5 transition ${
              activeTab === "export" ? "bg-primary text-primary-foreground shadow-xs" : "hover:bg-muted text-muted-foreground hover:text-foreground"
            }`}
          >
            <Download className="size-4" /> Data Export
          </button>
          <button
            onClick={() => setActiveTab("danger")}
            className={`w-full text-left px-4 py-2.5 rounded-xl text-xs font-semibold flex items-center gap-2.5 transition ${
              activeTab === "danger" ? "bg-destructive text-destructive-foreground shadow-xs" : "hover:bg-destructive/10 text-destructive"
            }`}
          >
            <Trash2 className="size-4" /> Deactivate Account
          </button>
        </div>

        {/* Content Area */}
        <div className="lg:col-span-3 card-soft p-7 border border-border/80">
          {/* TAB 1: Business Profile */}
          {activeTab === "business" && (
            <form onSubmit={handleSaveBusiness} className="space-y-4 max-w-xl">
              <div>
                <h3 className="font-serif text-xl font-semibold">Business Information</h3>
                <p className="text-xs text-muted-foreground mt-0.5">
                  Your primary business trade name and operational category.
                </p>
              </div>

              <div>
                <label className="text-xs font-semibold text-muted-foreground">Business Name *</label>
                <input
                  type="text"
                  value={bizForm.name}
                  onChange={(e) => setBizForm({ ...bizForm, name: e.target.value })}
                  className="mt-1 w-full rounded-xl border border-input bg-background px-3 py-2 text-xs focus:outline-none focus:ring-2 focus:ring-primary"
                  required
                />
              </div>

              <div>
                <label className="text-xs font-semibold text-muted-foreground">Business Category</label>
                <select
                  value={bizForm.category}
                  onChange={(e) => setBizForm({ ...bizForm, category: e.target.value })}
                  className="mt-1 w-full rounded-xl border border-input bg-background px-3 py-2 text-xs focus:outline-none focus:ring-2 focus:ring-primary"
                >
                  {["Restaurant", "Salon", "Clinic", "Gym", "Coaching Class", "Hotel", "Local Store", "Other"].map((c) => (
                    <option key={c} value={c}>
                      {c}
                    </option>
                  ))}
                </select>
              </div>

              <div className="pt-2">
                <button
                  type="submit"
                  disabled={savingBiz}
                  className="rounded-full bg-primary text-primary-foreground px-6 py-2.5 text-xs font-semibold hover:opacity-90 transition flex items-center gap-2 disabled:opacity-50 shadow-sm"
                >
                  {savingBiz && <Loader2 className="size-3.5 animate-spin" />}
                  {savingBiz ? "Saving Changes..." : "Save Business Profile"}
                </button>
              </div>
            </form>
          )}

          {/* TAB 2: User Profile */}
          {activeTab === "user" && (
            <form onSubmit={handleSaveUser} className="space-y-4 max-w-xl">
              <div>
                <h3 className="font-serif text-xl font-semibold">Personal Account Details</h3>
                <p className="text-xs text-muted-foreground mt-0.5">
                  Update your contact details and home country.
                </p>
              </div>

              <div>
                <label className="text-xs font-semibold text-muted-foreground">Full Name *</label>
                <input
                  type="text"
                  value={userForm.fullName}
                  onChange={(e) => setUserForm({ ...userForm, fullName: e.target.value })}
                  className="mt-1 w-full rounded-xl border border-input bg-background px-3 py-2 text-xs focus:outline-none focus:ring-2 focus:ring-primary"
                  required
                />
              </div>

              <div>
                <label className="text-xs font-semibold text-muted-foreground">Account Email</label>
                <input
                  type="email"
                  value={user?.email || ""}
                  disabled
                  className="mt-1 w-full rounded-xl border border-input bg-muted/60 px-3 py-2 text-xs text-muted-foreground cursor-not-allowed"
                />
                <p className="text-[10px] text-muted-foreground mt-1">Email cannot be changed directly.</p>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="text-xs font-semibold text-muted-foreground">Country</label>
                  <select
                    value={userForm.country}
                    onChange={(e) => handleCountryChange(e.target.value)}
                    className="mt-1 w-full rounded-xl border border-input bg-background px-3 py-2 text-xs focus:outline-none focus:ring-2 focus:ring-primary"
                  >
                    {COUNTRIES.map((c) => (
                      <option key={c.code} value={c.name}>
                        {c.flag} {c.name} ({c.dialCode})
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label className="text-xs font-semibold text-muted-foreground">Phone Number</label>
                  <input
                    type="text"
                    value={userForm.phone}
                    onChange={(e) => setUserForm({ ...userForm, phone: e.target.value })}
                    placeholder="+91 98xxx 12345"
                    className="mt-1 w-full rounded-xl border border-input bg-background px-3 py-2 text-xs focus:outline-none focus:ring-2 focus:ring-primary font-mono"
                  />
                </div>
              </div>

              {phoneChanged && !phoneVerified && (
                <PhoneVerification
                  key={userForm.phone}
                  phone={userForm.phone}
                  onVerified={(token) => setVerifiedPhone({ phone: userForm.phone, token })}
                />
              )}

              <div className="pt-2">
                <button
                  type="submit"
                  disabled={savingUser}
                  className="rounded-full bg-primary text-primary-foreground px-6 py-2.5 text-xs font-semibold hover:opacity-90 transition flex items-center gap-2 disabled:opacity-50 shadow-sm"
                >
                  {savingUser && <Loader2 className="size-3.5 animate-spin" />}
                  {savingUser ? "Saving Changes..." : "Save Profile"}
                </button>
              </div>
            </form>
          )}

          {/* TAB 3: Security & Password */}
          {activeTab === "security" && (
            <form onSubmit={handleChangePassword} className="space-y-4 max-w-xl">
              <div>
                <h3 className="font-serif text-xl font-semibold">Change Password</h3>
                <p className="text-xs text-muted-foreground mt-0.5">
                  Ensure your account is using a long, random password to stay secure.
                </p>
              </div>

              <div>
                <label className="text-xs font-semibold text-muted-foreground">Current Password *</label>
                <input
                  type="password"
                  value={pwdForm.currentPassword}
                  onChange={(e) => setPwdForm({ ...pwdForm, currentPassword: e.target.value })}
                  placeholder="••••••••"
                  className="mt-1 w-full rounded-xl border border-input bg-background px-3 py-2 text-xs focus:outline-none focus:ring-2 focus:ring-primary"
                  required
                />
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="text-xs font-semibold text-muted-foreground">New Password *</label>
                  <input
                    type="password"
                    value={pwdForm.newPassword}
                    onChange={(e) => setPwdForm({ ...pwdForm, newPassword: e.target.value })}
                    placeholder="••••••••"
                    className="mt-1 w-full rounded-xl border border-input bg-background px-3 py-2 text-xs focus:outline-none focus:ring-2 focus:ring-primary"
                    required
                  />
                </div>
                <div>
                  <label className="text-xs font-semibold text-muted-foreground">Confirm New Password *</label>
                  <input
                    type="password"
                    value={pwdForm.confirmPassword}
                    onChange={(e) => setPwdForm({ ...pwdForm, confirmPassword: e.target.value })}
                    placeholder="••••••••"
                    className="mt-1 w-full rounded-xl border border-input bg-background px-3 py-2 text-xs focus:outline-none focus:ring-2 focus:ring-primary"
                    required
                  />
                </div>
              </div>

              <div className="pt-2">
                <button
                  type="submit"
                  disabled={savingPwd}
                  className="rounded-full bg-primary text-primary-foreground px-6 py-2.5 text-xs font-semibold hover:opacity-90 transition flex items-center gap-2 disabled:opacity-50 shadow-sm"
                >
                  {savingPwd && <Loader2 className="size-3.5 animate-spin" />}
                  {savingPwd ? "Updating Password..." : "Update Password"}
                </button>
              </div>
            </form>
          )}

          {/* TAB 4: Data Export */}
          {activeTab === "export" && (
            <div className="space-y-4 max-w-xl">
              <div>
                <h3 className="font-serif text-xl font-semibold">Data Backup & Export</h3>
                <p className="text-xs text-muted-foreground mt-0.5">
                  Download your reviews, replies and locations as a JSON file.
                </p>
              </div>

              <div className="p-4 rounded-2xl bg-muted/40 border border-border/80 text-xs space-y-2">
                <div className="flex items-center gap-2 text-foreground font-semibold">
                  <ShieldCheck className="size-4 text-emerald-500" /> Complete Ownership of Your Data
                </div>
                <p className="text-muted-foreground leading-relaxed">
                  Your export contains all Google review drafts, historical status updates, and location configurations.
                </p>
              </div>

              <button
                type="button"
                onClick={handleExportData}
                className="rounded-full bg-primary text-primary-foreground px-6 py-2.5 text-xs font-semibold hover:opacity-90 transition inline-flex items-center gap-2 shadow-sm"
              >
                <Download className="size-4" /> Download Complete JSON Archive
              </button>
            </div>
          )}

          {/* TAB 5: Danger Zone */}
          {activeTab === "danger" && (
            <div className="space-y-4 max-w-xl">
              <div>
                <h3 className="font-serif text-xl font-semibold text-destructive">Deactivate Account</h3>
                <p className="text-xs text-muted-foreground mt-0.5">
                  Close your access to TickReply.
                </p>
              </div>

              <div className="p-4 rounded-2xl bg-destructive/10 border border-destructive/20 text-xs text-destructive space-y-2">
                <div className="font-semibold">You cannot undo this yourself</div>
                <p className="leading-relaxed">
                  You are signed out everywhere and the Google connection is given up. Your data is not deleted, and paid time is not refunded automatically.
                </p>
              </div>

              <button
                type="button"
                onClick={() => setConfirmDeactivate(true)}
                disabled={deactivating}
                className="rounded-full bg-destructive text-destructive-foreground px-6 py-2.5 text-xs font-semibold hover:opacity-90 transition inline-flex items-center gap-2 disabled:opacity-50 shadow-sm"
              >
                {deactivating && <Loader2 className="size-3.5 animate-spin" />}
                {deactivating ? "Deactivating..." : "Deactivate Account Now"}
              </button>
            </div>
          )}
        </div>
      </div>
      <ConfirmActionDialog
        open={confirmDeactivate}
        onOpenChange={setConfirmDeactivate}
        title="Deactivate your account?"
        description="You will be signed out everywhere and your Google connection will be removed. Your business data is not deleted, and paid time is not refunded automatically. You cannot undo this yourself."
        confirmLabel="Deactivate account"
        pendingLabel="Deactivating..."
        pending={deactivating}
        onConfirm={handleDeactivateAccount}
      />
    </>
  );
}
