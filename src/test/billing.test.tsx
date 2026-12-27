import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { ReactElement } from "react";
import { PlanNotice } from "@/components/billing/PlanNotice";
import { INVOICE_STATES, type Invoice, type InvoiceState, type Plan, type Quote, type Subscription } from "@/lib/billing";
import { AdminCoupons } from "@/pages/admin/AdminCoupons";
import { AdminPlans } from "@/pages/admin/AdminPages";
import AdminPayments from "@/pages/admin/AdminPayments";
import Billing from "@/pages/user/Billing";
import BusinessLocations from "@/components/locations/BusinessLocations";

const { toast } = vi.hoisted(() => ({ toast: { success: vi.fn(), error: vi.fn(), info: vi.fn(), warning: vi.fn() } }));
vi.mock("sonner", () => ({ toast }));

const plan = (changes: Partial<Plan>): Plan => ({
  id: "g", name: "Growth", slug: "growth", price_inr: 4999, price_inr_annual: 47990.4, locations_limit: 5, reviews_limit: 2500,
  features: ["AI drafts"], ...changes,
});
const STARTER = plan({ id: "s", name: "Starter", slug: "starter", price_inr: 1999, price_inr_annual: 19190.4, locations_limit: 1 });
const PLANS = [
  plan({}),
  plan({ id: "p", name: "Pro", slug: "scale", price_inr: 9999, price_inr_annual: 95990.4, locations_limit: 20, reviews_limit: 10000 }),
];
const TRIAL: Subscription = {
  kind: "trial", has_access: true, plan_slug: "starter", plan_name: "Starter", billing_cycle: null, ends_at: "2030-05-06T12:00:00Z",
  upcoming: [], locations_limit: 1, locations_used: 1, reviews_limit: 500, reviews_used: 12, on_hold: false, choices: [],
  prices_confirmed: false,
};
const PAID: Subscription = { ...TRIAL, kind: "paid", plan_slug: "growth", plan_name: "Growth", billing_cycle: "monthly", locations_limit: 5 };
const QUOTE: Quote = {
  plan_name: "Growth", base_paise: 499900, discount_paise: 0, total_paise: 499900, coupon: null, starts_now: true, locations_paused: 0,
  credit_paise: 0, extra_seconds: 0, prices_confirmed: false, can_pay: true,
};
const invoice = (changes: Partial<Invoice>): Invoice => ({
  id: 1, invoice_number: "REV-1", plan_name: "Growth", billing_cycle: "monthly", currency: "INR", amount: 4999, state: "paid",
  amount_refunded: 0, credit: 0, razorpay_method: "upi", created_at: "2026-01-02T12:00:00Z", paid_at: null, period_start: null, period_end: null,
  message: null, can_check: false, has_receipt: true, ...changes,
});

const SHOPS = ["A", "B", "C"].map((name, i) => ({ id: i + 1, name, city: "Pune", in_plan: true }));

let requests: { method: string; path: string; body: Record<string, unknown> | undefined }[];
type Answer = unknown | ((body: Record<string, unknown> | undefined) => unknown);
const fail = (status: number, detail: string) => new Response(JSON.stringify({ detail, code: "X" }), { status });

const serve = (routes: Record<string, Answer>) =>
  vi.stubGlobal("fetch", vi.fn(async (url: string, init: RequestInit = {}) => {
    const path = url.split("/api/v1")[1];
    const body = init.body ? JSON.parse(String(init.body)) : undefined;
    requests.push({ method: init.method ?? "GET", path, body });
    const route = routes[`${init.method ?? "GET"} ${path}`];
    const answer = typeof route === "function" ? route(body) : route;
    if (answer === undefined) return fail(404, `Not served: ${path}`);
    return answer instanceof Response ? answer : new Response(JSON.stringify(answer));
  }));
const serveBilling = (subscription: Subscription, invoices: Invoice[] = [], more: Record<string, Answer> = {}) =>
  serve({
    "GET /plans": PLANS, "GET /billing/invoices": invoices, "GET /billing/subscription": subscription, "GET /offers": [],
    "POST /billing/quote": QUOTE, ...more,
  });
const show = (page: ReactElement, at = "/") => render(<MemoryRouter initialEntries={[at]}>{page}</MemoryRouter>);
const text = () => document.body.textContent ?? "";
const click = (name: string | RegExp) => fireEvent.click(screen.getByRole("button", { name }));
const posts = (path: string) => requests.filter((r) => r.method === "POST" && r.path === path);

/** Razorpay's window: tests decide what the customer does there. */
let checkout: { options: Record<string, unknown>; opened: number; failed?: (f: unknown) => void } | null;
class FakeRazorpay {
  constructor(options: Record<string, unknown>) { checkout = { options, opened: 0 }; }
  open() { checkout!.opened++; }
  on(_: string, handler: (f: unknown) => void) { checkout!.failed = handler; }
}
const ORDER = { order_id: "order_1", amount: 499900, currency: "INR", key_id: "rzp_test_x", invoice_number: "REV-1", prefill: {} };
const PAID_AT_RAZORPAY = { razorpay_order_id: "order_1", razorpay_payment_id: "pay_1", razorpay_signature: "s" };

beforeEach(() => {
  requests = [];
  checkout = null;
  vi.clearAllMocks();
  vi.stubGlobal("Razorpay", FakeRazorpay);
  vi.stubGlobal("ResizeObserver", class { observe() {} unobserve() {} disconnect() {} });
});
afterEach(() => vi.unstubAllGlobals());

describe("Subscription status", () => {
  it("shows the limits and the end of the plan as the server states them", async () => {
    serveBilling({ ...PAID, upcoming: [{ plan_name: "Starter", starts_at: "2030-05-06T12:00:00Z", ends_at: "2030-06-05T12:00:00Z" }] });
    show(<Billing />);
    expect(await screen.findByText("Paid plan")).toBeInTheDocument();
    expect(text()).toContain("6 May 2030");
    expect(text()).toContain("1 of 5");
    expect(text()).toContain("12 of 500");
    expect(text()).toContain("Already paid: Legacy plan from 6 May 2030 to 5 Jun 2030");
    expect(text()).toContain("No automatic renewal");
    expect(text()).not.toMatch(/Auto-renew|Renews on|Most Popular|WELCOME50/);
  });

  it("shows an ended trial as ended", async () => {
    serveBilling({ ...TRIAL, has_access: false });
    show(<Billing />);
    expect(await screen.findByText("Trial ended")).toBeInTheDocument();
    expect(screen.getByText("Ended on")).toBeInTheDocument();
  });

  it("shows that new Google reviews count toward the monthly allowance", async () => {
    serveBilling(TRIAL);
    show(<Billing />);
    expect(await screen.findByText("12 of 500")).toBeInTheDocument();
    expect(text()).toContain("new manual and Google reviews");
  });

  it.each([[false, true], [true, false]])("marks prices as provisional until they are confirmed (%s)", async (prices_confirmed, marked) => {
    serveBilling({ ...TRIAL, prices_confirmed });
    show(<Billing />);
    await screen.findByText("₹4,999");
    expect(text().includes("provisional")).toBe(marked);
  });

  it("shows only Growth and Pro even if the backend lists an older plan", async () => {
    serveBilling(TRIAL, [], { "GET /plans": [STARTER, ...PLANS] });
    show(<Billing />);
    await screen.findByRole("button", { name: "Select Growth" });
    expect(await screen.findByRole("button", { name: "Select Pro" })).toBeInTheDocument();
    expect(text()).not.toMatch(/Starter/i);
    expect(screen.queryByRole("button", { name: /starter/i })).toBeNull();
  });

  it("shows a legacy subscription without offering the retired plan", async () => {
    serveBilling({ ...PAID, plan_slug: "starter", plan_name: "Starter" }, [], { "GET /plans": [STARTER, ...PLANS] });
    show(<Billing />);
    expect(await screen.findByText("Legacy plan")).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: "Select Growth" })).toBeEnabled();
    expect(screen.getByRole("button", { name: "Select Pro" })).toBeEnabled();
    expect(text()).not.toMatch(/Starter/i);
  });

  it("says that a dispute pauses the plan, and sells nothing meanwhile", async () => {
    const held = { ...PAID, has_access: false, on_hold: true };
    serveBilling(held);
    show(<><PlanNotice /><Billing /></>);
    expect(await screen.findByRole("status")).toHaveTextContent("your plan and its remaining time are paused");
    expect((await screen.findAllByText("Paused")).length).toBe(2);
    expect(screen.getByRole("button", { name: "Select Growth" })).toBeDisabled();
    expect(text()).not.toMatch(/ended on/i);
  });

  it("lets the customer change which locations stay before the smaller plan begins", async () => {
    const choices = [{ invoice_id: 7, plan_name: "Growth", starts_at: "2030-05-06T12:00:00Z", limit: 2, location_ids: [1, 2] }];
    serveBilling({ ...PAID, choices }, [], { "GET /locations": SHOPS, "PUT /billing/invoices/7/locations": () => new Response(null, { status: 204 }) });
    show(<Billing />);
    const third = await screen.findByLabelText("C, Pune");
    expect(third).toBeDisabled();
    fireEvent.click(screen.getByLabelText("A, Pune"));
    expect(screen.getByRole("button", { name: "Save choice" })).toBeDisabled();
    fireEvent.click(third);
    click("Save choice");
    await waitFor(() => expect(toast.success).toHaveBeenCalledWith("Your choice is saved."));
    expect(requests.find((r) => r.method === "PUT")!.body).toEqual({ location_ids: [2, 3] });
  });

  it("shows the prices and limits of the server", async () => {
    serveBilling(TRIAL);
    show(<Billing />);
    expect(await screen.findByText("₹4,999")).toBeInTheDocument();
    click("Year (save 20%)");
    expect(screen.getByText("₹47,990.40")).toBeInTheDocument();
    expect(text()).toContain("20 locations");
    expect(text()).not.toMatch(/\$/);
  });

  it("tells on every page that access has ended, and only then", async () => {
    serve({ "GET /billing/subscription": { ...TRIAL, has_access: false } });
    show(<PlanNotice />);
    expect(await screen.findByRole("status")).toHaveTextContent("Your trial ended on 6 May 2030");
    expect(screen.getByRole("link", { name: "Choose a plan" })).toHaveAttribute("href", "/app/billing");
  });

  it.each([["running", TRIAL], ["unknown", fail(500, "x")]])("shows no notice when access is %s", async (_, answer) => {
    serve({ "GET /billing/subscription": answer });
    show(<PlanNotice />);
    await waitFor(() => expect(requests.length).toBe(1));
    await act(async () => {});
    expect(screen.queryByRole("status")).toBeNull();
  });

  it("marks paused locations", async () => {
    const location = { name: "A", address: "x", city: "Pune", country: "India", rating: null, total_reviews: 0, pending_replies: 0, negative_reviews: 0, auto_reply_mode: "Safe", whatsapp: null, status: "Not connected" };
    serve({ "GET /locations": [{ ...location, id: 1, in_plan: true }, { ...location, id: 2, name: "B", in_plan: false }] });
    show(<BusinessLocations />);
    expect((await screen.findByText("B")).closest(".card-soft")).toHaveTextContent("Paused");
    expect(screen.getByText("A").closest(".card-soft")).not.toHaveTextContent("Paused");
  });
});

describe("Payment history", () => {
  it.each(Object.keys(INVOICE_STATES) as InvoiceState[])("has honest words for %s", async (state) => {
    serveBilling(TRIAL, [invoice({ state })]);
    show(<Billing />);
    const row = (await screen.findByText("REV-1", { selector: "td" })).closest("tr")!;
    expect(row).toHaveTextContent(INVOICE_STATES[state].label);
    if (["pending", "failed", "open", "expired", "review", "unverified", "refunded", "dispute_lost"].includes(state)) {
      expect(within(row).queryByText(/^Paid/)).toBeNull();
    }
  });

  it("offers a receipt only for a payment, and shows refunds", async () => {
    serveBilling(TRIAL, [
      invoice({ id: 1, amount_refunded: 100.5, state: "partly_refunded" }),
      invoice({ id: 2, invoice_number: "REV-2", state: "failed", has_receipt: false, can_check: true, message: "Declined by the bank" }),
    ]);
    show(<Billing />);
    const row = (await screen.findByText("REV-1", { selector: "td" })).closest("tr")!;
    expect(row).toHaveTextContent("₹100.50 refunded");
    expect(within(row).getByRole("button", { name: "Receipt" })).toBeInTheDocument();
    const failed = screen.getByText("REV-2").closest("tr")!;
    expect(failed).toHaveTextContent("Declined by the bank");
    expect(within(failed).queryByRole("button", { name: "Receipt" })).toBeNull();
  });

  it("asks not to pay again while a payment is open, and can check it", async () => {
    serveBilling(TRIAL, [invoice({ state: "pending", has_receipt: false, can_check: true })], {
      "POST /billing/invoices/1/check": { result: "active", message: "Razorpay confirmed your payment." },
    });
    show(<Billing />);
    expect(await screen.findByRole("status")).toHaveTextContent("do not pay again");
    expect(screen.getByRole("button", { name: "Select Growth" })).toBeDisabled();
    click("Check payment");
    await waitFor(() => expect(toast.success).toHaveBeenCalledWith("Razorpay confirmed your payment."));
    expect(requests.filter((r) => r.path === "/billing/invoices").length).toBe(2);
  });
});

describe("Checkout", () => {
  const open = async (at = "/") => {
    show(<Billing />, at);
    fireEvent.click(await screen.findByRole("button", { name: /(Select|Extend) Growth/ }));
    await screen.findByTestId("total");
  };

  it("shows the discount that the server calculated", async () => {
    serveBilling(TRIAL, [], {
      "POST /billing/quote": (body: Record<string, unknown> | undefined) => body?.coupon_code
        ? { ...QUOTE, discount_paise: 49990, total_paise: 449910, coupon: { code: "SAVE10", description: "10% off, monthly billing" } } : QUOTE,
      "POST /billing/razorpay/order": ORDER,
    });
    await open("/?coupon=SAVE10");
    expect(screen.getByTestId("total")).toHaveTextContent("₹4,499.10");
    expect(text()).toContain("10% off, monthly billing");
    click("Continue to payment");
    await waitFor(() => expect(checkout?.opened).toBe(1));
    // The total is only compared: the server decides the amount.
    expect(posts("/billing/razorpay/order")[0].body).toEqual({
      plan_slug: "growth", billing_cycle: "monthly", coupon_code: "SAVE10", expected_total_paise: 449910,
    });
  });

  it("shows no discount for a refused coupon, and pays without it", async () => {
    serveBilling(TRIAL, [], {
      "POST /billing/quote": (body: Record<string, unknown> | undefined) => (body?.coupon_code ? fail(400, "This coupon has expired.") : QUOTE),
      "POST /billing/razorpay/order": ORDER,
    });
    await open();
    fireEvent.change(screen.getByLabelText("Coupon code"), { target: { value: "old" } });
    click("Apply");
    expect(await screen.findByRole("alert")).toHaveTextContent("This coupon has expired.");
    expect(screen.getByTestId("total")).toHaveTextContent("₹4,999");
    await waitFor(() => expect(screen.getByRole("button", { name: "Continue to payment" })).toBeEnabled());
    click("Continue to payment");
    await waitFor(() => expect(checkout?.opened).toBe(1));
    expect(posts("/billing/razorpay/order")[0].body).toEqual({ plan_slug: "growth", billing_cycle: "monthly", expected_total_paise: 499900 });
  });

  it("cannot be paid without a price", async () => {
    serveBilling(TRIAL, [], { "POST /billing/quote": () => fail(500, "Server says no") });
    show(<Billing />);
    fireEvent.click(await screen.findByRole("button", { name: "Select Growth" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Server says no");
    expect(screen.getByRole("button", { name: "Continue to payment" })).toBeDisabled();
  });

  it("says what happens to paid days and to locations", async () => {
    serveBilling(PAID, [], { "POST /billing/quote": { ...QUOTE, starts_now: false, locations_paused: 2 } });
    await open();
    expect(text()).toContain("The plan starts when your paid time ends, on 6 May 2030.");
    expect(text()).toContain("so 2 are paused while it runs. Nothing is deleted. Without a choice, your oldest locations stay.");
    expect(text()).toContain("does not renew by itself");
  });

  it("sends the locations that were chosen", async () => {
    serveBilling(PAID, [], { "POST /billing/quote": { ...QUOTE, locations_paused: 1 }, "GET /locations": SHOPS, "GET /plans": [plan({ locations_limit: 2 })], "POST /billing/razorpay/order": ORDER });
    await open();
    fireEvent.click(await screen.findByLabelText("A, Pune"));
    expect(screen.getByRole("button", { name: "Continue to payment" })).toBeDisabled();
    fireEvent.click(screen.getByLabelText("C, Pune"));
    click("Continue to payment");
    await waitFor(() => expect(checkout?.opened).toBe(1));
    expect(posts("/billing/razorpay/order")[0].body).toMatchObject({ location_ids: [2, 3] });
  });

  it("shows the credit and starts a plan that costs nothing without Razorpay", async () => {
    serveBilling(PAID, [], {
      "POST /billing/quote": { ...QUOTE, credit_paise: 1499700, extra_seconds: 60 * 86400, total_paise: 0 },
      "POST /billing/razorpay/order": { ...ORDER, order_id: null, amount: 0 },
    });
    await open();
    expect(text()).toContain("-₹14,997");
    expect(text()).toContain("+60 days");
    expect(text()).toContain("never paid out");
    expect(screen.getByTestId("total")).toHaveTextContent("₹0");
    click("Start the plan");
    await waitFor(() => expect(toast.success).toHaveBeenCalledWith("Your Growth plan has started."));
    expect(checkout).toBeNull();
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("shows the new price when it has changed, and does not pay the old one", async () => {
    let total = 499900;
    serveBilling(TRIAL, [], {
      "POST /billing/quote": () => ({ ...QUOTE, total_paise: total }),
      "POST /billing/razorpay/order": () => new Response(JSON.stringify({ detail: "The price has changed.", code: "PRICE_CHANGED" }), { status: 409 }),
    });
    await open();
    total = 599900;
    click("Continue to payment");
    await waitFor(() => expect(screen.getByTestId("total")).toHaveTextContent("₹5,999"));
    expect(toast.error).toHaveBeenCalledWith("The price has changed.");
    expect(checkout).toBeNull();
  });

  it("cannot be paid while live prices are not confirmed", async () => {
    serveBilling(TRIAL, [], { "POST /billing/quote": { ...QUOTE, can_pay: false } });
    await open();
    expect(text()).toContain("Plans cannot be bought until the prices are confirmed.");
    expect(screen.getByRole("button", { name: "Continue to payment" })).toBeDisabled();
  });

  it("offers no coupon for a year", async () => {
    serveBilling(TRIAL);
    show(<Billing />, "/?coupon=SAVE10");
    fireEvent.click(await screen.findByRole("button", { name: "Year (save 20%)" }));
    click("Select Growth");
    await screen.findByTestId("total");
    expect(screen.queryByLabelText("Coupon code")).toBeNull();
    expect(posts("/billing/quote").map((q) => q.body)).toEqual([{ plan_slug: "growth", billing_cycle: "annual" }]);
  });

  it.each([
    ["active", "success"], ["pending", "info"], ["review", "error"],
  ] as const)("shows the server's answer %s, not the browser's", async (result, kind) => {
    serveBilling(TRIAL, [], { "POST /billing/razorpay/order": ORDER, "POST /billing/razorpay/verify": { result, message: "From the server" } });
    await open();
    click("Continue to payment");
    await waitFor(() => expect(checkout?.opened).toBe(1));
    expect(toast.success).not.toHaveBeenCalled();
    await act(async () => (checkout!.options.handler as (r: unknown) => Promise<void>)(PAID_AT_RAZORPAY));
    expect(toast[kind].mock.calls[0][0]).toBe("From the server");
    if (kind !== "success") expect(toast.success).not.toHaveBeenCalled();
    expect(posts("/billing/razorpay/verify")[0].body).toEqual(PAID_AT_RAZORPAY);
  });

  it("claims nothing when the payment cannot be confirmed, failed or was left", async () => {
    serveBilling(TRIAL, [], { "POST /billing/razorpay/order": ORDER, "POST /billing/razorpay/verify": () => fail(502, "No answer.") });
    await open();
    click("Continue to payment");
    await waitFor(() => expect(checkout?.opened).toBe(1));
    act(() => checkout!.failed!({ error: { description: "Declined" } }));
    expect(toast.error).toHaveBeenLastCalledWith("Declined");
    act(() => (checkout!.options.modal as { ondismiss: () => void }).ondismiss());
    expect(toast.info.mock.calls[0][0]).toContain("If you did pay");
    await act(async () => (checkout!.options.handler as (r: unknown) => Promise<void>)(PAID_AT_RAZORPAY));
    expect(toast.error.mock.calls.at(-1)![0]).toContain("before you pay again");
    expect(toast.success).not.toHaveBeenCalled();
  });
});

describe("Administration", () => {
  const coupon = { id: "1", code: "OLD", description: "5% off", note: "", max_uses: 3, max_uses_per_user: 1, uses_count: 0, status: "expired" };

  it("shows coupons with the rules that are applied", async () => {
    serve({ "GET /admin/coupons": [coupon] });
    show(<AdminCoupons />);
    const card = (await screen.findByText("OLD")).closest(".card-soft")!;
    expect(card).toHaveTextContent("5% off");
    expect(card).toHaveTextContent("Used 0 of 3 times, at most 1 per customer");
    expect(card).toHaveTextContent("Expired");
    expect(text()).not.toMatch(/Active codes|payments verified with a listed code/);
  });

  it("only lists Growth and Pro in plan management", async () => {
    serve({
      "GET /admin/plans": [
        { id: "starter-id", slug: "starter", name: "Starter", price_inr: 100, price_usd: 1, locations_limit: 1, reviews_limit: 10, features: [], is_active: false },
        { id: "growth-id", slug: "growth", name: "Growth", price_inr: 4999, price_usd: 69, locations_limit: 5, reviews_limit: 2500, features: [], is_active: true },
        { id: "pro-id", slug: "scale", name: "Pro", price_inr: 9999, price_usd: 139, locations_limit: 20, reviews_limit: 10000, features: [], is_active: true },
      ],
    });
    show(<AdminPlans />);
    expect(await screen.findByRole("heading", { name: "Growth" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Pro" })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Starter" })).toBeNull();
    expect(screen.getByRole("status")).toHaveTextContent("no plan-update endpoint");
  });

  it("cancels coupon deletion safely and confirms the server-managed outcome", async () => {
    const activeCoupon = { ...coupon, status: "active" };
    serve({
      "GET /admin/coupons": [activeCoupon],
      "DELETE /admin/coupons/1": { status: "deleted" },
    });
    show(<AdminCoupons />);
    fireEvent.click(await screen.findByRole("button", { name: "Delete coupon OLD" }));
    let dialog = await screen.findByRole("alertdialog");
    expect(dialog).toHaveTextContent("used in a checkout");
    fireEvent.click(within(dialog).getByRole("button", { name: "Cancel" }));
    await waitFor(() => expect(screen.queryByRole("alertdialog")).toBeNull());
    expect(requests.some((request) => request.method === "DELETE")).toBe(false);

    fireEvent.click(screen.getByRole("button", { name: "Delete coupon OLD" }));
    dialog = await screen.findByRole("alertdialog");
    fireEvent.click(within(dialog).getByRole("button", { name: "Delete coupon" }));
    await waitFor(() => expect(requests.some((request) => request.method === "DELETE")).toBe(true));
  });

  it("sends the rules of a fixed discount", async () => {
    serve({ "GET /admin/coupons": [], "GET /admin/plans": PLANS, "POST /admin/coupons": coupon });
    show(<AdminCoupons />);
    fireEvent.click(await screen.findByRole("button", { name: "New coupon" }));
    const dialog = await screen.findByRole("dialog");
    const set = (label: string | RegExp, value: string) => fireEvent.change(within(dialog).getByLabelText(label), { target: { value } });
    set("Code", "flat");
    set("Discount", "fixed");
    set("Rupees off", "1000");
    set("Last day (India time)", "2030-01-31");
    fireEvent.click(await within(dialog).findByLabelText("Pro"));
    click("Save coupon");
    await waitFor(() => expect(posts("/admin/coupons").length).toBe(1));
    expect(posts("/admin/coupons")[0].body).toEqual({
      code: "FLAT", discount_type: "fixed", discount_amount_inr: 1000, valid_until: "2030-01-31", max_uses: null, max_uses_per_user: 1,
      plan_slugs: ["scale"], first_purchase_only: false, note: "",
    });
  });

  it("only offers Growth and Pro for coupon plan restrictions", async () => {
    serve({ "GET /admin/coupons": [], "GET /admin/plans": [STARTER, ...PLANS] });
    show(<AdminCoupons />);
    fireEvent.click(await screen.findByRole("button", { name: "New coupon" }));
    const dialog = await screen.findByRole("dialog");
    expect(await within(dialog).findByLabelText("Growth")).toBeInTheDocument();
    expect(within(dialog).getByLabelText("Pro")).toBeInTheDocument();
    expect(within(dialog).queryByLabelText("Starter")).toBeNull();
  });

  it("asks an administrator about money that does not fit", async () => {
    const payment = { id: 4, invoice_number: "INV-4", customer: "C", business: null, plan_name: "Growth", billing_cycle: "monthly", currency: "INR", amount: 10, amount_refunded: 0, credit: 0, can_end: false, dispute_id: null, coupon: null, method: "upi", status: "Needs decision", message: "The amount paid is not the amount of the order.", created_at: "2026-01-02", paid_at: null };
    const overview = { payments_live: true, payments_to_review: 1, revenue_total_inr: 0, revenue_30_days_inr: 0 };
    serve({ "GET /admin/overview": overview, "GET /admin/payments": [payment], "POST /admin/payments/4/activate": {} });
    vi.stubGlobal("confirm", vi.fn(() => false));
    show(<AdminPayments />);
    expect(await screen.findByRole("status")).toHaveTextContent("1 payment needs a decision");
    fireEvent.click(await screen.findByRole("button", { name: "Accept and start the plan" }));
    expect(posts("/admin/payments/4/activate")).toEqual([]);
    vi.stubGlobal("confirm", vi.fn(() => true));
    click("Accept and start the plan");
    await waitFor(() => expect(posts("/admin/payments/4/activate").length).toBe(1));
  });

  it("lets an administrator settle a closed dispute and end a plan", async () => {
    const base = { business: null, plan_name: "Growth", billing_cycle: "monthly", currency: "INR", amount: 10, amount_refunded: 0, credit: 0, coupon: null, method: "upi", message: null, created_at: "2026-01-02", paid_at: null };
    const overview = { payments_live: true, payments_to_review: 1, revenue_total_inr: 0, revenue_30_days_inr: 0 };
    serve({
      "GET /admin/overview": overview,
      "GET /admin/payments": [
        { ...base, id: 4, invoice_number: "INV-4", customer: "C", status: "Dispute closed", can_end: true, dispute_id: "disp_1" },
        { ...base, id: 5, invoice_number: "INV-5", customer: "D", status: "Partly refunded", can_end: true, dispute_id: null },
      ],
      "POST /admin/payments/4/check-dispute": { dispute_status: "closed", payment_status: "captured", amount_deducted: 0, amount_refunded: 0, needs_decision: true },
      "POST /admin/payments/4/resolve-dispute": {}, "POST /admin/payments/5/end-plan": {},
    });
    vi.stubGlobal("confirm", vi.fn(() => true));
    show(<AdminPayments />);
    const closed = within((await screen.findByText("INV-4")).closest("tr")!);
    fireEvent.click(closed.getByRole("button", { name: "Check at Razorpay" }));
    await waitFor(() => expect(toast.info.mock.calls[0][0]).toContain("The outcome is not clear. Please decide."));
    fireEvent.click(within((await screen.findByText("INV-4")).closest("tr")!).getByRole("button", { name: "Restore the plan" }));
    await waitFor(() => expect(posts("/admin/payments/4/resolve-dispute")[0].body).toEqual({ dispute_id: "disp_1", outcome: "restore" }));
    fireEvent.click(within((await screen.findByText("INV-5")).closest("tr")!).getByRole("button", { name: "End the plan" }));
    await waitFor(() => expect(posts("/admin/payments/5/end-plan").length).toBe(1));
  });
});
