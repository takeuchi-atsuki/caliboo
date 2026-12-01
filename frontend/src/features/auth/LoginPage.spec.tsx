import { describe, it, expect, vi, afterEach } from "vitest";
import { render, screen, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";

import { LoginPage } from "./LoginPage";
import wordmark from "../../assets/brand/caliboo-wordmark.svg";
import { useAuth } from "../../components/auth/AuthProvider";
import type { CurrentUser } from "../../lib/types";

vi.mock("../../components/auth/AuthProvider", () => ({
  useAuth: vi.fn(),
}));

const mockedUseAuth = vi.mocked(useAuth);

const member: CurrentUser = { id: 1, loginId: "yuki", displayName: "ユウキ", role: "member" };

function authValue(status: "loading" | "authenticated" | "unauthenticated") {
  return {
    status,
    user: status === "authenticated" ? member : null,
    loggedOutByUser: false,
    logoutStatus: "idle" as const,
    login: vi.fn(),
    logout: vi.fn(),
    sessionRevoked: vi.fn(),
  };
}

function LocationProbe() {
  const location = useLocation();
  return <span data-testid="location">{`${location.pathname}${location.search}${location.hash}`}</span>;
}

function renderWithFrom(from?: { pathname: string; search?: string; hash?: string }) {
  return render(
    <MemoryRouter initialEntries={[{ pathname: "/login", state: from ? { from } : undefined }]}>
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route path="/home" element={<LocationProbe />} />
        <Route path="/assignment/1" element={<LocationProbe />} />
      </Routes>
    </MemoryRouter>,
  );
}

describe("LoginPage", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("authenticatedのとき、state.fromのクエリ文字列・ハッシュを含めて元の画面へ遷移する", () => {
    mockedUseAuth.mockReturnValue(authValue("authenticated"));

    renderWithFrom({ pathname: "/assignment/1", search: "?tab=review", hash: "#top" });

    expect(screen.getByTestId("location").textContent).toBe("/assignment/1?tab=review#top");
  });

  it("state.fromが無いとき、authenticatedなら/homeへ遷移する", () => {
    mockedUseAuth.mockReturnValue(authValue("authenticated"));

    renderWithFrom(undefined);

    expect(screen.getByTestId("location").textContent).toBe("/home");
  });

  it("unauthenticatedのときはログインフォームを表示する", () => {
    mockedUseAuth.mockReturnValue(authValue("unauthenticated"));

    renderWithFrom({ pathname: "/assignment/1" });

    expect(screen.getByText("ログインして始めよう")).toBeInTheDocument();
  });

  it("ログイン画面のh1は公式ワードマークの読み上げ名を持つ", () => {
    mockedUseAuth.mockReturnValue(authValue("unauthenticated"));
    renderWithFrom();

    const heading = screen.getByRole("heading", { level: 1, name: "Caliboo（キャリブー）" });
    expect(screen.getAllByRole("heading", { level: 1 })).toEqual([heading]);
    expect(within(heading).getByRole("img", { name: "Caliboo（キャリブー）" })).toHaveAttribute("src", wordmark);
    expect(screen.getByLabelText("ログインID")).toBeInTheDocument();
    expect(screen.getByLabelText("パスワード")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "ログイン" })).toBeDisabled();
    expect(screen.getByRole("link", { name: "パスワードを忘れた場合" })).toHaveAttribute("href", "/password/reset");
  });
});

it("試行制限を専用メッセージで表示する", async () => {
  const { fireEvent } = await import("@testing-library/react");
  const { ApiError } = await import("../../lib/apiClient");
  const auth = authValue("unauthenticated");
  auth.login.mockRejectedValue(new ApiError(429, "limited"));
  mockedUseAuth.mockReturnValue(auth);
  renderWithFrom();
  fireEvent.change(screen.getByLabelText("ログインID"), { target: { value: "yuki" } });
  fireEvent.change(screen.getByLabelText("パスワード"), { target: { value: "password" } });
  fireEvent.click(screen.getByRole("button", { name: "ログイン" }));
  expect(await screen.findByText(/最大15分/)).toBeInTheDocument();
});
