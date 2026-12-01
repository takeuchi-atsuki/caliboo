import { describe, expect, it, vi } from "vitest";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";

import { ReportPage } from "./ReportPage";
import { apiClient } from "../../lib/apiClient";

vi.mock("../../components/auth/AuthProvider", () => ({
  useAuth: () => ({ user: { id: 1 } }),
}));

vi.mock("../../components/layout/PageContainer", () => ({
  PageContainer: ({ children }: { children: ReactNode }) => children,
}));

vi.mock("../../lib/apiClient", () => ({ apiClient: { get: vi.fn() } }));

describe("ReportPage", () => {
  it("日報を選んだときだけ本文を読み込み、失敗してもダイアログで再試行できる", async () => {
    const get = vi.mocked(apiClient.get);
    get.mockResolvedValueOnce({
      history: [{ id: 5, date: "2026-11-28", mood: [] }],
      nextBeforeId: null,
    });
    get.mockRejectedValueOnce(new Error("network error"));
    get.mockResolvedValueOnce({
      date: "2026-11-28", keep: "選んだ日報の本文", problem: "", try: "", mood: [], moodComment: "",
    });

    const user = userEvent.setup();
    render(<ReportPage />);
    const dateButton = await screen.findByRole("button", { name: "2026-11-28の日報を開く" });
    expect(get.mock.calls).toEqual([["/api/report/history/page"]]);

    await user.click(dateButton);
    const dialog = screen.getByRole("dialog");
    await within(dialog).findByText("日報の本文を読み込めませんでした。");
    await user.click(within(dialog).getByRole("button", { name: "再試行" }));
    await within(dialog).findByText("選んだ日報の本文");
    expect(get.mock.calls.slice(1)).toEqual([["/api/report/history/5"], ["/api/report/history/5"]]);
  });
});
