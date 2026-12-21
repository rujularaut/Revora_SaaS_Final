import { Link } from "react-router-dom";

/** There is no public contact address yet, so none is shown and there is no form to fill in. */
export default function Contact() {
  return (
    <section className="container py-24">
      <div className="max-w-2xl mx-auto">
        <span className="eyebrow">Contact</span>
        <h1 className="editorial-h1 mt-3">Need <span className="italic">help</span>?</h1>
        <p className="mt-5 text-muted-foreground leading-relaxed">
          If you have an account, sign in and open a ticket on the Support page. There is no public contact address yet.
        </p>
        <Link to="/login" className="mt-8 inline-flex rounded-full bg-primary text-primary-foreground px-7 py-3.5 font-medium hover:opacity-90 transition">
          Sign in
        </Link>
      </div>
    </section>
  );
}
