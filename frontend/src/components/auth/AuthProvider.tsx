import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import type { ReactNode } from "react";

import { apiClient, ApiError, setExpectedUserId, setUnauthorizedHandler } from "../../lib/apiClient";
import { clearAutosave } from "../../features/report/reportAutosave";
import { clearWorkspaces } from "../../features/assignment/workspaceStorage";
import type { CurrentUser } from "../../lib/types";

export type UserRole = "member" | "admin";

export const ROLE_LABEL: Record<UserRole, string> = {
  member: "新入社員",
  admin: "講師",
};

export type AuthStatus = "loading" | "authenticated" | "unauthenticated";
type LogoutStatus = "idle" | "pending" | "error";

interface AuthContextValue {
  status: AuthStatus;
  user: CurrentUser | null;
  /** 直近の未ログイン状態が、利用者自身のログアウト操作によるものか(セッション切れ・初回表示ではfalse) */
  loggedOutByUser: boolean;
  logoutStatus: LogoutStatus;
  login: (loginId: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  sessionRevoked: () => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);
const SESSION_CHANGE_KEY = "caliboo.session-change";

function notifySessionChange() {
  try {
    // 通知だけを共有し、Cookieや利用者情報をlocalStorageに保存しない。
    localStorage.setItem(SESSION_CHANGE_KEY, String(Math.random()));
  } catch {
    // ストレージが使えない場合も、タブの再表示時にサーバーへ問い合わせる。
  }
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used within AuthProvider");
  }
  return ctx;
}

/**
 * !NOTE: マウント時に`GET /api/auth/me`でログイン状態を確認し、`apiClient`の401ハンドラも
 *        ここで登録する。以後どのAPIが401を返しても(`/api/auth/*`自体は除く)未ログイン状態へ
 *        戻すことで、セッション期限切れ・Cookie削除後の操作を`/login`へ確実に戻す。
 */
export function AuthProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<AuthStatus>("loading");
  const [user, setUser] = useState<CurrentUser | null>(null);
  const [loggedOutByUser, setLoggedOutByUser] = useState(false);
  const [logoutStatus, setLogoutStatus] = useState<LogoutStatus>("idle");
  const sessionRevision = useRef(0);
  const activeUserId = useRef<number | null>(null);
  const foregroundCheck = useRef<number | undefined>(undefined);

  const applyUser = useCallback((next: CurrentUser | null) => {
    const nextId = next?.id ?? null;
    if (activeUserId.current !== nextId) setLogoutStatus("idle");
    if (activeUserId.current !== null && activeUserId.current !== nextId) clearWorkspaces();
    activeUserId.current = nextId;
    setExpectedUserId(nextId);
    setUser(next);
    setStatus(next ? "authenticated" : "unauthenticated");
  }, []);

  // !NOTE: 後から返る古い /me が、新しいログイン・ログアウトを上書きしないようにする。
  const refresh = useCallback(async (hidePrevious: boolean) => {
    if (!hidePrevious && foregroundCheck.current !== undefined) return;
    const revision = ++sessionRevision.current;
    if (hidePrevious) {
      foregroundCheck.current = revision;
      setStatus("loading");
      setExpectedUserId(null);
    }
    try {
      const next = await apiClient.get<CurrentUser>("/api/auth/me");
      if (revision === sessionRevision.current) {
        setLoggedOutByUser(false);
        applyUser(next);
      }
    } catch (error) {
      if (revision === sessionRevision.current &&
          (hidePrevious || error instanceof ApiError && error.status === 401)) {
        applyUser(null);
      }
    } finally {
      if (foregroundCheck.current === revision) foregroundCheck.current = undefined;
    }
  }, [applyUser]);

  useEffect(() => {
    const sessionChanged = () => {
      setLoggedOutByUser(true);
      void refresh(true);
    };
    const onStorage = (event: StorageEvent) => {
      if (event.key === SESSION_CHANGE_KEY) sessionChanged();
    };
    const onVisible = () => {
      if (!document.hidden) void refresh(false);
    };
    void refresh(true);
    window.addEventListener("storage", onStorage);
    document.addEventListener("visibilitychange", onVisible);
    setUnauthorizedHandler((accountChanged) => {
      if (accountChanged) {
        sessionChanged();
        return;
      }
      ++sessionRevision.current;
      applyUser(null);
    });
    return () => {
      ++sessionRevision.current;
      setUnauthorizedHandler(null);
      setExpectedUserId(null);
      window.removeEventListener("storage", onStorage);
      document.removeEventListener("visibilitychange", onVisible);
    };
  }, [applyUser, refresh]);

  const login = useCallback(async (loginId: string, password: string) => {
    const data = await apiClient.post<CurrentUser>("/api/auth/login", { loginId, password });
    ++sessionRevision.current;
    applyUser(data);
    setLoggedOutByUser(false);
    notifySessionChange();
  }, [applyUser]);

  const sessionRevoked = useCallback(() => {
    ++sessionRevision.current;
    if (activeUserId.current !== null) clearAutosave(activeUserId.current);
    applyUser(null);
    setLoggedOutByUser(true);
    notifySessionChange();
  }, [applyUser]);

  const logout = useCallback(async () => {
    const owner = activeUserId.current;
    setLogoutStatus("pending");
    try {
      await apiClient.post<void>("/api/auth/logout", undefined);
      if (activeUserId.current === owner) {
        sessionRevoked();
      } else {
        // 応答待ちの間に利用者が変わった場合は、新しい画面の下書きを保持して本人を再確認する。
        notifySessionChange();
        await refresh(false);
      }
    } catch {
      if (activeUserId.current === owner) setLogoutStatus("error");
    }
  }, [refresh, sessionRevoked]);

  const value = useMemo(
    () => ({ status, user, loggedOutByUser, logoutStatus, login, logout, sessionRevoked }),
    [status, user, loggedOutByUser, logoutStatus, login, logout, sessionRevoked],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
