import { Link } from "react-router-dom";
import { ArrowRight } from "lucide-react";
import usePageMeta from "@/hooks/usePageMeta";

export default function About() {
  usePageMeta(
    "About | TickReply",
    "TickReply helps small businesses protect their online reputation with thoughtful, brand-aligned responses approved in a tap on WhatsApp.",
  );

  return (
    <section className="container py-24 max-w-3xl">
      <span className="eyebrow">Our mission</span>
      <h1 className="editorial-h1 mt-3">We help small businesses <span className="italic">protect</span> their online reputation</h1>
      <div className="prose prose-slate mt-10 space-y-6 text-lg text-foreground/80 leading-relaxed font-serif">
        <p>
          Every review is a customer reaching out. Many business owners feel overwhelmed — replying to reviews felt like another chore on a never-ending list, and silence was costing them stars.
        </p>
        <p>
          TickReply was built to give users back their time without giving up their voice. Our AI drafts thoughtful, brand-aligned responses; you approve them in a tap on WhatsApp.
        </p>
        <p>
          We believe technology should feel like a calm, capable assistant — not another notification. That's the standard we hold ourselves to.
        </p>
      </div>
      <div className="mt-12">
        <Link to="/contact" className="inline-flex items-center gap-2 rounded-full bg-primary text-primary-foreground px-7 py-3.5 font-medium hover:opacity-90 transition">
          Contact us <ArrowRight className="size-4" />
        </Link>
      </div>
    </section>
  );
}
