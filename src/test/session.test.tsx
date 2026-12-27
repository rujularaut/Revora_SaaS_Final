import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { PhoneVerification, isSamePhone } from "@/components/PhoneVerification";
import { ProtectedRoute } from "@/components/auth/ProtectedRoute";
import { apiClient, markSession } from "@/lib/api";
import { AuthProvider, useAuth } from "@/lib/auth";

const answer = (status: number, body: unknown = {}) =>
  new Response(status === 204 ? null : JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
const respond = (status: number, body: unknown) => vi.fn().mockImplementation(async () => answer(status, body));

const PERSON = { id: 1, full_name: "Asha Rao", email: "a@example.com", role: "user" };
const MARK = "tickreply_session";

const State = () => {
  const { user, status, refreshUser, sessionReplaced, login, logout } = useAuth();
  return (
    <>
      <p>user:{user?.email ?? "none"}</p>
      <p>status:{status}</p>
      <button onClick={() => refreshUser()}>refresh</button>
      <button onClick={() => sessionReplaced()}>replace</button>
      <button onClick={() => login({ email: " A@example.com ", password: "secret-pass", rememberMe: false }).catch(() => undefined)}>login</button>
      <button onClick={() => logout()}>logout</button>
    </>
  );
};
const show = () => render(<AuthProvider><State /></AuthProvider>);

/** Answers by path; a function decides itself. */
const serve = (routes: Record<string, () => Response | Promise<Response>>) => {
  const mock = vi.fn(async (url: string, _init: RequestInit = {}) => routes[url.split("/api/v1")[1]]?.() ?? answer(404));
  vi.stubGlobal("fetch", mock);
  return mock;
};
const signedIn = async (routes: Record<string, () => Response | Promise<Response>> = {}) => {
  localStorage.setItem(MARK, "1");
  const mock = serve({ "/auth/me": () => answer(200, PERSON), ...routes });
  show();
  await screen.findByText("user:a@example.com");
  return mock;
};
const everythingStored = () => JSON.stringify([{ ...localStorage }, { ...sessionStorage }]);

beforeEach(() => {
  localStorage.clear();
  sessionStorage.clear();
  markSession(false);
});
afterEach(() => vi.unstubAllGlobals());

describe("session", () => {
  it("signs in without storing anything secret or personal", async () => {
    const mock = serve({ "/auth/login": () => answer(200, { user: PERSON }) });
    show();
    fireEvent.click(screen.getByText("login"));
    await screen.findByText("user:a@example.com");
    const init = mock.mock.calls[0][1];
    expect(init.credentials).toBe("include");
    expect(JSON.parse(init.body as string)).toEqual({ email: "a@example.com", password: "secret-pass", remember_me: false });
    expect(new Headers(init.headers).get("X-Requested-With")).toBe("TickReply");
    expect(new Headers(init.headers).has("Authorization")).toBe(false);
    expect(everythingStored()).not.toMatch(/example|Asha|secret|revora/);
    expect(localStorage.getItem(MARK)).toBeTruthy();
  });

  it("stays signed out after a wrong password, without claiming a session ended", async () => {
    serve({ "/auth/login": () => answer(401, { detail: "Incorrect" }) });
    show();
    await act(async () => { fireEvent.click(screen.getByText("login")); });
    expect(screen.getByText("user:none")).toBeInTheDocument();
    expect(localStorage.getItem(MARK)).toBeNull();
  });

  it("restores the session when the page is opened again", async () => {
    await signedIn();
    expect(screen.getByText("status:ready")).toBeInTheDocument();
  });

  it("removes sessions that older versions stored, and asks nothing for visitors", async () => {
    for (const storage of [localStorage, sessionStorage]) {
      storage.setItem("revora_token", "old");
      storage.setItem("revora_user", JSON.stringify(PERSON));
    }
    const mock = serve({});
    show();
    expect(screen.getByText("user:none")).toBeInTheDocument();
    expect(screen.getByText("status:ready")).toBeInTheDocument();
    expect(everythingStored()).toBe("[{},{}]");
    expect(mock).not.toHaveBeenCalled();
  });

  it("is signed out when the session expired while the page was closed", async () => {
    localStorage.setItem(MARK, "1");
    serve({ "/auth/me": () => answer(401) });
    show();
    expect(screen.getByText("status:checking")).toBeInTheDocument();
    await screen.findByText("status:ready");
    expect(screen.getByText("user:none")).toBeInTheDocument();
    expect(localStorage.getItem(MARK)).toBeNull();
  });

  it("keeps a successful login when an expired session check finishes late", async () => {
    localStorage.setItem(MARK, "1");
    let finishRestore!: (response: Response) => void;
    serve({
      "/auth/me": () => new Promise<Response>((resolve) => { finishRestore = resolve; }),
      "/auth/login": () => answer(200, { user: PERSON }),
    });
    show();
    await waitFor(() => expect(finishRestore).toBeTypeOf("function"));

    fireEvent.click(screen.getByText("login"));
    expect(await screen.findByText("user:a@example.com")).toBeInTheDocument();
    await act(async () => { finishRestore(answer(401)); });

    expect(screen.getByText("user:a@example.com")).toBeInTheDocument();
    expect(localStorage.getItem(MARK)).toBeTruthy();
  });

  it("signs out when the server rejects the session", async () => {
    await signedIn({ "/locations": () => answer(401, { detail: "Your session has ended." }) });
    await act(async () => { await apiClient("/locations").catch(() => undefined); });
    await screen.findByText("user:none");
    expect(localStorage.getItem(MARK)).toBeNull();
  });

  it("stays signed in when the network fails", async () => {
    let online = true;
    await signedIn({ "/auth/me": () => { if (online) return answer(200, PERSON); throw new TypeError("offline"); } });
    online = false;
    await act(async () => { fireEvent.click(screen.getByText("refresh")); });
    expect(screen.getByText("user:a@example.com")).toBeInTheDocument();
  });

  it("keeps a newer session when an old request is rejected late", async () => {
    let late!: (r: Response) => void;
    await signedIn({ "/locations": () => new Promise<Response>((r) => { late = r; }) });
    const request = apiClient("/locations").catch(() => undefined);
    fireEvent.click(screen.getByText("replace"));
    await act(async () => { late(answer(401)); await request; });
    expect(screen.getByText("user:a@example.com")).toBeInTheDocument();
  });

  it("ends the session on the server when signing out", async () => {
    const mock = await signedIn({ "/auth/logout": () => answer(204) });
    await act(async () => { fireEvent.click(screen.getByText("logout")); });
    await screen.findByText("user:none");
    expect(mock.mock.calls.at(-1)![1].method).toBe("POST");
    expect(localStorage.getItem(MARK)).toBeNull();
  });

  it("does not claim to be signed out when the server could not be reached", async () => {
    await signedIn({ "/auth/logout": () => { throw new TypeError("offline"); } });
    await act(async () => { fireEvent.click(screen.getByText("logout")); });
    expect(screen.getByText("user:a@example.com")).toBeInTheDocument();
    expect(localStorage.getItem(MARK)).toBeTruthy();
  });

  it("follows a sign-out and a sign-in in another tab", async () => {
    let person = PERSON;
    await signedIn({ "/auth/me": () => answer(200, person) });
    localStorage.removeItem(MARK);
    act(() => { window.dispatchEvent(new StorageEvent("storage", { key: MARK })); });
    expect(screen.getByText("user:none")).toBeInTheDocument();
    person = { ...PERSON, id: 2, email: "b@example.com" };
    localStorage.setItem(MARK, "2");
    act(() => { window.dispatchEvent(new StorageEvent("storage", { key: MARK })); });
    expect(await screen.findByText("user:b@example.com")).toBeInTheDocument();
  });
});

describe("ProtectedRoute", () => {
  const open = (path: string) =>
    render(
      <AuthProvider>
        <MemoryRouter initialEntries={[path]}>
          <Routes>
            <Route path="/app" element={<ProtectedRoute allowedRoles={["user", "admin"]}><p>dashboard</p></ProtectedRoute>} />
            <Route path="/admin" element={<ProtectedRoute allowedRoles={["admin"]}><p>admin area</p></ProtectedRoute>} />
            <Route path="/login" element={<ProtectedRoute publicOnly><p>login page</p></ProtectedRoute>} />
          </Routes>
        </MemoryRouter>
      </AuthProvider>,
    );

  it("shows neither page until the server has answered", async () => {
    localStorage.setItem(MARK, "1");
    let reply!: (r: Response) => void;
    serve({ "/auth/me": () => new Promise<Response>((r) => { reply = r; }) });
    open("/app");
    expect(screen.queryByText("dashboard")).toBeNull();
    expect(screen.queryByText("login page")).toBeNull();
    await act(async () => reply(answer(200, PERSON)));
    expect(await screen.findByText("dashboard")).toBeInTheDocument();
  });

  it("sends visitors to the login page, and signed-in users away from it", async () => {
    serve({ "/auth/me": () => answer(200, PERSON) });
    open("/app").unmount();
    open("/app");
    expect(screen.getByText("login page")).toBeInTheDocument();
    localStorage.setItem(MARK, "1");
    open("/login");
    expect(await screen.findByText("dashboard")).toBeInTheDocument();
  });

  it("keeps ordinary users out of the admin area", async () => {
    localStorage.setItem(MARK, "1");
    serve({ "/auth/me": () => answer(200, PERSON) });
    open("/admin");
    expect(await screen.findByText("dashboard")).toBeInTheDocument();
    expect(screen.queryByText("admin area")).toBeNull();
  });

  it("offers to try again when the server cannot be reached", async () => {
    localStorage.setItem(MARK, "1");
    let online = false;
    serve({ "/auth/me": () => { if (online) return answer(200, PERSON); throw new TypeError("offline"); } });
    open("/app");
    expect(await screen.findByText(/You have not been signed out/)).toBeInTheDocument();
    online = true;
    fireEvent.click(screen.getByText("Try again"));
    expect(await screen.findByText("dashboard")).toBeInTheDocument();
  });
});

describe("PhoneVerification", () => {
  it("only reports a number as verified after the server confirms the code", async () => {
    const onVerified = vi.fn();
    vi.stubGlobal("fetch", respond(200, { message: "Code requested." }));
    render(<PhoneVerification phone="+14155550100" onVerified={onVerified} />);
    fireEvent.click(screen.getByText("Send code"));
    const input = await screen.findByLabelText("Verification code");
    fireEvent.change(input, { target: { value: "123456" } });

    vi.stubGlobal("fetch", respond(400, { detail: "Wrong code" }));
    await act(async () => { fireEvent.click(screen.getByText("Verify")); });
    expect(onVerified).not.toHaveBeenCalled();

    vi.stubGlobal("fetch", respond(200, { phone_verification_token: "proof" }));
    await act(async () => { fireEvent.click(screen.getByText("Verify")); });
    await waitFor(() => expect(onVerified).toHaveBeenCalledWith("proof"));
  });

  it("compares numbers by digits", () => {
    expect(isSamePhone("+91 98765-43210", "+919876543210")).toBe(true);
    expect(isSamePhone("+91 98765-43210", "+919876543211")).toBe(false);
  });
});
