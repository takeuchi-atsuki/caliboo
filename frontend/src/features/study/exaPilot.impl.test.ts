import { afterEach, describe, expect, it, vi } from "vitest";

import { getExaPilot } from "./exaPilot";

afterEach(() => vi.unstubAllEnvs());

describe("Exaの接続先", () => {
  it("設定されていなければ従来の演習を使う", () => {
    vi.stubEnv("VITE_EXA_URL", "");
    expect(getExaPilot()).toEqual({ enabled: false, href: undefined });
  });

  it.each(["http://127.0.0.1:4174", "https://exa.example/path?prior=value#fragment"])(
    "設定先のルートに科目だけを渡す %s", (setting) => {
      vi.stubEnv("VITE_EXA_URL", setting);
      expect(getExaPilot()).toEqual({ enabled: true, href: new URL(setting).origin + "/?subject=A" });
    },
  );

  it.each(["invalid", "http://localhost:4174", "file:///file", "http://exa.example",
    "https://user@exa.example", "https://:secret@exa.example"])(
    "無効な接続先やCookieが共有されるホストへ移動しない %s", (setting) => {
      vi.stubEnv("VITE_EXA_URL", setting);
      expect(getExaPilot()).toEqual({ enabled: true, href: undefined });
    },
  );
});
