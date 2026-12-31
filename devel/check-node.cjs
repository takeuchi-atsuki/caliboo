// frontend/package-lock.json の jsdom / vitest がサポートする Node.js。
const [major, minor, patch] = process.versions.node.split(".").map(Number);
const supported =
  (major === 22 && (minor > 22 || (minor === 22 && patch >= 2))) ||
  (major === 24 && minor >= 15) ||
  major >= 26;
if (!supported || (process.argv[2] && process.platform !== process.argv[2])) {
  console.error("Node.js 24.15+ (24.x) is recommended. Detected", process.version, process.platform);
  process.exit(1);
}
