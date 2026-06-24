import { PageHeader } from "@/components/dashboard/StatCard";

const sections = [
  { t: "Business profile", d: "Name, category, address, branding." },
  { t: "User profile", d: "Your personal details and avatar." },
  { t: "Team members", d: "Invite teammates to manage replies together." },
  { t: "Notification preferences", d: "Email, WhatsApp and in-app alert settings." },
  { t: "Security", d: "Password, 2FA, active sessions." },
  { t: "Data export", d: "Download all your reviews and replies." },
  { t: "Delete account", d: "Permanently remove your business and data." },
];

export default function Settings() {
  return (
    <>
      <PageHeader title="Settings" subtitle="Manage your account, team and preferences." />
      <div className="space-y-3">
        {sections.map(s => (
          <button key={s.t} className="w-full card-soft p-5 text-left hover:bg-secondary/30 transition flex justify-between items-center">
            <div>
              <h3 className="font-medium">{s.t}</h3>
              <p className="text-sm text-muted-foreground">{s.d}</p>
            </div>
            <span className="text-muted-foreground">→</span>
          </button>
        ))}
      </div>
    </>
  );
}
