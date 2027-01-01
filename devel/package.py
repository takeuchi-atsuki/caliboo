"""Gitの追跡対象または前回の配布目録から、検査済みのソースZIPを作る。"""

import argparse
from datetime import date
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import posixpath
import re
import subprocess
from tempfile import NamedTemporaryFile
from urllib.parse import urlsplit
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo


ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ".caliboo-sources.json"
DIRECTORIES = {
    ".codex", ".devcontainer", ".github", "backend", "frontend", "docs", "devel", "deploy",
}
TOP_LEVEL = {
    "AGENTS.md", "BACKLOG.md", "CHANGELOG.md", "README.md", ".dockerignore",
    ".gitattributes", ".gitignore",
}
SERVER_FILES = {
    "compose-vars", "compose.server.yaml", "compose.server-tls.yaml", "shared-access.sql",
    "server.Dockerfile", "server.Dockerfile.dockerignore", "README.server.md",
    "server/init.sql", "server/start.sh", "server/pg_hba.conf", "server/pg_hba-tls.conf",
}
REQUIRED = TOP_LEVEL | {f"deploy/docker/{name}" for name in SERVER_FILES} | {
    ".codex/skills/caliboo-strength-run/scripts/jobs.py",
    ".github/workflows/ci.yaml",
    "backend/pyproject.toml", "backend/constraints.txt", "backend/alembic.ini",
    "backend/src/caliboo_api/main.py", "backend/src/caliboo_api/migrate.py",
    "backend/src/caliboo_api/import_sqlite.py", "backend/src/caliboo_api/migrations/env.py",
    "backend/src/caliboo_api/migrations/versions/0001_core.py",
    "frontend/index.html", "frontend/package.json", "frontend/package-lock.json",
    "frontend/vite.config.ts", "docs/installation.md", "docs/database.md",
    "deploy/docker/backend.Dockerfile", "deploy/docker/frontend.Dockerfile",
    "deploy/docker/compose.yaml", "deploy/docker/compose.shared.yaml",
    "deploy/docker/init.sql", "deploy/docker/nginx.conf", "deploy/docker/compose.tls-test.yaml",
    "devel/ci-backend.sh", "devel/ci_migrate.py", "devel/ci_shared.py",
    "devel/ci_shared_client.py",
    "devel/snapshot_sqlite.py",
    "devel/caliboo.ps1", "devel/caliboo.sh", "devel/package.py", "devel/check-node.cjs",
    "devel/setup.sh", "devel/windows/setup-windows.sh", "devel/dev-server.sh",
    "devel/windows/dev-server-windows.sh", "devel/smoke.py",
    "deploy/docker/compose.smoke.yaml", "deploy/docker/smoke/Dockerfile",
    "deploy/docker/smoke/package.json", "deploy/docker/smoke/package-lock.json",
    "deploy/docker/smoke/report.mjs",
}
# 外部通信の履歴、スクリーンショット等は含めず、合成サンプルの入力だけを配布する。
EXAMPLES = {
    "devel/poc_takeuchi/trace/report_payload.json",
    "devel/poc_takeuchi/trace/diary_input.json",
}
EXCLUDED = {
    ".git", ".venv", ".pytest_cache", ".mypy_cache", ".temp", ".vscode", "public",
    "node_modules", "build", "dist", "coverage", "var", "__pycache__", "release",
    "ssh_config", "settings.local.json", ".npmrc", "id_rsa", "id_ed25519", "secrets",
}


def allowed(name: str) -> bool:
    path = PurePosixPath(name)
    if (not path.parts or path.is_absolute() or ".." in path.parts or path.as_posix() != name
            or "\\" in name or ":" in name or any(ord(c) < 32 for c in name)):
        raise ValueError("不正な配布パスです")
    if name not in TOP_LEVEL and path.parts[0] not in DIRECTORIES:
        return False
    if "trace" in path.parts and name not in EXAMPLES:
        return False
    for part in path.parts:
        part = part.casefold()
        if (part in EXCLUDED or part.startswith((".env", ".coverage"))
                or part.endswith((".egg-info", ".local", ".pyc", ".tsbuildinfo", ".log",
                                  ".key", ".pem", ".crt", ".p12", ".pfx", ".dump", ".bak", ".zip"))
                or ".sqlite" in part or ".db" in part):
            return False
    return True


def files(root: Path) -> list[str]:
    if (root / ".git").exists():
        listing = subprocess.check_output(["git", "ls-files", "--cached", "-z"], cwd=root)
        names = listing.decode("utf-8").split("\0")[:-1]
    else:
        # 配布先ではGitがなくても、配布されたファイルだけを再梱包できる。
        names = list(json.loads((root / MANIFEST).read_text(encoding="utf-8")))
    included = sorted(name for name in names if allowed(name))
    missing = REQUIRED - set(included)
    if missing:
        raise ValueError(f"必須ファイルがありません {sorted(missing)}")
    if len(included) != len({name.casefold() for name in included}):
        raise ValueError("大文字・小文字を区別しない環境で重複するパスがあります")
    for name in included:
        path = root
        for part in PurePosixPath(name).parts:
            path = path / part
            if path.is_symlink() or path.is_junction():
                raise ValueError(f"リンクを配布できません {name}")
        if not path.is_file():
            raise FileNotFoundError(name)
    return included


def distribution_content(root: Path, name: str) -> bytes:
    content = (root / name).read_bytes()
    if not name.endswith(".md"):
        return content
    # 配布対象外の過去の証跡は、当時の公開リビジョンへのリンクにする。
    history = ("https://github.com/takeuchi-atsuki/caliboo/blob/"
               "118a87e4ab6a9f2f1d28c57ae0cc1306b9ce4c81/")

    def trace(match: re.Match[str]) -> str:
        link = urlsplit(match[2])
        if link.scheme or link.netloc:
            return match[0]
        target = posixpath.normpath(posixpath.join(posixpath.dirname(name), match[2]))
        if (target.startswith("devel/poc_takeuchi/") and "/trace/" in target
                and target not in EXAMPLES):
            return f"[{match[1]}]({history}{target})"
        return match[0]

    source = re.sub(r"!?\[([^\]]+)\]\(([^)\s]*trace/[^)\s]+)\)", trace, content.decode("utf-8"))
    return source.encode("utf-8")


def add_file(package: ZipFile, name: str, content: bytes) -> None:
    # Windows から作った ZIP を macOS で展開しても、DB コンテナが init.sql を読める。
    entry = ZipInfo(name)
    entry.create_system = 3
    entry.external_attr = (0o100755 if name.endswith(".sh") else 0o100644) << 16
    package.writestr(entry, content, compress_type=ZIP_DEFLATED)


def verify(archive: Path, *, server_only: bool = False) -> None:
    prefix = "Caliboo-Server/" if server_only else "Caliboo/"
    with ZipFile(archive) as package:
        if prefix + MANIFEST not in package.namelist():
            raise ValueError("指定した配布対象の目録がありません")
        manifest = json.loads(package.read(prefix + MANIFEST))
        if not isinstance(manifest, dict):
            raise ValueError("ZIPの目録形式が正しくありません")
        expected = sorted([prefix + name for name in [*manifest, MANIFEST]])
        complete = set(manifest) == SERVER_FILES if server_only else REQUIRED.issubset(manifest)
        if sorted(package.namelist()) != expected or not complete:
            raise ValueError("ZIPのファイル一覧が一致しません")
        for name, digest in manifest.items():
            source = "deploy/docker/" + name if server_only else name
            if (not allowed(source)
                    or hashlib.sha256(package.read(prefix + name)).hexdigest() != digest):
                raise ValueError(f"ZIP内容の検査に失敗しました {name}")


def build(root: Path = ROOT, *, server_only: bool = False) -> Path:
    paths = files(root)
    folder = "Caliboo-Server" if server_only else "Caliboo"
    if server_only:
        # サーバーには初期化用の明示したファイルだけを配布する。
        paths = sorted(SERVER_FILES)
    directory = root / "release"
    if directory.is_symlink() or directory.is_junction():
        raise ValueError("出力先にリンクは使用できません")
    directory.mkdir(exist_ok=True)
    output = directory / f"{date.today():%Y%m%d}_{folder}.zip"
    with NamedTemporaryFile(dir=directory, suffix=".tmp", delete=False) as temp:
        staging = Path(temp.name)
    try:
        hashes = {}
        with ZipFile(staging, "w", compression=ZIP_DEFLATED) as package:
            for name in paths:
                source = "deploy/docker/" + name if server_only else name
                content = distribution_content(root, source)
                hashes[name] = hashlib.sha256(content).hexdigest()
                add_file(package, f"{folder}/{name}", content)
            data = (json.dumps(hashes, indent=2) + "\n").encode("utf-8")
            add_file(package, f"{folder}/{MANIFEST}", data)
        verify(staging, server_only=server_only)
        # !NOTE: 検査が完了した同一ファイルシステム上のZIPだけで前回の正常版を置換する。
        os.replace(staging, output)
    finally:
        staging.unlink(missing_ok=True)
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--server", action="store_true", help="共有 PostgreSQL 用 ZIP だけを作成")
    print(build(server_only=parser.parse_args().server))
