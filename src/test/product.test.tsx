import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { ReactElement } from "react";
import { DashboardShell } from "@/components/dashboard/DashboardShell";
import { ALERT_DELIVERY } from "@/lib/alert-delivery";
import type { AlertDelivery, ReplyStage, ReviewResponse } from "@/lib/contracts";
import { REPLY_STAGES } from "@/lib/reply-stage";
import AIReplies from "@/pages/user/AIReplies";
import Alerts from "@/pages/user/Alerts";
import Billing from "@/pages/user/Billing";
import BusinessLocations from "@/components/locations/BusinessLocations";
import Overview from "@/pages/user/Overview";
import Reviews from "@/pages/user/Reviews";
import Settings from "@/pages/user/Settings";
import Support from "@/pages/user/Support";
import WhatsAppSettings from "@/pages/user/WhatsAppSettings";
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
  review(id, { from_google: true, sentiment: null, ai_draft: "", ai_suggestions_available: false, ...changes });
const many = (n: number, make = review) => Array.from({ length: n }, (_, i) => make(i + 1));
/** One page of the inbox. As the server does, it has no total if a Google review is among them. */
const inbox = (items: ReviewResponse[], total = items.length, page = 1) => ({
  items, page, page_size: 8, has_next: page * 8 < total, total: items.some((r) => r.from_google) ? null : total,
});

let requests: { method: string; path: string; body: unknown }[];

/** Answers by the start of the path; the longest match wins. Unknown paths fail, as they should. */
const serve = (routes: Record<string, unknown>) => {
  const allRoutes = {
    "/google/status": {
      configured: true,
      status: "not_connected",
      verified: false,
      testing_mode: false,
      review_sync_available: false,
      links: [],
    },
    ...routes,
  };
  vi.stubGlobal("fetch", vi.fn(async (url: string, init: RequestInit = {}) => {
    const path = url.split("/api/v1")[1];
    requests.push({ method: init.method ?? "GET", path, body: init.body ? JSON.parse(String(init.body)) : undefined });
    const key = Object.keys(allRoutes).filter((r) => `${init.method ?? "GET"} ${path}`.startsWith(r.includes(" ") ? r : `GET ${r}`))
      .sort((a, b) => b.length - a.length)[0];
    const answer = key ? allRoutes[key] : { error: 404 };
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
    const one = [googleReview(1, { reply_stage: stage })];
    serve({ "/reviews": inbox(one), "/reviews/alerts/negative": inbox(one), "/locations": [] });
    show(<Reviews />);
    expect((await rows())[0]).toHaveTextContent(REPLY_STAGES[stage].label);
    document.body.innerHTML = "";
    show(<Alerts />);
    expect(await screen.findByTestId("alert")).toHaveTextContent(REPLY_STAGES[stage].label);
    if (stage !== "PUBLISHED") expect(text()).not.toMatch(/\bposted\b/i);
  });
});

describe("Reviews", () => {
  it("syncs selected eligible Google locations and reloads the review list", async () => {
    serve({
      "/reviews": inbox([]),
      "/locations": [],
      "/google/status": {
        configured: true,
        status: "connected",
        verified: true,
        testing_mode: false,
        review_sync_available: true,
        links: [{
          location_id: 7,
          location_name: "Main",
          google_location: "locations/1",
          google_title: "Main profile",
          in_plan: true,
          review_sync_available: true,
          reviews_sync_state: "never",
          reviews_synced_at: null,
        }, {
          location_id: 8,
          location_name: "Paused",
          google_location: "locations/2",
          google_title: "Paused profile",
          in_plan: false,
          review_sync_available: false,
          reviews_sync_state: "never",
          reviews_synced_at: null,
        }],
      },
      "POST /google/links/7/sync-reviews": {
        location_id: 7,
        started_at: "2026-12-22T00:00:00Z",
        finished_at: "2026-12-22T00:00:01Z",
        total: 3,
        created: 2,
        updated: 1,
        unchanged: 0,
        skipped: 0,
        skipped_reason: null,
        not_returned: 0,
        not_imported: 0,
      },
    });
    show(<Reviews />);

    expect(await screen.findByRole("checkbox", { name: "Sync Google reviews for Main" })).toBeChecked();
    expect(screen.getByRole("checkbox", { name: "Sync Google reviews for Paused" })).toBeDisabled();
    expect(screen.getByText("This location is paused by your plan and cannot be synced.")).toBeInTheDocument();
    const initialReads = requests.filter((request) => request.path.startsWith("/reviews?")).length;
    fireEvent.click(await screen.findByRole("button", { name: "Sync Google reviews" }));
    expect(await screen.findByText("2 imported · 1 updated · 0 skipped")).toBeInTheDocument();
    await waitFor(() => {
      expect(requests.filter((request) => request.path.startsWith("/reviews?")).length).toBeGreaterThan(initialReads);
    });
    expect(requests).toContainEqual(expect.objectContaining({
      method: "POST",
      path: "/google/links/7/sync-reviews",
    }));
  });

  it("approves without claiming a publication", async () => {
    serve({ "/reviews": inbox([googleReview(1, { ai_draft: "Draft" })]), "PUT /reviews/1/action": review(1), "/locations": [] });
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
    serve({ "/reviews": inbox([review(1)]), "PUT /reviews/1/action": review(1), "/locations": [] });
    show(<Reviews />);
    fireEvent.click((await rows())[0]);
    fireEvent.change(await screen.findByPlaceholderText("Write a reply..."), { target: { value: "Mine" } });
    fireEvent.click(screen.getByRole("button", { name: "Approve reply" }));
    await waitFor(() => expect(requests.find((r) => r.method === "PUT")?.body).toEqual({ action: "EDIT", reply_text: "Mine" }));
  });

  it.each([["a", 1], ["é", 2], ["न", 3], ["🙏", 4]])("limits the bytes of a reply, not its characters: %s", async (letter, size) => {
    serve({ "/reviews": inbox([review(1)]), "PUT /reviews/1/action": review(1), "/locations": [] });
    show(<Reviews />);
    fireEvent.click((await rows())[0]);
    const editor = await screen.findByPlaceholderText("Write a reply...");
    const approve = screen.getByRole("button", { name: "Approve reply" });
    const exact = letter.repeat(Math.floor(4096 / size)) + "a".repeat(4096 % size);

    fireEvent.change(editor, { target: { value: `${exact}a` } });
    expect(editor).toHaveValue(`${exact}a`); // Nothing is cut off
    expect(approve).toBeDisabled();
    expect(screen.getByRole("alert")).toHaveTextContent("4,097 of 4,096 bytes");
    expect(screen.getByRole("button", { name: "Skip" })).toBeEnabled();

    fireEvent.change(editor, { target: { value: ` ${exact}\n` } }); // Sent without the spaces around it
    expect(screen.queryByRole("alert")).toBeNull();
    fireEvent.click(approve);
    await waitFor(() => expect(requests.find((r) => r.method === "PUT")?.body).toEqual({ action: "EDIT", reply_text: exact }));
  });

  it("shows no success when the server refuses", async () => {
    serve({ "/reviews": inbox([review(1)]), "PUT /reviews/1/action": FAIL, "/locations": [] });
    show(<Reviews />);
    fireEvent.click((await rows())[0]);
    fireEvent.click(await screen.findByRole("button", { name: "Approve reply" }));
    await waitFor(() => expect(toast.error).toHaveBeenCalledWith("Server says no"));
    expect(toast.success).not.toHaveBeenCalled();
    expect(screen.getByRole("dialog")).toBeInTheDocument();
  });

  it("cannot approve an empty reply or decide on one that is at Google", async () => {
    serve({ "/reviews": inbox([googleReview(1), googleReview(2, { reply_stage: "REPLIED_ON_GOOGLE", google_reply_text: "Existing" })]), "/locations": [] });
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

  it("shows who wrote the draft", async () => {
    serve({ "/reviews": inbox([review(1, { ai_draft: "Hello", ai_status: "generated", ai_engine: "gemini", ai_model: "m-1", ai_generated_at: "2026-12-21T10:00:00Z" })]), "/locations": [] });
    show(<Reviews />);
    fireEvent.click((await rows())[0]);
    const dialog = await screen.findByRole("dialog");
    expect(dialog).toHaveTextContent("AI draft by Gemini");
    expect(dialog).toHaveTextContent("with m-1");
    expect(within(dialog).queryByRole("alert")).toBeNull();
    expect(screen.getByPlaceholderText("Write a reply...")).toHaveValue("Hello");
  });

  it("shows a failed draft and tries again", async () => {
    const failed = review(1, { ai_draft: "", ai_status: "failed" });
    serve({ "/reviews": inbox([failed]), "POST /reviews/1/regenerate-ai": { error: 503 }, "/locations": [] });
    show(<Reviews />);
    expect((await rows())[0]).toHaveTextContent("AI could not write a reply");
    fireEvent.click((await rows())[0]);
    expect(await screen.findByRole("alert")).toHaveTextContent("AI could not write a reply");
    expect(screen.getByRole("button", { name: "Approve reply" })).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: "Try again with AI" }));
    await waitFor(() => expect(toast.error).toHaveBeenCalledWith("Server says no"));
    expect(screen.getByRole("alert")).toBeInTheDocument();

    serve({ "/reviews": inbox([failed]), "POST /reviews/1/regenerate-ai": review(1, { ai_draft: "Now", ai_status: "generated", ai_engine: "gemini" }), "/locations": [] });
    const again = await screen.findByRole("button", { name: "Try again with AI" });
    fireEvent.click(again);
    fireEvent.click(again); // Ignored while the first one runs
    await waitFor(() => expect(screen.getByPlaceholderText("Write a reply...")).toHaveValue("Now"));
    expect(screen.queryByRole("alert")).toBeNull();
    expect(requests.filter((r) => r.path.endsWith("/regenerate-ai"))).toHaveLength(2);
  });

  it("says when a stored suggestion is a template", async () => {
    serve({ "/reviews": inbox([review(1, { rating: 3, text: "", ai_draft: "T", ai_status: "fallback" })]), "/locations": [] });
    show(<Reviews />);
    fireEvent.click((await rows())[0]);
    const dialog = await screen.findByRole("dialog");
    expect(dialog).toHaveTextContent("No written comment.");
    expect(dialog).toHaveTextContent("Standard template (AI was not available)");
    expect(dialog).not.toHaveTextContent("AI draft by");
  });

  it("offers no AI for a Google review", async () => {
    serve({ "/reviews": inbox([googleReview(1)]), "/locations": [] });
    show(<Reviews />);
    fireEvent.click((await rows())[0]);
    const dialog = await screen.findByRole("dialog");
    expect(dialog).toHaveTextContent("AI suggestions are not available for Google reviews");
    expect(within(dialog).queryByRole("button", { name: /Suggest a reply/ })).toBeNull();
  });

  it("generates, edits, and approves a pilot Google draft without publishing it", async () => {
    const pilotReview = googleReview(1, { ai_suggestions_available: true });
    const generated = googleReview(1, {
      ai_suggestions_available: true,
      ai_draft: "Thank you for your feedback.",
      ai_status: "generated",
      ai_engine: "gemini",
      ai_model: "gemini-test",
    });
    serve({
      "/reviews": inbox([pilotReview]),
      "POST /reviews/1/regenerate-ai": generated,
      "PUT /reviews/1/action": generated,
      "/locations": [],
    });
    show(<Reviews />);
    fireEvent.click((await rows())[0]);
    const dialog = await screen.findByRole("dialog");
    fireEvent.click(await within(dialog).findByRole("button", { name: "Generate AI draft" }));
    const editor = await within(dialog).findByPlaceholderText("Write a reply...");
    await waitFor(() => expect(editor).toHaveValue("Thank you for your feedback."));
    expect(within(dialog).getByRole("button", { name: "Regenerate AI draft" })).toBeInTheDocument();

    fireEvent.change(editor, { target: { value: "Edited by the owner." } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Approve reply" }));
    await waitFor(() => expect(requests).toContainEqual(expect.objectContaining({
      method: "PUT",
      path: "/reviews/1/action",
      body: { action: "EDIT", reply_text: "Edited by the owner." },
    })));
    expect(requests.some((request) => request.path.includes("/publish"))).toBe(false);
    const [message, { description }] = toast.success.mock.calls[1];
    expect(message).toBe("Reply approved and saved in TickReply.");
    expect(description).toMatch(/not available yet/);
  });

  it("lets the owner reject a pilot Google draft in the dashboard", async () => {
    const pilotReview = googleReview(1, {
      ai_suggestions_available: true,
      ai_draft: "A generated response.",
      ai_status: "generated",
      ai_engine: "gemini",
    });
    serve({
      "/reviews": inbox([pilotReview]),
      "PUT /reviews/1/action": pilotReview,
      "/locations": [],
    });
    show(<Reviews />);
    fireEvent.click((await rows())[0]);
    const dialog = await screen.findByRole("dialog");
    fireEvent.click(within(dialog).getByRole("button", { name: "Reject draft" }));
    await waitFor(() => expect(requests).toContainEqual(expect.objectContaining({
      method: "PUT",
      path: "/reviews/1/action",
      body: { action: "SKIP" },
    })));
    expect(toast.info).toHaveBeenCalledWith("AI draft rejected.");
  });

  it("does not count Google reviews when paging", async () => {
    serve({ "/reviews": inbox(many(8, googleReview), 20), "/reviews?page=2": inbox(many(8, googleReview), 20, 2), "/reviews?page=3": inbox(many(4, googleReview), 20, 3), "/locations": [] });
    show(<Reviews />);
    expect(await rows()).toHaveLength(8);
    expect(screen.getByText("Page 1")).toBeInTheDocument();
    expect(text()).not.toMatch(/\b20\b|of 3|\/ 3/);
    fireEvent.click(screen.getByLabelText("Next page"));
    await screen.findByText("Page 2");
    fireEvent.click(screen.getByLabelText("Next page"));
    await screen.findByText("Page 3");
    expect(await rows()).toHaveLength(4);
    expect(screen.getByLabelText("Next page")).toBeDisabled();
    expect(requests.map((r) => r.path)).toEqual(expect.arrayContaining(["/reviews?page_size=8", "/reviews?page=2&page_size=8", "/reviews?page=3&page_size=8"]));
  });

  it("counts manual reviews when paging", async () => {
    serve({ "/reviews": inbox(many(8), 20), "/locations": [] });
    show(<Reviews />);
    expect(await screen.findByText("Showing 1 to 8 of 20 reviews")).toBeInTheDocument();
  });

  it("starts at page 1 again after a filter", async () => {
    serve({ "/reviews": inbox(many(8), 20), "/reviews?stage=SKIPPED": inbox(many(8), 9), "/locations": [] });
    show(<Reviews />, "/?page=2");
    fireEvent.click(await screen.findByRole("button", { name: "Skipped" }));
    expect(await screen.findByText("Showing 1 to 8 of 9 reviews")).toBeInTheDocument();
    expect(screen.getByTestId("url")).toHaveTextContent("/?stage=SKIPPED");
  });

  it("leaves the filtering to the server", async () => {
    serve({ "/reviews": inbox(many(1)), "/locations": [{ id: 4, name: "Main", city: "Pune" }] });
    show(<Reviews />);
    await screen.findByText("Main (Pune)");
    for (const [label, value] of [["Rating", "2"], ["Source", "manual"], ["Location", "4"]]) {
      fireEvent.change(screen.getByLabelText(label), { target: { value } });
    }
    await waitFor(() => expect(requests.map((r) => r.path)).toContain("/reviews?location_id=4&rating=2&source=manual&page_size=8"));
  });

  it("resets all active inbox filters from a non-empty result", async () => {
    serve({ "/reviews": inbox([review(1)]), "/locations": [] });
    show(<Reviews />, "/?stage=SKIPPED&location_id=4&rating=2&source=manual&sentiment=Negative");
    await rows();
    fireEvent.click(screen.getByRole("button", { name: "Reset filters" }));
    await waitFor(() => expect(screen.getByTestId("url")).toHaveTextContent(/^\/$/));
  });

  it("goes back to the first page if this one no longer exists", async () => {
    serve({ "/reviews": inbox(many(2)), "/reviews?page=5": inbox([], 2, 5), "/locations": [] });
    show(<Reviews />, "/?page=5");
    expect(await rows()).toHaveLength(2);
    expect(screen.getByTestId("url")).toHaveTextContent(/^\/$/);
  });

  it("tells an error, an empty inbox and an empty search apart", async () => {
    serve({ "/reviews": FAIL, "/locations": [] });
    const { unmount } = show(<Reviews />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Server says no");
    expect(text()).not.toMatch(/No reviews/);
    serve({ "/reviews": inbox([]), "/locations": [] });
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText("No reviews yet.")).toBeInTheDocument();
    unmount();
    show(<Reviews />, "/?search=x");
    expect(await screen.findByText("No reviews match your current filters.")).toBeInTheDocument();
    expect(requests.map((r) => r.path)).toContain("/reviews?search=x&page_size=8");
  });

  it("shows a sentiment for manual reviews only", async () => {
    serve({ "/reviews": inbox([review(1), googleReview(2)]), "/locations": [] });
    show(<Reviews />);
    const [manual, fromGoogle] = await rows();
    expect(manual).toHaveTextContent("Added manually · Negative");
    expect(fromGoogle).not.toHaveTextContent(/negative|positive|neutral/i);
  });

  it("opens the review of a link and forgets the link", async () => {
    // It is not on the page of the inbox that is shown.
    serve({ "/reviews": inbox([review(1)]), "/reviews/2": review(2), "/locations": [] });
    show(<Reviews />, "/?review=2");
    expect(await screen.findByRole("dialog")).toHaveTextContent("Text 2");
    await waitFor(() => expect(screen.getByTestId("url")).toHaveTextContent(/^\/$/));
  });

  it("reports the server's result of a bulk approval", async () => {
    serve({ "/reviews": inbox([googleReview(1)]), "POST /reviews/bulk-action": { message: "None", updated: 0 }, "/locations": [] });
    show(<Reviews />);
    fireEvent.click(await screen.findByLabelText("Select all on this page"));
    fireEvent.click(screen.getByRole("button", { name: "Approve replies" }));
    await waitFor(() => expect(toast.warning).toHaveBeenCalledWith("None"));
    expect(toast.success).not.toHaveBeenCalled();
  });
});

describe("Manual reviews", () => {
  const LOCATIONS = [{ id: 4, name: "Main", city: "Pune" }, { id: 5, name: "Paused", city: "Pune", in_plan: false }];
  const set = (label: RegExp, value: string) => fireEvent.change(screen.getByLabelText(label), { target: { value } });
  const openForm = async () => {
    show(<Reviews />);
    const button = await screen.findByRole("button", { name: "Add a review" });
    await waitFor(() => expect(button).toBeEnabled());
    fireEvent.click(button);
    return screen.findByRole("dialog");
  };
  const fillIn = () => {
    set(/Customer name/, "Asha");
    fireEvent.click(screen.getByLabelText("4 stars"));
    set(/What the customer said/, " Nice ");
    set(/^Date/, "2024-02-03");
    set(/How you received it/, "phone");
    fireEvent.click(screen.getByRole("checkbox"));
  };
  const submit = () => fireEvent.submit(screen.getByLabelText(/Customer name/).closest("form")!);
  const posts = () => requests.filter((r) => r.method === "POST");

  it("offers no Google source and no paused location, and needs the confirmation", async () => {
    serve({ "/reviews": inbox([]), "/locations": LOCATIONS });
    const form = await openForm();
    expect(within(form).queryByRole("option", { name: /^Google/ })).toBeNull();
    expect(within(form).queryByRole("option", { name: "Paused" })).toBeNull();
    expect(within(form).getByRole("checkbox")).toBeRequired();
    expect(within(form).getByRole("checkbox")).not.toBeChecked();
    submit();
    expect(await within(form).findByRole("alert")).toHaveTextContent("Please choose a rating.");
    expect(posts()).toEqual([]);
  });

  it("says when a review was added without a draft", async () => {
    serve({ "/reviews": inbox([]), "POST /reviews": review(9, { ai_draft: "", ai_status: "failed" }), "/locations": LOCATIONS });
    await openForm();
    fillIn();
    submit();
    await waitFor(() => expect(toast.warning).toHaveBeenCalledWith(expect.stringMatching(/added, but AI could not/)));
    expect(toast.success).not.toHaveBeenCalled();
    expect(await screen.findByRole("button", { name: "Try again with AI" })).toBeEnabled();
  });

  it("sends one request for two submits and shows what was saved", async () => {
    serve({ "/reviews": inbox([]), "POST /reviews": review(9, { reviewer_name: "Asha", manual_source: "phone" }), "/locations": LOCATIONS });
    await openForm();
    fillIn();
    submit();
    submit();
    await waitFor(() => expect(toast.success).toHaveBeenCalledWith("Review added.", expect.anything()));
    expect(posts()).toHaveLength(1);
    expect(posts()[0].body).toEqual({
      location_id: 4, reviewer_name: "Asha", rating: 4, text: "Nice", review_date: "2024-02-03", source: "phone",
      not_from_google: true, request_id: expect.stringMatching(/^[0-9a-f-]{36}$/),
    });
    expect(await screen.findByRole("dialog")).toHaveTextContent(/Added manually.*Phone call/);
  });

  it("keeps the form and the request id after an error", async () => {
    serve({ "/reviews": inbox([]), "POST /reviews": FAIL, "/locations": LOCATIONS });
    const form = await openForm();
    fillIn();
    submit();
    expect(await within(form).findByRole("alert")).toHaveTextContent("Server says no");
    expect(toast.success).not.toHaveBeenCalled();
    expect(screen.getByLabelText(/Customer name/)).toHaveValue("Asha");
    submit();
    await waitFor(() => expect(posts()).toHaveLength(2));
    const [first, second] = posts().map((r) => (r.body as { request_id: string }).request_id);
    expect(second).toBe(first);
  });

  it("changes a manual review but offers that for no Google review", async () => {
    serve({ "/reviews": inbox([review(1, { location_id: 4 }), googleReview(2)]), "PUT /reviews/1": review(1, { reviewer_name: "Bela" }), "/locations": LOCATIONS });
    show(<Reviews />);
    fireEvent.click((await rows())[1]);
    expect(await screen.findByRole("dialog")).not.toHaveTextContent(/Change review|Delete review/);
    fireEvent.keyDown(screen.getByRole("dialog"), { key: "Escape" });
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    fireEvent.click((await rows())[0]);
    fireEvent.click(await screen.findByRole("button", { name: "Change review" }));
    set(/Customer name/, "Bela");
    set(/How you received it/, "email");
    fireEvent.click(screen.getByRole("checkbox"));
    submit();
    await waitFor(() => expect(toast.success).toHaveBeenCalledWith("Review changed.", expect.anything()));
    expect(requests.find((r) => r.method === "PUT")).toMatchObject({ path: "/reviews/1", body: { reviewer_name: "Bela", source: "email", review_date: null } });
  });

  it("deletes only after a question, and says so only if it happened", async () => {
    serve({ "/reviews": inbox([review(1)]), "DELETE /reviews/1": FAIL, "/locations": LOCATIONS });
    show(<Reviews />);
    fireEvent.click((await rows())[0]);
    fireEvent.click(await screen.findByRole("button", { name: "Delete review" }));
    const question = await screen.findByRole("alertdialog");
    expect(requests.some((r) => r.method === "DELETE")).toBe(false);
    fireEvent.click(within(question).getByRole("button", { name: "Delete" }));
    await waitFor(() => expect(toast.error).toHaveBeenCalledWith("Server says no"));
    expect(toast.success).not.toHaveBeenCalled();
  });

  it("shows why Google rejected a reply", async () => {
    serve({ "/reviews": inbox([googleReview(1, { reply_stage: "REJECTED", google_reply_text: "Old", google_reply_violation: "OFF_TOPIC" })]), "/locations": [] });
    show(<Reviews />);
    fireEvent.click((await rows())[0]);
    const dialog = await screen.findByRole("dialog");
    expect(dialog).toHaveTextContent("Reply that Google rejected");
    expect(dialog).toHaveTextContent("off topic");
  });
});

describe("Alerts", () => {
  it("has no reminder and no static example", async () => {
    serve({ "/reviews/alerts/negative": inbox([review(1)]), "/locations": [] });
    show(<Alerts />);
    await screen.findByTestId("alert");
    expect(screen.queryByRole("button", { name: /reminder/i })).toBeNull();
    expect(text()).not.toMatch(/Anita|alert preview|Post Apology/i);
  });

  it("does not say that all is well after an error", async () => {
    serve({ "/reviews/alerts/negative": FAIL, "/locations": [] });
    show(<Alerts />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Could not load");
    expect(text()).not.toMatch(/No alerts|addressed/);
  });

  it("offers approval only while it is needed", async () => {
    serve({ "/reviews/alerts/negative": inbox([review(1, { reply_stage: "APPROVED" }), googleReview(2), googleReview(3, { reply_stage: "REPLIED_ON_GOOGLE" })]), "/locations": [] });
    show(<Alerts />);
    const [approved, undrafted, replied] = await screen.findAllByTestId("alert");
    for (const alert of [approved, undrafted, replied]) expect(within(alert).queryByRole("button", { name: /Approve/ })).toBeNull();
    expect(approved).toHaveTextContent("It is not on Google.");
    expect(within(undrafted).getByRole("link", { name: "Write a reply" })).toHaveAttribute("href", "/app/reviews?review=2");
    expect(undrafted).not.toHaveTextContent(/negative/i);
  });

  it("lets the server page, filter and sort", async () => {
    const server = (items: ReviewResponse[], page: number) => ({ ...inbox(items), page, page_size: 10, has_next: page === 1, total: 11 });
    serve({
      "/reviews/alerts/negative": server(many(10), 1),
      "/reviews/alerts/negative?page=2": server([review(11)], 2),
      "/reviews/alerts/negative?undecided=true": inbox([]),
      "/locations": [{ id: 4, name: "Main" }],
    });
    show(<Alerts />);
    expect(await screen.findAllByTestId("alert")).toHaveLength(10);
    expect(text()).toContain("Showing 1 to 10 of 11 alerts");
    fireEvent.click(screen.getByRole("button", { name: "Next page" }));
    expect(await screen.findByText("Reviewer 11")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Order"), { target: { value: "rating" } });
    await waitFor(() => expect(requests.at(-1)!.path).toBe("/reviews/alerts/negative?sort=rating&page_size=10"));
    fireEvent.change(screen.getByLabelText("Decision"), { target: { value: "true" } });
    expect(await screen.findByText("No alerts match your current filters.")).toBeInTheDocument();
    expect(text()).not.toContain("There are no negative reviews");
    fireEvent.click(screen.getByRole("button", { name: "Clear all filters" }));
    expect(await screen.findAllByTestId("alert")).toHaveLength(10);
  });

  it("has no number of alerts if Google reviews are among them", async () => {
    serve({ "/reviews/alerts/negative": { ...inbox(many(10, googleReview)), page_size: 10, has_next: true }, "/locations": [] });
    show(<Alerts />);
    await screen.findAllByTestId("alert");
    expect(screen.getByRole("navigation", { name: "Pages" })).toHaveTextContent(/^Page 1$/);
  });

  it("goes back when its page no longer exists", async () => {
    serve({ "/reviews/alerts/negative": inbox([review(1)]), "/reviews/alerts/negative?page=3": inbox([], 1, 3), "/locations": [] });
    show(<Alerts />, "/?page=3");
    expect(await screen.findByText("Reviewer 1")).toBeInTheDocument();
  });

  it("claims a delivery only after WhatsApp confirmed it", async () => {
    const statuses = Object.keys(ALERT_DELIVERY) as AlertDelivery["status"][];
    serve({ "/reviews/alerts/negative": inbox(statuses.map((status, i) => review(i + 1, { whatsapp_alert: { status } }))), "/locations": [] });
    show(<Alerts />);
    const shown = await screen.findAllByTestId("alert");
    statuses.forEach((status, i) => {
      expect(shown[i]).toHaveTextContent(ALERT_DELIVERY[status].label);
      if (status !== "delivered") expect(shown[i]).not.toHaveTextContent(/alert delivered|confirmed that the alert arrived/);
    });
  });
});

describe("WhatsApp settings", () => {
  const saved = { phone_number: "+919876543210", channel: "WhatsApp", alert_template: "T", alerts_enabled: false, alerts_available: true };
  const box = () => screen.findByRole("checkbox", { name: /Send me WhatsApp alerts/ });

  it("is off until the customer turns it on", async () => {
    serve({ "/settings/whatsapp": saved, "PUT /settings/whatsapp": { ...saved, alerts_enabled: true } });
    show(<WhatsAppSettings />);
    expect(await box()).not.toBeChecked();
    fireEvent.click(await box());
    fireEvent.click(screen.getByRole("button", { name: "Save Preferences" }));
    await waitFor(() => expect(toast.success).toHaveBeenCalledWith("Saved. WhatsApp alerts are on.", { description: undefined }));
    expect(requests.find((r) => r.method === "PUT")!.body).toMatchObject({ alerts_enabled: true });
  });

  it("asks again for another number", async () => {
    serve({ "/settings/whatsapp": { ...saved, alerts_enabled: true } });
    show(<WhatsAppSettings />);
    expect(await box()).toBeChecked();
    fireEvent.change(screen.getByPlaceholderText("+91 98765 43210"), { target: { value: "+919000000001" } });
    expect(await box()).not.toBeChecked();
  });

  it("says that nothing is sent while the feature is off", async () => {
    serve({ "/settings/whatsapp": { ...saved, alerts_available: false } });
    show(<WhatsAppSettings />);
    expect(await screen.findByText(/does not send WhatsApp messages yet/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Send Test Message" })).toBeDisabled();
  });

  it("shows no form with invented settings after an error", async () => {
    serve({ "/settings/whatsapp": FAIL });
    show(<WhatsAppSettings />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Could not load");
    expect(screen.queryByRole("button", { name: "Save Preferences" })).toBeNull();
  });
});

describe("Notification bell", () => {
  const shell = () => show(<Routes><Route element={<DashboardShell items={[]} brandSuffix="User" />}><Route path="*" element={null} /></Route></Routes>);
  const bell = () => screen.getByRole("button", { name: /Notifications/ });

  it("shows a dot instead of a number of Google reviews", async () => {
    serve({ "/reviews/alerts/negative": inbox([review(1), googleReview(2), googleReview(3)]) });
    shell();
    expect(await screen.findByTestId("bell-dot")).toBeInTheDocument();
    expect(bell()).toHaveTextContent(/^$/);
    fireEvent.click(bell());
    expect(screen.getByRole("dialog")).not.toHaveTextContent(/\d waiting/);
  });

  it("counts manual reviews that wait, and nothing else", async () => {
    serve({ "/reviews/alerts/negative?undecided=true&page_size=5": inbox(many(5), 12) });
    shell();
    await waitFor(() => expect(bell()).toHaveTextContent(/^12$/));
    expect(screen.queryByTestId("bell-dot")).toBeNull();
  });

  it("opens the review itself, or the list", async () => {
    serve({ "/reviews/alerts/negative": inbox([review(7)]) });
    shell();
    fireEvent.click(bell());
    fireEvent.click(await screen.findByRole("button", { name: /Reviewer 7/ }));
    expect(screen.getByTestId("url")).toHaveTextContent("/app/reviews?review=7");
    expect(screen.queryByRole("dialog")).toBeNull();
    fireEvent.click(bell());
    fireEvent.click(await screen.findByRole("button", { name: "View all alerts" }));
    expect(screen.getByTestId("url")).toHaveTextContent(/^\/app\/alerts$/);
  });

  it("does not say that all is well while it loads", async () => {
    vi.stubGlobal("fetch", vi.fn(() => new Promise(() => {})));
    shell();
    fireEvent.click(bell());
    expect(screen.getByRole("dialog")).toHaveTextContent("Loading");
    expect(text()).not.toMatch(/Nothing needs/);
  });

  it("does not say that all is well after an error", async () => {
    serve({ "/reviews/alerts/negative": FAIL });
    shell();
    fireEvent.click(bell());
    expect(await screen.findByText("Could not load notifications")).toBeInTheDocument();
    expect(text()).not.toMatch(/Nothing needs/);
  });

  it("searches the reviews", () => {
    serve({ "/reviews/alerts/negative": inbox([]) });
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

  it("searches and filters the merged admin directory views", async () => {
    const user = { id: "7", name: "Pat", email: "pat@example.com", role: "user", business_name: "Cafe", locations_count: 1, plan: "Growth", payment_status: "Paid", connected: false, country: "India" };
    serve({
      "/admin/users": [{ ...user, status: "Active" }, { ...user, id: "8", name: "Ria", status: "Suspended" }],
      "/admin/businesses": [{ id: 1, name: "Cafe", user: "Pat", category: "Restaurant", city: "Pune", locations_count: 1, rating: 4, total_reviews: 5, pending_replies: 1, negative_reviews: 0 }],
      "/admin/locations": [{ id: 1, business_name: "Cafe", location_name: "Main", city: "Pune", status: "Connected", total_reviews: 5, replies_posted: 4, pending_replies: 1, negative_reviews: 0, auto_replies: null }],
    });
    show(<AdminUsers />);
    expect(await screen.findByText("Pat")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Status filter"), { target: { value: "Active" } });
    expect(screen.getByText("Pat")).toBeInTheDocument();
    expect(screen.queryByText("Ria")).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: "businesses" }));
    expect(await screen.findByText("Cafe")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Search businesses"), { target: { value: "no match" } });
    expect(await screen.findByText("No businesses match these filters.")).toBeInTheDocument();
  });

  it("searches and filters the latest admin payments", async () => {
    const payment = { id: 1, invoice_number: "INV-1", customer: "A", business: "Cafe", plan_name: "Growth", billing_cycle: "monthly", currency: "INR", amount: 10, coupon: null, method: "upi", created_at: "2026-01-02", paid_at: null, amount_refunded: 0, credit: 0, can_end: false, dispute_id: null, message: null };
    serve({
      "/admin/overview": adminOverview,
      "/admin/payments": [
        { ...payment, status: "Paid" },
        { ...payment, id: 2, invoice_number: "INV-2", customer: "B", plan_name: "Starter", status: "Failed" },
      ],
    });
    show(<AdminPayments />);
    await screen.findByText("INV-1");
    fireEvent.change(screen.getByLabelText("Payment status filter"), { target: { value: "Failed" } });
    fireEvent.change(screen.getByLabelText("Payment plan filter"), { target: { value: "Legacy plan" } });
    expect(screen.getByText("INV-2")).toBeInTheDocument();
    expect(screen.queryByText("INV-1")).toBeNull();
    fireEvent.change(screen.getByLabelText("Search payments"), { target: { value: "missing" } });
    expect(await screen.findByText("No payments match these filters.")).toBeInTheDocument();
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
  it.each([["overview", <Overview key="1" />], ["locations", <BusinessLocations key="2" />], ["support", <Support key="3" />], ["billing", <Billing key="4" />]])(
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
    expect(await screen.findByText("Standard template (English)")).toBeInTheDocument();
  });

  it.each([["Hindi", "in Hindi"], ["Hinglish", "in Hinglish"], ["Auto-detect", "in the language of this review"]])(
    "AI preview says that there is none for %s", async (language, named) => {
      serve({
        "/settings/ai": { language_preference: language },
        "POST /settings/ai/preview": { generated_draft: "", ai_status: "unavailable" },
      });
      show(<AIReplies />);
      const button = await screen.findByRole("button", { name: "Write a preview" });
      await waitFor(() => expect(button).toBeEnabled());
      fireEvent.click(button);
      expect(await screen.findByText(new RegExp(`No preview ${named} right now`))).toBeInTheDocument();
      expect(text()).not.toMatch(/Standard template \(|AI draft \([A-Z]|\u201c/);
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
    serve({ "/reviews": { ...inbox(many(8), 20) }, "/reviews?page_size=100&page=2": FAIL, "/locations": [] });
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
