import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import AdminAuditLog from "@/pages/admin/AdminAuditLog";
import type { AuditEntry } from "@/lib/contracts";
import { contentSecurityPolicy, securityHeaders } from "../../security-headers";

afterEach(() => vi.unstubAllGlobals());

const directives = (policy: string) =>
  Object.fromEntries(policy.split("; ").map((d) => [d.split(" ")[0], d.split(" ").slice(1)]));

describe("security headers", () => {
  const headers = securityHeaders("https://api.shop.test/api/v1");
  const policy = directives(headers["Content-Security-Policy"]);

  it("runs only our own scripts and those of the payment page", () => {
    expect(policy["default-src"]).toEqual(["'none'"]);
    expect(policy["script-src"]).toEqual(["'self'", "https://checkout.razorpay.com", "https://cdn.razorpay.com"]);
    expect(policy["frame-ancestors"]).toEqual(["'none'"]);
    expect(policy["base-uri"]).toEqual(["'none'"]);
  });

  it("allows no wildcard, no eval and no plain http", () => {
    for (const [name, sources] of Object.entries(policy)) {
      for (const source of sources) {
        expect(source).not.toMatch(/\*|unsafe-eval|^http:|^https:$/);
        if (source === "'unsafe-inline'") expect(name).toBe("style-src");
      }
    }
  });

  it("connects to the configured API only", () => {
    expect(policy["connect-src"].slice(0, 2)).toEqual(["'self'", "https://api.shop.test"]);
    expect(directives(contentSecurityPolicy("/api/v1"))["connect-src"].join(" ")).not.toContain("invalid");
  });

  it("sends the other headers", () => {
    expect(headers["Strict-Transport-Security"]).toBe("max-age=31536000");
    expect(headers["X-Content-Type-Options"]).toBe("nosniff");
    expect(headers["X-Frame-Options"]).toBe("DENY");
    expect(headers["Referrer-Policy"]).toBe("strict-origin-when-cross-origin");
    expect(headers["Permissions-Policy"]).toContain("camera=()");
  });
});

describe("AdminAuditLog", () => {
  const entry = (id: number, changes: Partial<AuditEntry> = {}): AuditEntry => ({
    id, occurred_at: "2026-12-21T10:00:00Z", actor_id: 1, actor_email: "admin@example.com", action: "user.suspend",
    target_type: "user", target_id: "7", outcome: "success", ...changes,
  });
  const serve = (pages: Record<string, AuditEntry[]>) =>
    vi.stubGlobal("fetch", vi.fn(async (url: string) => new Response(JSON.stringify(pages[url.split("audit-log")[1]] ?? []))));

  it("shows who did what, and no way to change it", async () => {
    serve({ "?limit=100": [entry(2), entry(1, { actor_id: null, actor_email: null, action: "admin.login", outcome: "refused" })] });
    const { container } = render(<AdminAuditLog />);
    expect(await screen.findByText("User suspended")).toBeInTheDocument();
    expect(screen.getByText("admin@example.com")).toBeInTheDocument();
    expect(screen.getByText("Not signed in")).toBeInTheDocument();
    expect(screen.getByText("Refused")).toBeInTheDocument();
    expect(container.querySelector("button, input, form")).toBeNull();
  });

  it("loads older entries", async () => {
    serve({ "?limit=100": Array.from({ length: 100 }, (_, i) => entry(200 - i)), "?limit=100&before=101": [entry(100, { action: "coupon.delete" })] });
    render(<AdminAuditLog />);
    fireEvent.click(await screen.findByText("Show older entries"));
    expect(await screen.findByText("Coupon deleted")).toBeInTheDocument();
    expect(screen.queryByText("Show older entries")).toBeNull();
  });
});
