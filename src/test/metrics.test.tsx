import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { ReactElement } from "react";
import Alerts from "@/pages/user/Alerts";
import Analytics from "@/pages/user/Analytics";
import Locations from "@/pages/user/Locations";
import Overview from "@/pages/user/Overview";
import AdminOverview from "@/pages/admin/AdminOverview";
import { AdminBusinesses, AdminLocations } from "@/pages/admin/AdminPages";

vi.mock("@/lib/auth", () => ({ useAuth: () => ({ name: "Asha Rao" }) }));

const overview = (available: boolean) => ({
  review_totals_available: available,
  total_reviews: available ? 12 : null,
  average_rating: available ? 4.25 : null,
  pending_replies: available ? 5 : null,
  negative_reviews: available ? 3 : null,
  replies_posted: 0,
  replies_approved: 7,
  auto_replies: null,
  avg_response_time: null,
  tone_usage: null,
  whatsapp_pending: 2,
  connected_locations: 1,
  total_locations: 1,
  rating_distribution: available ? [{ rating: "5★", count: 12 }] : null,
  reviews_trend: [{ week: "W1", reviews: available ? 12 : null, replies: 0 }],
  locations_performance: [{
    id: 1, name: "Main", city: "Pune", status: "Connected",
    totalReviews: available ? 12 : null, rating: available ? 4.25 : null,
    pendingReplies: available ? 5 : null, negativeReviews: available ? 3 : null,
  }],
  recent_activity: [],
});

const show = (page: ReactElement, body: unknown, status = 200) => {
  vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify(body), { status })));
  render(<MemoryRouter>{page}</MemoryRouter>);
};

const card = async (label: string) => (await screen.findByText(label)).closest(".card-soft")!.textContent;

beforeEach(() => {
  vi.stubGlobal("ResizeObserver", class { observe() {} unobserve() {} disconnect() {} });
});

describe("Overview", () => {
  it("shows unavailable totals as unavailable, not as 0 or 5.0", async () => {
    show(<Overview />, overview(false));
    for (const label of ["Total Reviews", "Average Rating", "Pending Replies", "Negative Reviews"]) {
      expect(await card(label)).toBe(`${label}—Not available`);
    }
    expect(await card("Rating distribution")).toContain("Not available");
    expect(screen.getByText(/not available for locations linked to Google/)).toBeInTheDocument();
  });

  it("keeps approvals and publications apart", async () => {
    show(<Overview />, overview(true));
    expect(await card("Replies Posted")).toMatch(/^Replies Posted0published/);
    expect(await card("Replies Approved")).toMatch(/^Replies Approved7approval alone publishes nothing/);
    expect(await card("Total Reviews")).toBe("Total Reviews12");
    expect(await card("Average Rating")).toContain("4.25");
    expect(await card("WhatsApp Alerts")).toContain("2waiting");
  });
});

describe("Analytics", () => {
  it("invents neither a response time nor tones", async () => {
    show(<Analytics />, overview(true));
    expect(await card("Avg Response Time")).toBe("Avg Response Time—Not available");
    expect(await card("AI Tone Usage")).toContain("Not available");
    expect(document.body.textContent).not.toMatch(/18m|coverage|Warm/);
  });

  it("shows no numbers when totals are unavailable", async () => {
    show(<Analytics />, overview(false));
    expect(await card("Reviews Received")).toBe("Reviews Received—Not available");
    expect(screen.getByText("Main").closest("tr")!.textContent).toBe("Main————");
  });

  it("does not show zeros after an error", async () => {
    show(<Analytics />, { detail: "x" }, 500);
    expect(await screen.findByRole("alert")).toHaveTextContent("Could not load");
    expect(document.body.textContent).not.toMatch(/5\.0|18m|Replies Posted/);
  });
});

const location = { id: 1, name: "Main", address: "a", city: "Pune", country: "India", auto_reply_mode: "Safe", whatsapp: null, status: "Connected" };
const noTotals = { rating: null, total_reviews: null, pending_replies: null, negative_reviews: null };

it("Locations shows unavailable counters and an unrated location", async () => {
  show(<Locations />, [
    { ...location, ...noTotals },
    { ...location, id: 2, name: "New", rating: null, total_reviews: 0, pending_replies: 0, negative_reviews: 0 },
  ]);
  expect(await card("Main")).toContain("Rating—Reviews—Pending—Negative—Not available for locations linked to Google.");
  expect(await card("New")).toContain("Rating—Reviews0Pending0Negative0");
  expect(await card("New")).not.toContain("Not available");
});

describe("Alerts", () => {
  const alert = { id: 1, reviewer_name: "Asha", rating: 1, text: "Bad", review_date: "4 Mar 2021", ai_draft: "", user_action: "Pending", action_status: "WAITING", reply_stage: "WAITING" };

  it("lists Google reviews without counting them", async () => {
    show(<Alerts />, [{ ...alert, from_google: true }]);
    expect(await screen.findByText("Bad")).toBeInTheDocument();
    for (const label of ["All alerts", "Not decided yet", "Avg response"]) {
      expect(await card(label)).toBe(`${label}—Not available`);
    }
    expect(screen.queryByText(/Post Apology/)).toBeNull();
  });

  it("counts manual reviews", async () => {
    show(<Alerts />, [{ ...alert, from_google: false }]);
    expect(await screen.findByText("Bad")).toBeInTheDocument();
    expect(await card("All alerts")).toBe("All alerts1");
  });
});

describe("Admin", () => {
  it("shows unavailable totals", async () => {
    show(<AdminBusinesses />, [{ id: 1, name: "Main", user: "u", category: "c", city: "Pune", locations_count: 1, ...noTotals }]);
    expect((await screen.findByText("Main")).closest("tr")!.textContent).toBe("MainucPune1————");
  });

  it("shows unavailable totals of locations", async () => {
    show(<AdminLocations />, [{ id: 1, business_name: "Biz", location_name: "Main", city: "Pune", status: "Connected", replies_posted: 0, auto_replies: null, ...noTotals }]);
    expect((await screen.findByText("Main")).closest("tr")!.textContent).toBe("BizMainPune—0———Connected");
  });

  it("does not invent reviews or replies per month", async () => {
    show(<AdminOverview />, { reviews_per_month: null, replies_per_month: 0, paid_users: null, revenue_total_inr: null, revenue_30_days_inr: null, recent_signups: [] });
    expect(await card("Reviews / mo")).toBe("Reviews / mo—Not available");
    expect(await card("Replies posted / mo")).toBe("Replies posted / mo0confirmed by Google, last 30 days");
  });
});
