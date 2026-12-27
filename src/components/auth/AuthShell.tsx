import { Link } from "react-router-dom";
import type { InputHTMLAttributes, ReactNode } from "react";
import { BackButton } from "@/components/navigation/BackButton";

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
        <span className="font-semibold">TickReply</span>
        <span className="italic font-serif text-sm opacity-70">AI</span>
      </Link>

      {/* Auth Form */}
      <div className="w-full max-w-sm">
        <div className="mb-5">
          <BackButton />
        </div>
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
interface FieldProps extends InputHTMLAttributes<HTMLInputElement> {
  label: string;
}

export function Field({ label, id, name, ...rest }: FieldProps) {
  const fieldId = id ?? name;
  return (
    <div>
      <label htmlFor={fieldId} className="text-sm font-medium">{label}</label>
      <input id={fieldId} name={name} {...rest} className="mt-1.5 w-full rounded-lg border border-input bg-background px-3 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-ring" />
    </div>
  );
}

