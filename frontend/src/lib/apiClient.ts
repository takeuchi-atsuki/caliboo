export class ApiError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

type UnauthorizedHandler = (accountChanged?: boolean) => void;

let unauthorizedHandler: UnauthorizedHandler | null = null;
let expectedUserId: number | null = null;
let accountRevision = 0;

export function setExpectedUserId(userId: number | null): void {
  if (expectedUserId !== userId) accountRevision++;
  expectedUserId = userId;
}

const AUTH_PATH_PREFIX = "/api/auth/";

/**
 * !NOTE: AuthProviderが401を検知して未ログイン状態(`/login`)へ戻すためのフック。
 *        `/api/auth/`配下(ログイン自体の失敗等)はここでは対象外にしている。
 *        ログイン失敗はLoginPageが専用のエラーメッセージを表示するため、
 *        401ハンドラによる強制遷移と表示が競合しないようにするため。
 */
export function setUnauthorizedHandler(handler: UnauthorizedHandler | null): void {
  unauthorizedHandler = handler;
}

async function request<T>(path: string, init?: RequestInit, ownerUserId?: number): Promise<T> {
  const isProtected = !path.startsWith(AUTH_PATH_PREFIX) || path === "/api/auth/change-password";
  const revisionAtStart = accountRevision;
  const userAtStart = ownerUserId ?? expectedUserId;
  if (isProtected && userAtStart !== expectedUserId) {
    throw new ApiError(412, "Signed-in user changed before request");
  }
  const headers: Record<string, string> = { "Content-Type": "application/json" };
  if (isProtected) headers["X-Caliboo-User-Id"] = String(userAtStart ?? 0);
  const response = await fetch(path, {
    headers,
    credentials: "same-origin",
    ...(path === "/api/auth/me" && { cache: "no-store" }),
    ...init,
  });
  if (!response.ok) {
    if (response.status === 412 && isProtected && revisionAtStart === accountRevision) {
      unauthorizedHandler?.(true);
    } else if (response.status === 401 && !path.startsWith(AUTH_PATH_PREFIX) && revisionAtStart === accountRevision) {
      unauthorizedHandler?.();
    }
    throw new ApiError(response.status, `API request failed: ${init?.method ?? "GET"} ${path} (${response.status})`);
  }
  const result = response.status === 204 ? undefined : await response.json();
  if (isProtected && revisionAtStart !== accountRevision) {
    // 旧画面の完了処理で、新しい利用者の下書きや表示を上書きしない。
    throw new ApiError(412, "Signed-in user changed during request");
  }
  return result as T;
}

export const apiClient = {
  get: <T>(path: string) => request<T>(path),
  post: <T>(path: string, body: unknown, ownerUserId?: number) =>
    request<T>(path, { method: "POST", body: JSON.stringify(body) }, ownerUserId),
  del: (path: string) => request<void>(path, { method: "DELETE" }),
};
