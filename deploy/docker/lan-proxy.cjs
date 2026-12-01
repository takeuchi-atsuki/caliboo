// このPCのLANから、ループバック専用のCompose環境へ接続する。
const net = require("node:net");

const server = net.createServer((client) => {
  // !NOTE: 既知の開発用アカウントを使うため、現在のLAN以外からは受け付けない。
  if (!client.remoteAddress?.startsWith("192.168.1.")) {
    client.destroy();
    return;
  }

  const upstream = net.createConnection({ host: "127.0.0.1", port: 8080 });
  client.on("error", () => upstream.destroy());
  upstream.on("error", () => client.destroy());
  client.pipe(upstream);
  upstream.pipe(client);
});

server.listen(8081, "0.0.0.0");
