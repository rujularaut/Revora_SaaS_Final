import { Link, NavLink } from "react-router-dom";
import { useState } from "react";
import { Menu, X } from "lucide-react";

export default function MarketingNav() {
  const [open, setOpen] = useState(false);
  const links = [
    { to: "/how-it-works", label: "How It Works" },
    { to: "/features", label: "Features" },
    { to: "/who-its-for", label: "Who It's For" },
    { to: "/about", label: "About" },
    { to: "/contact", label: "Contact" },
  ];
  return (
    <nav className="sticky top-0 z-50 border-b border-border/60 bg-background/80 backdrop-blur-md">
      <div className="container flex h-16 items-center justify-between">
        <Link to="/" className="flex items-center gap-2">
          <span className="size-2.5 rounded-full bg-bloom" />
          <span className="text-lg font-semibold tracking-tight">ReviewPilot</span>
          <span className="hidden sm:inline text-xs text-muted-foreground italic font-serif">AI</span>
        </Link>
        <div className="hidden md:flex items-center gap-8 text-sm font-medium text-foreground/70">
          {links.map(l => (
            <NavLink key={l.to} to={l.to} className={({ isActive }) => isActive ? "text-foreground" : "hover:text-foreground transition-colors"}>
              {l.label}
            </NavLink>
          ))}
        </div>
        <div className="hidden md:flex items-center gap-3">
          <Link to="/login" className="text-sm font-medium text-foreground/70 hover:text-foreground">Sign in</Link>
          <Link to="/signup" className="rounded-full bg-primary text-primary-foreground px-5 py-2 text-sm font-medium hover:opacity-90 transition">Start Free</Link>
        </div>
        <button className="md:hidden p-2" onClick={() => setOpen(!open)} aria-label="Menu">
          {open ? <X className="size-5" /> : <Menu className="size-5" />}
        </button>
      </div>
      {open && (
        <div className="md:hidden border-t border-border/60 bg-background">
          <div className="container py-4 flex flex-col gap-3">
            {links.map(l => (
              <NavLink key={l.to} to={l.to} onClick={() => setOpen(false)} className="text-sm py-1.5 text-foreground/80">{l.label}</NavLink>
            ))}
            <div className="flex gap-2 pt-2">
              <Link to="/login" className="flex-1 text-center rounded-full border border-border px-4 py-2 text-sm">Sign in</Link>
              <Link to="/signup" className="flex-1 text-center rounded-full bg-primary text-primary-foreground px-4 py-2 text-sm">Start Free</Link>
            </div>
          </div>
        </div>
      )}
    </nav>
  );
}
