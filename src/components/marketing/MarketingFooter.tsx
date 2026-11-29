import { Link } from "react-router-dom";

export default function MarketingFooter() {
  return (
    <footer className="border-t border-border/60 mt-24">
      <div className="container py-16 grid gap-10 md:grid-cols-4 text-sm">
        <div>
          <div className="flex items-center gap-2 mb-3">
            <span className="size-2.5 rounded-full bg-bloom" />
            <span className="font-semibold">TickReply AI</span>
          </div>
          <p className="text-muted-foreground leading-relaxed">AI-powered Google review replies with WhatsApp approval, built for small businesses.</p>
        </div>
        <div>
          <div className="eyebrow mb-3">Product</div>
          <ul className="space-y-2 text-foreground/70">
            <li><Link to="/features">Features</Link></li>
            <li><Link to="/how-it-works">How it works</Link></li>
            <li><Link to="/who-its-for">Who it's for</Link></li>
          </ul>
        </div>
        <div>
          <div className="eyebrow mb-3">Company</div>
          <ul className="space-y-2 text-foreground/70">
            <li><Link to="/about">About</Link></li>
            <li><Link to="/contact">Contact</Link></li>
          </ul>
        </div>
        <div>
          <div className="eyebrow mb-3">Legal</div>
          <ul className="space-y-2 text-foreground/70">
            <li><Link to="/privacy-policy">Privacy Policy</Link></li>
            <li><Link to="/terms">Terms of Service</Link></li>
          </ul>
        </div>
      </div>
      <div className="border-t border-border/60">
        <div className="container py-6 text-xs text-muted-foreground flex flex-col sm:flex-row justify-between gap-2">
          <span>[OPERATOR — legal name and registered address to be inserted before launch] · <a href="mailto:vintagecottage919@gmail.com" className="hover:text-foreground">vintagecottage919@gmail.com</a></span>
          <span className="italic font-serif">Reply, refined.</span>
        </div>
      </div>
    </footer>
  );
}
