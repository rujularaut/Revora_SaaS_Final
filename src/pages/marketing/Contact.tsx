import { Mail } from "lucide-react";
import usePageMeta from "@/hooks/usePageMeta";

export default function Contact() {
  usePageMeta(
    "Contact | TickReply",
    "Send us an email with questions or to learn more, and we'll reply within a few hours.",
  );

  return (
    <section className="container py-24 max-w-2xl mx-auto">
      <span className="eyebrow">Talk to us</span>
      <h1 className="editorial-h1 mt-3">We'd love to <span className="italic">hear</span> from you</h1>
      <p className="mt-5 text-muted-foreground leading-relaxed">
        Questions or want to learn more? Send us an email and we'll reply within a few hours.
      </p>
      <div className="mt-10">
        <div className="flex items-center gap-4 card-soft p-5">
          <div className="size-10 rounded-lg bg-bloom-soft text-bloom grid place-items-center shrink-0">
            <Mail className="size-5" />
          </div>
          <div>
            <div className="text-xs uppercase tracking-wider text-muted-foreground mb-1">Email</div>
            <a
              href="mailto:admin@tickreply.com"
              className="font-medium text-foreground hover:text-primary transition-colors"
            >
              admin@tickreply.com
            </a>
          </div>
        </div>
      </div>
    </section>
  );
}
