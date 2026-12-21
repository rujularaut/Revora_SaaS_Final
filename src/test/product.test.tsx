import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { ReactElement } from "react";
import { DashboardShell } from "@/components/dashboard/DashboardShell";
import type { ReplyStage, ReviewResponse } from "@/lib/contracts";
import { REPLY_STAGES } from "@/lib/reply-stage";
import AIReplies from "@/pages/user/AIReplies";
import Alerts from "@/pages/user/Alerts";
import Billing from "@/pages/user/Billing";
import Locations from "@/pages/user/Locations";
import Overview from "@/pages/user/Overview";
import Reviews from "@/pages/user/Reviews";
import Settings from "@/pages/user/Settings";
import Support from "@/pages/user/Support";
import { AdminCoupons } from "@/pages/admin/AdminCoupons";
import AdminOverview from "@/pages/admin/AdminOverview";
import AdminPayments from "@/pages/admin/AdminPayments";
import AdminUsers from "@/pages/admin/AdminUsers";
import {
  AdminAIUsage, AdminBusinesses, AdminReports, AdminReviewsMonitor, AdminSettings, AdminSubscriptions, AdminSupport,
} from "@/pages/admin/AdminPages";
import About from "@/pages/marketing/About";
import Contact from "@/pages/marketing/Contact";
import Features from "@/pages/marketing/Features";
import Home from "@/pages/marketing/Home";
import HowItWorks from "@/pages/marketing/HowItWorks";
import WhoItsFor from "@/pages/marketing/WhoItsFor";

const { toast, user } = vi.hoisted(() => ({
  toast: { success: vi.fn(), error: vi.fn(), info: vi.fn(), warning: vi.fn() },
  user: { name: "Asha", email: "a@example.com", country: "India", role: "user" },
}));
vi.mock("sonner", () => ({ toast }));
vi.mock("@/lib/auth", () => ({ useAuth: () => ({ name: "Asha Rao", user, logout: vi.fn(), refreshUser: vi.fn() }) }));

const review = (id: number, changes: Partial<ReviewResponse> = {}): ReviewResponse => ({
  id, reviewer_name: `Reviewer ${id}`, avatar_initials: "R", rating: 1, text: `Text ${id}`, review_date: "4 Mar 2021",
  sentiment: "Negative", ai_draft: "Draft", user_action: "Pending", reply_status: "Waiting", location_id: 1,
  location_name: "Main", business_id: 1, action_status: "WAITING", reply_stage: "WAITING", from_google: false, ...changes,
});
const googleReview = (id: number, changes: Partial<ReviewResponse> = {}) =>
  review(id, { from_google: true, sentiment: null, ai_draft: "", ...changes });
const many = (n: number, make = review) => Array.from({ length: n }, (_, i) => make(i + 1));

let requests: { method: string; path: string; body: unknown }[];

/** Answers by the start of the path; the longest match wins. Unknown paths fail, as they should. */
const serve = (routes: Record<string, unknown>) => {
  vi.stubGlobal("fetch", vi.fn(async (url: string, init: RequestInit = {}) => {
    const path = url.split("/api/v1")[1];
    requests.push({ method: init.method ?? "GET", path, body: init.body ? JSON.parse(String(init.body)) : undefined });
    const key = Object.keys(routes).filter((r) => `${init.method ?? "GET"} ${path}`.startsWith(r.includes(" ") ? r : `GET ${r}`))
      .sort((a, b) => b.length - a.length)[0];
    const answer = key ? routes[key] : { error: 404 };
    const failed = typeof answer === "object" && answer !== null && "error" in answer;
    return new Response(JSON.stringify(failed ? { detail: "Server says no" } : answer), {
      status: failed ? (answer as { error: number }).error : 200,
    });
  }));
};
const FAIL = { error: 500 };

const Where = () => <output data-testid="url">{useLocation().pathname + useLocation().search}</output>;
const show = (page: ReactElement, at = "/") => render(<MemoryRouter initialEntries={[at]}>{page}<Where /></MemoryRouter>);
const text = () => document.body.textContent ?? "";
const card = async (label: string) => (await screen.findByText(label)).closest(".card-soft")!.textContent;
const rows = () => screen.findAllByTestId("review-row");

beforeEach(() => {
  requests = [];
  vi.clearAllMocks();
  vi.stubGlobal("ResizeObserver", class { observe() {} unobserve() {} disconnect() {} });
});
afterEach(() => vi.unstubAllGlobals());

describe("Where a reply is", () => {
  const stages = Object.keys(REPLY_STAGES) as ReplyStage[];

  it("has a different label for every stage, and only one says posted", () => {
    const labels = stages.map((s) => REPLY_STAGES[s].label);
    expect(new Set(labels).size).toBe(stages.length);
    expect(stages.filter((s) => /posted/i.test(REPLY_STAGES[s].label))).toEqual(["PUBLISHED"]);
    expect(stages.filter((s) => REPLY_STAGES[s].tone === "posted")).toEqual(["PUBLISHED"]);
  });

  it.each(stages)("%s is shown in the inbox and in the alerts", async (stage) => {
    serve({ "/reviews": [googleReview(1, { reply_stage: stage })], "/locations": [] });
    show(<Reviews />);
    expect((await rows())[0]).toHaveTextContent(REPLY_STAGES[stage].label);
    document.body.innerHTML = "";
    show(<Alerts />);
    expect(await screen.findByTestId("alert")).toHaveTextContent(REPLY_STAGES[stage].label);
    if (stage !== "PUBLISHED") expect(text()).not.toMatch(/\bposted\b/i);
  });
});

describe("Reviews", () => {
  it("approves without claiming a publication", async () => {
    serve({ "/reviews": [googleReview(1, { ai_draft: "Draft" })], "PUT /reviews/1/action": review(1), "/locations": [] });
    show(<Reviews />);
    fireEvent.click((await rows())[0]);
    const dialog = await screen.findByRole("dialog");
    expect(dialog).not.toHaveTextContent(/WhatsApp|Approve & Post/);
    fireEvent.click(within(dialog).getByRole("button", { name: "Approve reply" }));
    await waitFor(() => expect(toast.success).toHaveBeenCalled());
    expect(requests.find((r) => r.method === "PUT")!.body).toEqual({ action: "YES", reply_text: "Draft" });
    const [message, { description }] = toast.success.mock.calls[0];
    expect(message).toBe("Reply approved and saved in TickReply.");
    expect(description).toMatch(/not available yet/);
  });

  it("sends a changed text as the user's own", async () => {
    serve({ "/reviews": [review(1)], "PUT /reviews/1/action": review(1), "/locations": [] });
    show(<Reviews />);
    fireEvent.click((await rows())[0]);
    fireEvent.change(await screen.findByPlaceholderText("Write a reply..."), { target: { value: "Mine" } });
    fireEvent.click(screen.getByRole("button", { name: "Approve reply" }));
    await waitFor(() => expect(requests.find((r) => r.method === "PUT")?.body).toEqual({ action: "EDIT", reply_text: "Mine" }));
  });

  it("shows no success when the server refuses", async () => {
    serve({ "/reviews": [review(1)], "PUT /reviews/1/action": FAIL, "/locations": [] });
    show(<Reviews />);
    fireEvent.click((await rows())[0]);
    fireEvent.click(await screen.findByRole("button", { name: "Approve reply" }));
    await waitFor(() => expect(toast.error).toHaveBeenCalledWith("Server says no"));
    expect(toast.success).not.toHaveBeenCalled();
    expect(screen.getByRole("dialog")).toBeInTheDocument();
  });

  it("cannot approve an empty reply or decide on one that is at Google", async () => {
    serve({ "/reviews": [googleReview(1), googleReview(2, { reply_stage: "REPLIED_ON_GOOGLE", google_reply_text: "Existing" })], "/locations": [] });
    show(<Reviews />);
    fireEvent.click((await rows())[0]);
    expect(await screen.findByRole("button", { name: "Approve reply" })).toBeDisabled();
    fireEvent.keyDown(screen.getByRole("dialog"), { key: "Escape" });
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    fireEvent.click((await rows())[1]);
    expect(await screen.findByText("Existing")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Approve reply" })).toBeNull();
    expect(screen.queryByLabelText("Select the review of Reviewer 2")).toBeNull();
  });

  it("says when a suggestion is a template", async () => {
    serve({ "/reviews": [review(1, { rating: 3, text: "" })], "POST /reviews/1/regenerate-ai": review(1, { ai_draft: "T", ai_status: "fallback" }), "/locations": [] });
    show(<Reviews />);
    fireEvent.click((await rows())[0]);
    const dialog = await screen.findByRole("dialog");
    expect(dialog).toHaveTextContent("No written comment.");
    fireEvent.click(within(dialog).getByRole("button", { name: /Suggest a reply/ }));
    await waitFor(() => expect(toast.warning).toHaveBeenCalled());
    expect(toast.success).not.toHaveBeenCalled();
    expect(dialog).toHaveTextContent("Standard template (AI was not available)");
  });

  it("offers no AI for a Google review", async () => {
    serve({ "/reviews": [googleReview(1)], "/locations": [] });
    show(<Reviews />);
    fireEvent.click((await rows())[0]);
    const dialog = await screen.findByRole("dialog");
    expect(dialog).toHaveTextContent("AI suggestions are not available for Google reviews");
    expect(within(dialog).queryByRole("button", { name: /Suggest a reply/ })).toBeNull();
  });

  it("does not count Google reviews when paging", async () => {
    serve({ "/reviews": many(20, googleReview), "/locations": [] });
    show(<Reviews />);
    expect(await rows()).toHaveLength(8);
    expect(screen.getByText("Page 1")).toBeInTheDocument();
    expect(text()).not.toMatch(/\b20\b|of 3|\/ 3/);
    fireEvent.click(screen.getByLabelText("Next page"));
    fireEvent.click(screen.getByLabelText("Next page"));
    expect(await rows()).toHaveLength(4);
    expect(screen.getByLabelText("Next page")).toBeDisabled();
  });

  it("counts manual reviews when paging", async () => {
    serve({ "/reviews": many(20), "/locations": [] });
    show(<Reviews />);
    expect(await screen.findByText("Showing 1 to 8 of 20 reviews")).toBeInTheDocument();
  });

  it("starts at page 1 again after a filter", async () => {
    serve({ "/reviews": many(20), "/reviews?stage=SKIPPED": many(9), "/locations": [] });
    show(<Reviews />);
    fireEvent.click(await screen.findByLabelText("Next page"));
    fireEvent.click(screen.getByRole("button", { name: "Skipped" }));
    expect(await screen.findByText("Showing 1 to 8 of 9 reviews")).toBeInTheDocument();
    expect(screen.getByTestId("url")).toHaveTextContent("/?stage=SKIPPED");
  });

  it("tells an error, an empty inbox and an empty search apart", async () => {
    serve({ "/reviews": FAIL, "/locations": [] });
    const { unmount } = show(<Reviews />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Server says no");
    expect(text()).not.toMatch(/No reviews/);
    serve({ "/reviews": [], "/locations": [] });
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText("No reviews yet.")).toBeInTheDocument();
    unmount();
    show(<Reviews />, "/?search=x");
    expect(await screen.findByText("No reviews match your current filters.")).toBeInTheDocument();
    expect(requests.map((r) => r.path)).toContain("/reviews?search=x");
  });

  it("shows a sentiment for manual reviews only", async () => {
    serve({ "/reviews": [review(1), googleReview(2)], "/locations": [] });
    show(<Reviews />);
    const [manual, fromGoogle] = await rows();
    expect(manual).toHaveTextContent("Added manually · Negative");
    expect(fromGoogle).not.toHaveTextContent(/negative|positive|neutral/i);
  });

  it("opens the review of a link and forgets the link", async () => {
    serve({ "/reviews": [review(1), review(2)], "/locations": [] });
    show(<Reviews />, "/?review=2");
    expect(await screen.findByRole("dialog")).toHaveTextContent("Text 2");
    await waitFor(() => expect(screen.getByTestId("url")).toHaveTextContent(/^\/$/));
  });

  it("reports the server's result of a bulk approval", async () => {
    serve({ "/reviews": [googleReview(1)], "POST /reviews/bulk-action": { message: "None", updated: 0 }, "/locations": [] });
    show(<Reviews />);
    fireEvent.click(await screen.findByLabelText("Select all on this page"));
    fireEvent.click(screen.getByRole("button", { name: "Approve replies" }));
    await waitFor(() => expect(toast.warning).toHaveBeenCalledWith("None"));
    expect(toast.success).not.toHaveBeenCalled();
  });
});

describe("Alerts", () => {
  it("has no reminder and no static example", async () => {
    serve({ "/reviews/alerts/negative": [review(1)] });
    show(<Alerts />);
    await screen.findByTestId("alert");
    expect(screen.queryByRole("button", { name: /reminder/i })).toBeNull();
    expect(text()).not.toMatch(/Anita|alert preview/i);
  });

  it("does not say that all is well after an error", async () => {
    serve({ "/reviews/alerts/negative": FAIL });
    show(<Alerts />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Could not load");
    expect(text()).not.toMatch(/No alerts|addressed/);
  });

  it("offers approval only while it is needed", async () => {
    serve({ "/reviews/alerts/negative": [review(1, { reply_stage: "APPROVED" }), googleReview(2), googleReview(3, { reply_stage: "REPLIED_ON_GOOGLE" })] });
    show(<Alerts />);
    const [approved, undrafted, replied] = await screen.findAllByTestId("alert");
    for (const alert of [approved, undrafted, replied]) expect(within(alert).queryByRole("button", { name: /Approve/ })).toBeNull();
    expect(approved).toHaveTextContent("It is not on Google.");
    expect(within(undrafted).getByRole("link", { name: "Write a reply" })).toHaveAttribute("href", "/app/reviews?review=2");
    expect(undrafted).not.toHaveTextContent(/negative/i);
  });
});

describe("Notification bell", () => {
  const shell = () => show(<Routes><Route element={<DashboardShell items={[]} brandSuffix="User" />}><Route path="*" element={null} /></Route></Routes>);
  const bell = () => screen.getByRole("button", { name: /Notifications/ });

  it("shows a dot instead of a number of Google reviews", async () => {
    serve({ "/reviews/alerts/negative": [review(1), googleReview(2), googleReview(3)] });
    shell();
    expect(await screen.findByTestId("bell-dot")).toBeInTheDocument();
    expect(bell()).toHaveTextContent(/^$/);
    fireEvent.click(bell());
    expect(screen.getByRole("dialog")).not.toHaveTextContent(/\d waiting/);
  });

  it("counts manual reviews that wait, and nothing else", async () => {
    serve({ "/reviews/alerts/negative": [review(1), review(2), review(3, { reply_stage: "APPROVED" })] });
    shell();
    await waitFor(() => expect(bell()).toHaveTextContent(/^2$/));
    expect(screen.queryByTestId("bell-dot")).toBeNull();
  });

  it("does not say that all is well after an error", async () => {
    serve({ "/reviews/alerts/negative": FAIL });
    shell();
    fireEvent.click(bell());
    expect(await screen.findByText("Could not load notifications")).toBeInTheDocument();
    expect(text()).not.toMatch(/Nothing needs/);
  });

  it("searches the reviews", () => {
    serve({ "/reviews/alerts/negative": [] });
    shell();
    fireEvent.change(screen.getByLabelText("Search all reviews"), { target: { value: "a & b" } });
    fireEvent.submit(screen.getByRole("search"));
    expect(screen.getByTestId("url")).toHaveTextContent("/app/reviews?search=a%20%26%20b");
  });

  it("is not there for administrators", () => {
    serve({});
    show(<Routes><Route element={<DashboardShell items={[]} brandSuffix="Admin" />}><Route path="*" element={null} /></Route></Routes>);
    expect(screen.queryByRole("button", { name: /Notifications/ })).toBeNull();
    expect(requests).toEqual([]);
  });
});

const adminOverview = {
  total_users: 1234, payments_live: true, paid_users: 3, trial_users: 4, ended_users: 5, total_businesses: 6, total_locations: 7,
  reviews_per_month: null, replies_per_month: 0, revenue_total_inr: 150000.5, revenue_30_days_inr: 0, recent_signups: [],
};
const testMode = { ...adminOverview, payments_live: false, paid_users: null, revenue_total_inr: null, revenue_30_days_inr: null };

describe("Admin", () => {
  it("shows the server's figures and never a profit", async () => {
    serve({ "/admin/overview": adminOverview });
    show(<AdminOverview />);
    expect(await card("Paid users")).toMatch(/^Paid users3/);
    expect(await card("Revenue, total")).toMatch(/^Revenue, total₹1,50,000.5/);
    expect(await card("Revenue, 30 days")).toMatch(/^Revenue, 30 days₹0/);
    expect(await card("Net profit")).toBe("Net profit—Not available");
  });

  it.each([["overview", <AdminOverview key="o" />], ["payments", <AdminPayments key="p" />], ["subscriptions", <AdminSubscriptions key="s" />]])(
    "%s has no money figures outside live mode", async (_, page) => {
      serve({ "/admin/overview": testMode, "/admin/payments": [] });
      show(page);
      await screen.findAllByText(/not in live mode/);
      expect(text()).not.toMatch(/₹/);
    });

  it("lists payments as they are", async () => {
    const payment = { id: 1, invoice_number: "INV-1", customer: "C", business: null, plan_name: "Growth", billing_cycle: "monthly", currency: "INR", amount: 10, coupon: null, method: null, created_at: "2026-01-02", paid_at: null };
    serve({ "/admin/overview": adminOverview, "/admin/payments": [payment, { ...payment, id: 2, invoice_number: "INV-2", status: "Unverified" }].map((p) => ({ status: "Failed", ...p })) });
    show(<AdminPayments />);
    expect((await screen.findByText("INV-1")).closest("tr")).toHaveTextContent("Failed");
    expect(screen.getByText("INV-2").closest("tr")).toHaveTextContent("Unverified");
  });

  it("shows no names or texts of customers' reviews", async () => {
    serve({ "/admin/reviews": [{ id: 1, location: "Main", source: "Google", rating: 2, replyStage: "WAITING", date: "4 Mar 2021" }] });
    show(<AdminReviewsMonitor />);
    expect((await screen.findByText("Main")).closest("tr")).toHaveTextContent("Main" + "Google" + "2★");
    expect(screen.queryByText("Author")).toBeNull();
  });

  it("asks for the state it wants when suspending", async () => {
    const person = { id: "7", name: "P", email: "p@example.com", role: "user", business_name: null, business_category: null, locations_count: 0, plan: "Starter", payment_status: "Trial", connected: false, country: "India", created_at: "2026-01-02" };
    serve({ "/admin/users": [{ ...person, status: "Active" }], "PUT /admin/users": {} });
    show(<AdminUsers />);
    fireEvent.click(await screen.findByRole("button", { name: "Suspend" }));
    await waitFor(() => expect(requests.find((r) => r.method === "PUT")?.path).toBe("/admin/users/7/status?active=false"));
  });

  it("lists support tickets", async () => {
    serve({ "/admin/support-tickets": [{ id: 9, subject: "Help", category: "c", description: "d", priority: "Normal", status: "Open", user_email: "u@example.com", created_at: "2026-01-02" }] });
    show(<AdminSupport />);
    expect(await screen.findByText("Help")).toBeInTheDocument();
  });

  it.each([["AI usage", <AdminAIUsage key="a" />], ["reports", <AdminReports key="r" />], ["settings", <AdminSettings key="s" />]])(
    "%s says that it is not available", (_, page) => {
      show(page);
      expect(screen.getByText("Not available yet")).toBeInTheDocument();
      expect(text()).not.toMatch(/\d/);
      expect(screen.queryByRole("button")).toBeNull();
    });

  it.each([
    ["overview", <AdminOverview key="1" />], ["users", <AdminUsers key="2" />], ["businesses", <AdminBusinesses key="3" />],
    ["reviews", <AdminReviewsMonitor key="4" />], ["coupons", <AdminCoupons key="5" />], ["support", <AdminSupport key="6" />],
  ])("%s shows an error as an error", async (_, page) => {
    serve({ "/admin": FAIL });
    show(page);
    expect(await screen.findByRole("alert")).toHaveTextContent("Could not load");
    expect(text()).not.toMatch(/\bNo |\b0\b/);
  });
});

describe("Other pages", () => {
  it.each([["overview", <Overview key="1" />], ["locations", <Locations key="2" />], ["support", <Support key="3" />], ["billing", <Billing key="4" />]])(
    "%s shows an error as an error", async (_, page) => {
      serve({ "/": FAIL });
      show(page);
      expect((await screen.findAllByText("Could not load")).length).toBeGreaterThan(0);
      expect(text()).not.toMatch(/haven't submitted|No business locations|No previous invoices/);
    });

  it("AI preview runs only on request and names a template", async () => {
    serve({ "/settings/ai": {}, "POST /settings/ai/preview": { generated_draft: "Hi", ai_status: "fallback" } });
    show(<AIReplies />);
    const button = await screen.findByRole("button", { name: "Write a preview" });
    await waitFor(() => expect(button).toBeEnabled());
    expect(requests.filter((r) => r.method === "POST")).toEqual([]);
    fireEvent.click(button);
    expect(await screen.findByText("Standard template")).toBeInTheDocument();
  });

  it("AI preview shows an error instead of a made-up draft", async () => {
    serve({ "/settings/ai": {}, "POST /settings/ai/preview": FAIL });
    show(<AIReplies />);
    const button = await screen.findByRole("button", { name: "Write a preview" });
    await waitFor(() => expect(button).toBeEnabled());
    fireEvent.click(button);
    expect(await screen.findByRole("alert")).toHaveTextContent("Server says no");
    expect(text()).not.toMatch(/delighted/);
  });

  it("does not export an incomplete file", async () => {
    serve({ "/reviews": FAIL, "/locations": [] });
    show(<Settings />);
    fireEvent.click(screen.getByRole("button", { name: /export|data/i }));
    fireEvent.click(await screen.findByRole("button", { name: /download/i }));
    await waitFor(() => expect(toast.error).toHaveBeenCalled());
    expect(toast.success).not.toHaveBeenCalled();
  });
});

describe("Marketing", () => {
  const pages: [string, ReactElement][] = [
    ["Home", <Home key="1" />], ["About", <About key="2" />], ["Features", <Features key="3" />],
    ["HowItWorks", <HowItWorks key="4" />], ["WhoItsFor", <WhoItsFor key="5" />], ["Contact", <Contact key="6" />],
  ];

  it.each(pages)("%s makes no claim without evidence", (_, page) => {
    const { container } = show(page);
    const claims = /4\.7|4\.1|4\.82|1\.2M|8,400|1,180|loved by|most users|seconds|in minutes|few hours|genius|saved our|auto-posted|post(s|ed)? (responses )?automatically|two-way|hipaa|unlimited|no limits|guarantee|499|cancel anytime|98xxx/i;
    expect(container.textContent).not.toMatch(claims);
    expect(container.querySelector("blockquote")).toBeNull();
  });

  it("labels the example and says that publishing is not available", () => {
    show(<Home />);
    expect(screen.getByText(/made-up reviews, not real customers/)).toBeInTheDocument();
    expect(text()).toContain("Publishing from TickReply is not available yet.");
    expect(screen.queryByRole("button")).toBeNull();
  });
});
