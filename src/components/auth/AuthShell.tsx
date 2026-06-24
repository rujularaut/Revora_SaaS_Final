import { Link, useNavigate } from "react-router-dom";
import { ReactNode } from "react";
import { useAuth } from "@/lib/auth";

export function AuthShell({ title, subtitle, children, footer }: { title: string; subtitle: string; children: ReactNode; footer?: ReactNode }) {
  return (
    <div className="min-h-screen grid lg:grid-cols-2 bg-background">
      <div className="hidden lg:flex relative overflow-hidden bg-primary text-primary-foreground p-12 flex-col justify-between">
        <Link to="/" className="flex items-center gap-2">
          <span className="size-2.5 rounded-full bg-bloom" />
          <span className="font-semibold">ReviewPilot</span>
          <span className="italic font-serif text-sm opacity-70">AI</span>
        </Link>
        <div>
          <p className="font-serif text-3xl italic leading-snug max-w-md">"We went from 4.1 to 4.7 stars in 3 months. Our staff finally has time back."</p>
          <p className="mt-4 text-sm opacity-70">— Aarav, Glow Salon</p>
        </div>
        <div className="absolute -right-32 -bottom-32 size-96 rounded-full bg-bloom/20 blur-3xl" />
      </div>
      <div className="flex items-center justify-center p-8">
        <div className="w-full max-w-sm">
          <h1 className="font-serif text-4xl">{title}</h1>
          <p className="text-muted-foreground mt-2">{subtitle}</p>
          <div className="mt-8">{children}</div>
          {footer && <div className="mt-6 text-sm text-muted-foreground text-center">{footer}</div>}
        </div>
      </div>
    </div>
  );
}

export function Field({ label, ...rest }: any) {
  return (
    <div>
      <label className="text-sm font-medium">{label}</label>
      <input {...rest} className="mt-1.5 w-full rounded-lg border border-input bg-background px-3 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-ring" />
    </div>
  );
}

export function useMockLogin() {
  const { login } = useAuth();
  const nav = useNavigate();
  return (role: "owner" | "admin") => {
    login(role, role === "admin" ? "Founder" : "Aarav Mehta");
    nav(role === "admin" ? "/admin" : "/app");
  };
}
