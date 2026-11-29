export default function Terms() {
  return (
    <section className="container py-24 max-w-3xl">
      <span className="eyebrow">Legal</span>
      <h1 className="editorial-h1 mt-3">Terms of Use</h1>
      <p className="mt-4 text-sm text-muted-foreground">Effective date: 24 November 2026</p>

      <div className="mt-4 card-soft p-5 text-sm text-foreground/80 leading-relaxed border-l-4 border-primary/30">
        <strong>Product status.</strong> TickReply is a product under development. No service is currently offered or
        available. Nothing on this website constitutes an offer, invitation to subscribe, or promise of future availability.
      </div>

      <div className="prose prose-slate mt-10 space-y-8 text-base text-foreground/80 leading-relaxed max-w-none">
        <section>
          <h2 className="text-lg font-semibold text-foreground mt-0">1. About this site</h2>
          <p>
            This website (tickreply.com) is operated by TickReply. By visiting this website, you agree to these terms.
          </p>
        </section>

        <section>
          <h2 className="text-lg font-semibold text-foreground">2. Permitted use</h2>
          <p>You may visit this website for informational purposes only. You may not:</p>
          <ul className="list-disc pl-5 space-y-1">
            <li>Copy or reproduce content for commercial purposes without our written permission.</li>
            <li>Attempt to disrupt or interfere with the website or its infrastructure.</li>
            <li>Use automated means to scrape or extract content at scale.</li>
            <li>Represent our content as your own.</li>
          </ul>
        </section>

        <section>
          <h2 className="text-lg font-semibold text-foreground">3. Intellectual property</h2>
          <p>
            All content on this website, including text, graphics, and design, is owned by or licensed to TickReply.
            No licence to use the content is granted except as permitted under these terms.
          </p>
        </section>

        <section>
          <h2 className="text-lg font-semibold text-foreground">4. No warranty</h2>
          <p>
            This website and all content are provided "as is" without any warranty of any kind, express or implied,
            including but not limited to warranties of merchantability, fitness for a particular purpose, or
            non-infringement. We do not warrant that the website will be continuously available, accurate, or error-free.
          </p>
        </section>

        <section>
          <h2 className="text-lg font-semibold text-foreground">5. Limitation of liability</h2>
          <p>
            To the fullest extent permitted by applicable law, TickReply shall not be liable for any direct, indirect,
            incidental, special, or consequential loss or damage of any kind arising from your use of or inability to
            use this website.
          </p>
        </section>

        <section>
          <h2 className="text-lg font-semibold text-foreground">6. Third-party links</h2>
          <p>
            This website may contain links to third-party websites for your convenience. We are not responsible for
            the content, accuracy, or privacy practices of those websites.
          </p>
        </section>

        <section>
          <h2 className="text-lg font-semibold text-foreground">7. Governing law</h2>
          <p>
            These terms are governed by the laws of India. Any disputes shall be subject to the exclusive jurisdiction
            of the courts of India.
          </p>
        </section>

        <section>
          <h2 className="text-lg font-semibold text-foreground">8. Changes</h2>
          <p>
            We may update these terms at any time. The effective date at the top of this page will reflect the most
            recent update. Continued use of this website after any update constitutes your acceptance of the revised terms.
          </p>
        </section>

        <section>
          <h2 className="text-lg font-semibold text-foreground">9. Contact</h2>
          <p>
            For any questions about these terms:{" "}
            <a href="mailto:admin@tickreply.com" className="text-primary hover:underline">admin@tickreply.com</a>
          </p>
        </section>
      </div>
    </section>
  );
}
