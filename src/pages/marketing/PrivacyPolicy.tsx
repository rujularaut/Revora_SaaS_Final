import usePageMeta from "@/hooks/usePageMeta";

export default function PrivacyPolicy() {
  usePageMeta(
    "Privacy Policy | TickReply",
    "This policy describes the data practices of this website, which has no sign-up forms, login, user accounts, or interactive submission forms.",
  );

  return (
    <section className="container py-24 max-w-3xl">
      <span className="eyebrow">Legal</span>
      <h1 className="editorial-h1 mt-3">Privacy Policy</h1>
      <p className="mt-4 text-sm text-muted-foreground">Effective date: 24 November 2026</p>

      <div className="mt-4 card-soft p-5 text-sm text-foreground/80 leading-relaxed border-l-4 border-primary/30">
        <strong>Planned service notice.</strong> TickReply is a product under development and is not yet publicly available.
        This policy describes the data practices of this website only. Before the service launches and before accessing any
        Google user data, this policy will be updated to reflect live data processing.
      </div>

      <div className="prose prose-slate mt-10 space-y-8 text-base text-foreground/80 leading-relaxed max-w-none">
        <section>
          <h2 className="text-lg font-semibold text-foreground mt-0">1. Who we are</h2>
          <p>
            This website, tickreply.com, is operated by TickReply. For any questions or concerns, contact us at{" "}
            <a href="mailto:admin@tickreply.com" className="text-primary hover:underline">admin@tickreply.com</a>.
          </p>
        </section>

        <section>
          <h2 className="text-lg font-semibold text-foreground">2. What we collect</h2>
          <p>
            This website has no sign-up forms, login, user accounts, or interactive submission forms. We do not collect
            personal data through the site itself.
          </p>
          <p>
            If you email us at{" "}
            <a href="mailto:admin@tickreply.com" className="text-primary hover:underline">admin@tickreply.com</a>,
            we receive your email address and the contents of your message. We use that information only to respond to
            your enquiry.
          </p>
        </section>

        <section>
          <h2 className="text-lg font-semibold text-foreground">3. Purpose and legal basis</h2>
          <p>
            We process your email address and message solely to respond to your enquiry, based on your consent (you chose
            to email us). You may withdraw consent at any time by emailing{" "}
            <a href="mailto:admin@tickreply.com" className="text-primary hover:underline">admin@tickreply.com</a>{" "}
            and asking us to delete your correspondence.
          </p>
        </section>

        <section>
          <h2 className="text-lg font-semibold text-foreground">4. Data retention</h2>
          <p>
            We retain email correspondence only as long as needed to handle your enquiry and any reasonable follow-up.
            We will delete it promptly on request.
          </p>
        </section>

        <section>
          <h2 className="text-lg font-semibold text-foreground">5. Your rights</h2>
          <p>
            You can email{" "}
            <a href="mailto:admin@tickreply.com" className="text-primary hover:underline">admin@tickreply.com</a>{" "}
            to ask what personal data we hold about you, to have it corrected or deleted, or to withdraw your consent.
          </p>
        </section>

        <section>
          <h2 className="text-lg font-semibold text-foreground">6. Planned service — Google user data</h2>
          <p>
            When the TickReply service launches, its intended purpose is to read an authorised customer's Google Business
            Profile reviews, generate AI-drafted reply suggestions, and publish a reply to Google only after an authorised
            user explicitly approves it. We will not sell Google user data. Any use of Google user data will comply with
            the Google API Services User Data Policy, including the Limited Use requirements. TickReply is not affiliated
            with or endorsed by Google LLC.
          </p>
          <p>This policy will be updated with full details before any Google user data is accessed.</p>
        </section>

        <section>
          <h2 className="text-lg font-semibold text-foreground">7. Security</h2>
          <p>
            We take reasonable technical and organisational measures to protect personal data against unauthorised access,
            disclosure, alteration, or loss.
          </p>
        </section>

        <section>
          <h2 className="text-lg font-semibold text-foreground">8. Changes to this policy</h2>
          <p>
            We may update this policy at any time. The effective date at the top of this page will reflect the most
            recent update.
          </p>
        </section>

        <section>
          <h2 className="text-lg font-semibold text-foreground">9. Contact and grievance</h2>
          <p>
            Questions or complaints: email{" "}
            <a href="mailto:admin@tickreply.com" className="text-primary hover:underline">admin@tickreply.com</a>.
          </p>
        </section>
      </div>
    </section>
  );
}
