export function getExaPilot() {
  const setting: string | undefined = import.meta.env.VITE_EXA_URL?.trim();
  if (!setting) return { enabled: false, href: undefined };

  // !NOTE: Cookieの送信先はポートで分離されない。Calibooとは別のホスト名を使う。
  let destination: URL;
  try {
    destination = new URL(setting);
  } catch {
    return { enabled: true, href: undefined };
  }
  const local = ["localhost", "127.0.0.1", "[::1]"].includes(destination.hostname);
  if ((destination.protocol !== "https:" && !(local && destination.protocol === "http:")) ||
      destination.hostname === window.location.hostname || destination.username || destination.password) {
    return { enabled: true, href: undefined };
  }
  const link = new URL("/", destination.origin);
  link.searchParams.set("subject", "A");
  return { enabled: true, href: link.href };
}
