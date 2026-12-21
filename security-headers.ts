/**
 * Security headers of the website. The API sends its own: backend/app/core/http_security.py.
 *
 * `npm run build` uses them twice:
 * - as a <meta> tag in index.html, which works on every host, but cannot express
 *   frame-ancestors, HSTS and the headers other than the Content-Security-Policy;
 * - as dist/_headers, which Cloudflare Pages and Netlify apply by themselves. Any other host has
 *   to be configured with the same lines. GitHub Pages cannot send headers at all.
 */
import type { Plugin } from "vite";

/** The files of Razorpay Checkout. It opens in a frame, and falls back to submitting a form. */
const RAZORPAY = {
  script: "https://checkout.razorpay.com https://cdn.razorpay.com",
  frame: "https://api.razorpay.com https://checkout.razorpay.com",
  connect: "https://api.razorpay.com https://lumberjack.razorpay.com https://lumberjack-cx.razorpay.com",
};

export function contentSecurityPolicy(apiBaseUrl: string): string {
  const api = new URL(apiBaseUrl, "https://same-origin.invalid").origin;
  return [
    "default-src 'none'",
    `script-src 'self' ${RAZORPAY.script}`,
    // The component libraries insert <style> elements, so inline styles cannot be refused.
    "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com",
    "font-src 'self' https://fonts.gstatic.com",
    "img-src 'self' data: blob: https://cdn.razorpay.com",
    `connect-src 'self' ${api === "https://same-origin.invalid" ? "" : `${api} `}${RAZORPAY.connect}`,
    `frame-src ${RAZORPAY.frame}`,
    "form-action 'self' https://api.razorpay.com",
    "base-uri 'none'",
    "object-src 'none'",
  ].join("; ");
}

export function securityHeaders(apiBaseUrl: string): Record<string, string> {
  return {
    "Content-Security-Policy": `${contentSecurityPolicy(apiBaseUrl)}; frame-ancestors 'none'`,
    // Browsers ignore it over http. Without includeSubDomains: other subdomains are not ours to decide here.
    "Strict-Transport-Security": "max-age=31536000",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy":
      'camera=(), geolocation=(), microphone=(), usb=(), payment=(self "https://api.razorpay.com" "https://checkout.razorpay.com")',
  };
}

/** Not used by `npm run dev`, whose live reload needs inline scripts. */
export function securityHeadersPlugin(apiBaseUrl: string): Plugin {
  return {
    name: "security-headers",
    apply: "build",
    transformIndexHtml: () => [
      {
        tag: "meta",
        attrs: { "http-equiv": "Content-Security-Policy", content: contentSecurityPolicy(apiBaseUrl) },
        injectTo: "head-prepend",
      },
    ],
    generateBundle() {
      const lines = Object.entries(securityHeaders(apiBaseUrl)).map(([name, value]) => `  ${name}: ${value}`);
      this.emitFile({ type: "asset", fileName: "_headers", source: `/*\n${lines.join("\n")}\n` });
    },
  };
}
