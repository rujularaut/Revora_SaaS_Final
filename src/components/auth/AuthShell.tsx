import { Link, useNavigate } from "react-router-dom";
import { ReactNode } from "react";
import { useAuth } from "@/lib/auth";

export function AuthShell({
  title,
  subtitle,
  children,
  footer,
}: {
  title: string;
  subtitle: string;
  children: ReactNode;
  footer?: ReactNode;
}) {
  return (
    <div className="relative min-h-screen flex items-center justify-center bg-background px-6">
      {/* Logo */}
      <Link
        to="/"
        className="absolute top-8 left-8 flex items-center gap-2 hover:opacity-80 transition"
      >
        <span className="size-2.5 rounded-full bg-bloom" />
        <span className="font-semibold">Revora</span>
        <span className="italic font-serif text-sm opacity-70">AI</span>
      </Link>

      {/* Auth Form */}
      <div className="w-full max-w-sm">
        <h1 className="font-serif text-4xl">{title}</h1>
        <p className="mt-2 text-muted-foreground">{subtitle}</p>

        <div className="mt-8">{children}</div>

        {footer && (
          <div className="mt-6 text-center text-sm text-muted-foreground">
            {footer}
          </div>
        )}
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
