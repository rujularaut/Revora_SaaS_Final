import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import Signup from "@/pages/auth/Signup";
import Contact from "@/pages/marketing/Contact";
import Home from "@/pages/marketing/Home";
import MarketingFooter from "@/components/marketing/MarketingFooter";
import Support from "@/pages/user/Support";

const { toast, signup } = vi.hoisted(() => ({
  toast: { success: vi.fn(), error: vi.fn(), info: vi.fn(), warning: vi.fn() },
  signup: vi.fn(async () => undefined),
}));
vi.mock("sonner", () => ({ toast }));
vi.mock("@/lib/auth", () => ({ useAuth: () => ({ signup, user: null }) }));

const answer = (status: unknown, code = 200) =>
  vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify(status), { status: code })));
const show = () => render(<MemoryRouter><Signup /></MemoryRouter>);
const submit = () => fireEvent.click(screen.getByRole("button", { name: "Create account" }));

function fillIn() {
  const values: Record<string, string> = {
    fullName: "Asha Rao", phone: "+91 9876543210", email: "a@business.com", businessName: "Shop", password: "Long-pass-1", confirmPassword: "Long-pass-1",
  };
  for (const [name, value] of Object.entries(values)) {
    fireEvent.change(document.querySelector(`input[name=${name}]`)!, { target: { value } });
  }
  fireEvent.click(screen.getByLabelText(/skip WhatsApp verification/));
}

beforeEach(() => vi.clearAllMocks());
afterEach(() => vi.unstubAllGlobals());

describe("Signup", () => {
  it("is closed when the server says so", async () => {
    answer({ open: false, terms_url: null, privacy_url: null });
    show();
    expect(await screen.findByText("Signup is not open yet")).toBeInTheDocument();
    expect(document.querySelector("form")).toBeNull();
    expect(screen.getByRole("link", { name: "Sign in" })).toBeInTheDocument();
  });

  it("stays closed when the server cannot be asked", async () => {
    answer({ detail: "Broken" }, 500);
    show();
    expect(await screen.findByRole("alert")).toHaveTextContent("Broken");
    expect(document.querySelector("form")).toBeNull();
  });

  it("claims no agreement to documents that do not exist", async () => {
    answer({ open: true, terms_url: null, privacy_url: null });
    show();
    expect(await screen.findByText(/you are not agreeing to any/)).toBeInTheDocument();
    expect(document.body.textContent).not.toMatch(/I agree/);
    fillIn();
    submit();
    await waitFor(() => expect(signup).toHaveBeenCalledWith(expect.objectContaining({ acceptedDocuments: false })));
  });

  it("links the published documents and requires agreement", async () => {
    answer({ open: true, terms_url: "https://docs.test/terms", privacy_url: "https://docs.test/privacy" });
    show();
    expect(await screen.findByRole("link", { name: "Terms of Service" })).toHaveAttribute("href", "https://docs.test/terms");
    expect(screen.getByRole("link", { name: "Privacy Policy" })).toHaveAttribute("href", "https://docs.test/privacy");
    fillIn();
    submit();
    await waitFor(() => expect(toast.error).toHaveBeenCalledWith("Please agree to the Terms of Service and Privacy Policy."));
    expect(signup).not.toHaveBeenCalled();
    fireEvent.click(screen.getByLabelText(/I agree/));
    submit();
    await waitFor(() => expect(signup).toHaveBeenCalledWith(expect.objectContaining({ acceptedDocuments: true })));
  });

  it("requires and submits a custom business category when Other is selected", async () => {
    answer({ open: true, terms_url: null, privacy_url: null });
    show();
    await screen.findByText("Start your trial");
    fillIn();
    fireEvent.change(screen.getByLabelText("Business category"), { target: { value: "Other" } });
    const category = screen.getByLabelText("Custom business category *");
    expect(category).toBeRequired();
    fireEvent.submit(document.querySelector("form")!);
    await waitFor(() => expect(toast.error).toHaveBeenCalledWith("Please enter your business category."));
    expect(signup).not.toHaveBeenCalled();

    fireEvent.change(category, { target: { value: "Photography studio" } });
    submit();
    await waitFor(() => expect(signup).toHaveBeenCalledWith(expect.objectContaining({
      businessCategory: "Photography studio",
    })));
  });
});

describe("Contact", () => {
  it("shows no email address and no way to send one", async () => {
    answer([]);
    const { container } = render(<MemoryRouter><Contact /><MarketingFooter /><Support /></MemoryRouter>);
    await screen.findByText(/haven't submitted any/);
    expect(container.textContent).not.toMatch(/@/);
    expect(container.querySelector("a[href^='mailto:']")).toBeNull();
    // No documents exist, so the footer must not list any.
    expect(container.textContent).not.toMatch(/Terms|Privacy/);
    expect(screen.queryByRole("link", { name: "Admin" })).toBeNull();
  });
});

describe("Home", () => {
  it("does not ask visitors to sign up to view pricing", () => {
    render(<MemoryRouter><Home /></MemoryRouter>);
    expect(document.body.textContent).not.toContain("Plans and prices are shown in your account.");
    expect(screen.getByRole("link", { name: /Start 14-day trial/ })).toHaveAttribute("href", "/signup");
  });
});
