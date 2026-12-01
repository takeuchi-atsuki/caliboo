import { describe, it, expect, vi, afterEach } from "vitest";

import { apiClient, ApiError, setExpectedUserId, setUnauthorizedHandler } from "./apiClient";

function mockFetchResponse(options: { ok: boolean; status: number; json?: () => Promise<unknown> }) {
  const { ok, status, json } = options;
  return vi.fn().mockResolvedValue({
    ok,
    status,
    json: json ?? (async () => ({})),
  });
}

describe("apiClient", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    setUnauthorizedHandler(null);
    setExpectedUserId(null);
  });

  it("get(path) が相対パス・Content-Type・credentials:same-originでfetchを呼び、レスポンスJSONを返す", async () => {
    const responseBody = { message: "ok" };
    const fetchMock = mockFetchResponse({ ok: true, status: 200, json: async () => responseBody });
    vi.stubGlobal("fetch", fetchMock);

    const result = await apiClient.get<typeof responseBody>("/api/path");

    expect(fetchMock).toHaveBeenCalledWith("/api/path", {
      headers: { "Content-Type": "application/json", "X-Caliboo-User-Id": "0" },
      credentials: "same-origin",
    });
    expect(result).toEqual(responseBody);
  });

  it("post(path, body) がPOSTメソッド・JSON化されたbody・credentialsでfetchを呼ぶ", async () => {
    const responseBody = { id: "1" };
    const fetchMock = mockFetchResponse({ ok: true, status: 200, json: async () => responseBody });
    vi.stubGlobal("fetch", fetchMock);
    const requestBody = { foo: "bar" };

    const result = await apiClient.post<typeof responseBody>("/api/path", requestBody);

    expect(fetchMock).toHaveBeenCalledWith("/api/path", {
      headers: { "Content-Type": "application/json", "X-Caliboo-User-Id": "0" },
      credentials: "same-origin",
      method: "POST",
      body: JSON.stringify(requestBody),
    });
    expect(result).toEqual(responseBody);
  });

  it("del(path) がDELETEメソッド・credentialsでfetchを呼ぶ", async () => {
    const fetchMock = mockFetchResponse({ ok: true, status: 204 });
    vi.stubGlobal("fetch", fetchMock);

    await apiClient.del("/api/path/1");

    expect(fetchMock).toHaveBeenCalledWith("/api/path/1", {
      headers: { "Content-Type": "application/json", "X-Caliboo-User-Id": "0" },
      credentials: "same-origin",
      method: "DELETE",
    });
  });

  it("レスポンスが204の場合、undefinedを返す", async () => {
    const jsonFn = vi.fn().mockResolvedValue({ unexpected: true });
    const fetchMock = mockFetchResponse({ ok: true, status: 204, json: jsonFn });
    vi.stubGlobal("fetch", fetchMock);

    const result = await apiClient.get("/api/path");

    expect(result).toBeUndefined();
    expect(jsonFn).not.toHaveBeenCalled();
  });

  it("表示中の利用者IDを送り、利用者が変更済みの応答で認証を再確認する", async () => {
    const fetchMock = mockFetchResponse({ ok: false, status: 412 });
    vi.stubGlobal("fetch", fetchMock);
    setExpectedUserId(27);
    const handler = vi.fn();
    setUnauthorizedHandler(handler);
    await expect(apiClient.post("/api/report", {})).rejects.toBeInstanceOf(ApiError);
    expect(fetchMock.mock.calls[0][1].headers["X-Caliboo-User-Id"]).toBe("27");
    expect(handler).toHaveBeenCalledWith(true);
  });

  it("本人確認ではキャッシュを使用せず、切り替え前の利用者を指定しない", async () => {
    const fetchMock = mockFetchResponse({ ok: true, status: 200 });
    setExpectedUserId(27);
    vi.stubGlobal("fetch", fetchMock);
    await apiClient.get("/api/auth/me");
    expect(fetchMock).toHaveBeenCalledWith("/api/auth/me", {
      cache: "no-store", credentials: "same-origin", headers: { "Content-Type": "application/json" },
    });
  });

  it("別の利用者に切り替えた後は以前の保存結果を画面へ返さない", async () => {
    let resolveBody!: (value: unknown) => void;
    const fetchMock = mockFetchResponse({
      ok: true, status: 200, json: () => new Promise((resolve) => { resolveBody = resolve; }),
    });
    vi.stubGlobal("fetch", fetchMock);
    setExpectedUserId(27);
    const saving = apiClient.post("/api/report", {});
    await vi.waitFor(() => expect(resolveBody).toBeTypeOf("function"));
    setExpectedUserId(28);
    resolveBody({ saved: true });
    await expect(saving).rejects.toMatchObject({ status: 412 });
  });

  it("フォームの所有者と画面の利用者が異なれば送信前に保存を中止する", async () => {
    const fetchMock = mockFetchResponse({ ok: true, status: 200 });
    vi.stubGlobal("fetch", fetchMock);
    setExpectedUserId(28);
    await expect(apiClient.post("/api/report", {}, 27)).rejects.toMatchObject({ status: 412 });
    expect(fetchMock).not.toHaveBeenCalled();
    await apiClient.post("/api/report", {}, 28);
    expect(fetchMock.mock.calls[0][1].headers["X-Caliboo-User-Id"]).toBe("28");
  });

  it("レスポンスが非2xx(404)の場合、statusを持つApiErrorをthrowする(getはmethod表示がGET)", async () => {
    const fetchMock = mockFetchResponse({ ok: false, status: 404 });
    vi.stubGlobal("fetch", fetchMock);

    const error: unknown = await apiClient.get("/api/not-found").catch((e: unknown) => e);

    expect(error).toBeInstanceOf(ApiError);
    expect((error as ApiError).status).toBe(404);
    expect((error as ApiError).message).toBe("API request failed: GET /api/not-found (404)");
  });

  it("レスポンスが非2xx(500)の場合、statusを持つApiErrorをthrowする", async () => {
    const fetchMock = mockFetchResponse({ ok: false, status: 500 });
    vi.stubGlobal("fetch", fetchMock);

    const error: unknown = await apiClient.post("/api/path", { foo: "bar" }).catch((e: unknown) => e);

    expect(error).toBeInstanceOf(ApiError);
    expect((error as ApiError).status).toBe(500);
    expect((error as ApiError).message).toBe("API request failed: POST /api/path (500)");
  });

  it("401を受けた場合、登録済みの401ハンドラを呼ぶ", async () => {
    const fetchMock = mockFetchResponse({ ok: false, status: 401 });
    vi.stubGlobal("fetch", fetchMock);
    const handler = vi.fn();
    setUnauthorizedHandler(handler);

    await expect(apiClient.get("/api/assignments")).rejects.toBeInstanceOf(ApiError);

    expect(handler).toHaveBeenCalledTimes(1);
  });

  it("401でもパスが/api/auth/で始まる場合はハンドラを呼ばない(ログイン失敗表示と競合させないため)", async () => {
    const fetchMock = mockFetchResponse({ ok: false, status: 401 });
    vi.stubGlobal("fetch", fetchMock);
    const handler = vi.fn();
    setUnauthorizedHandler(handler);

    await expect(
      apiClient.post("/api/auth/login", { loginId: "x", password: "y" }),
    ).rejects.toBeInstanceOf(ApiError);

    expect(handler).not.toHaveBeenCalled();
  });

  it("ハンドラ未設定の場合でも401はApiErrorとしてthrowされるだけで、呼び出し自体は例外にならない", async () => {
    const fetchMock = mockFetchResponse({ ok: false, status: 401 });
    vi.stubGlobal("fetch", fetchMock);

    const error: unknown = await apiClient.get("/api/assignments").catch((e: unknown) => e);

    expect(error).toBeInstanceOf(ApiError);
    expect((error as ApiError).status).toBe(401);
  });
});
