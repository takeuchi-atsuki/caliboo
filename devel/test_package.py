"""配布可否・必須入力・圧縮処理失敗時の旧版保全を実ファイルで確認する。"""

import json
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, mock
from zipfile import ZipFile

from package import MANIFEST, REQUIRED, SERVER_FILES, allowed, build, verify
from snapshot_sqlite import backup


class DistributionTests(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root / MANIFEST).write_text(json.dumps(sorted(REQUIRED)), encoding="utf-8")
        for name in REQUIRED:
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(name, encoding="utf-8")

    def test_sensitive_inputs_are_excluded(self):
        for path in ("backend/var/old.db", "frontend/.env.local", "frontend/public/dummy",
                     ".devcontainer/ssh_config", "devel/log.sqlite3", "docs/local.key",
                     "backend/.venv/a.py", "devel/poc_takeuchi/trace/live.json"):
            with self.subTest(path=path):
                self.assertFalse(allowed(path))
        for path in ("../a", "devel/../../tmp", "docs/./tmp", "docs/C:/tmp", "docs\\file"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                allowed(path)

    def test_clean_archive_and_missing_file(self):
        archive = build(self.root)
        verify(archive)
        with ZipFile(archive) as package:
            self.assertEqual(package.read("Caliboo/README.md"), b"README.md")
            sql = package.getinfo("Caliboo/deploy/docker/init.sql")
            self.assertEqual((sql.external_attr >> 16) & 0o777, 0o644)
            script = package.getinfo("Caliboo/devel/caliboo.sh")
            self.assertEqual((script.external_attr >> 16) & 0o777, 0o755)
        before = archive.read_bytes()
        (self.root / "backend/constraints.txt").unlink()
        with self.assertRaises(FileNotFoundError):
            build(self.root)
        self.assertEqual(archive.read_bytes(), before)

    def test_server_archive_has_only_bootstrap_sources_and_no_credentials(self):
        for item in ("server.key", "server.crt", "server.local"):
            self.assertFalse(allowed(f"deploy/docker/server/{item}"))
        archive = build(self.root, server_only=True)
        verify(archive, server_only=True)
        with ZipFile(archive) as package:
            self.assertEqual(
                set(package.namelist()),
                {"Caliboo-Server/" + item for item in SERVER_FILES | {MANIFEST}},
            )
            self.assertEqual(package.read("Caliboo-Server/compose.server.yaml"),
                             b"deploy/docker/compose.server.yaml")
        with self.assertRaises(ValueError):
            verify(archive, server_only=False)
        with ZipFile(archive, "a") as package:
            package.writestr("Caliboo-Server/extra.txt", "unexpected")
        with self.assertRaises(ValueError):
            verify(archive, server_only=True)

    def test_failed_write_and_failed_validation_preserve_previous_release(self):
        archive = build(self.root)
        before = archive.read_bytes()
        for target in ("package.ZipFile.writestr", "package.verify"):
            with self.subTest(target=target), mock.patch(target, side_effect=OSError):
                with self.assertRaises(OSError):
                    build(self.root)
                self.assertEqual(list(archive.parent.iterdir()), [archive])
                self.assertEqual(archive.read_bytes(), before)

    def test_excluded_historical_logs_are_linked_to_the_published_version(self):
        (self.root / "docs/database.md").write_text(
            "![image](../devel/poc_takeuchi/trace/home_after.png)", encoding="utf-8",
        )
        with ZipFile(build(self.root)) as package:
            content = package.read("Caliboo/docs/database.md").decode()
            self.assertTrue(content.startswith("[image](https://github.com/"))
            self.assertTrue(content.endswith("/devel/poc_takeuchi/trace/home_after.png)"))
        self.assertIn("![image]", (self.root / "docs/database.md").read_text(encoding="utf-8"))

    def test_repackaging_keeps_identical_hashes_under_a_path_with_spaces(self):
        profile = "devel/poc_takeuchi/profile/README.md"
        (self.root / profile).parent.mkdir(parents=True)
        (self.root / profile).write_text("[review](trace/review.json)", encoding="utf-8")
        (self.root / MANIFEST).write_text(json.dumps([*REQUIRED, profile]), encoding="utf-8")
        destination = self.root / "expanded folder"
        with ZipFile(build(self.root)) as original:
            original.extractall(destination)
            with ZipFile(build(destination / "Caliboo")) as copy:
                self.assertEqual(
                    original.read("Caliboo/" + MANIFEST), copy.read("Caliboo/" + MANIFEST),
                )

    def test_snapshot_includes_wal_keeps_source_and_refuses_overwrite(self):
        path = self.root / "original.db"
        destination = self.root / "snapshot.db"
        with closing(sqlite3.connect(path)) as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("CREATE TABLE reports (id INTEGER PRIMARY KEY)")
            db.execute("INSERT INTO reports VALUES (42)")
            db.commit()
            before = path.read_bytes()
            backup(path, destination)
            self.assertEqual(path.read_bytes(), before)
            with self.assertRaises(FileExistsError):
                backup(path, destination)
            with self.assertRaises(FileExistsError):
                backup(path, path)
        with closing(sqlite3.connect(destination)) as copy:
            self.assertEqual(copy.execute("SELECT id FROM reports").fetchone(), (42,))
            self.assertEqual(copy.execute("PRAGMA journal_mode").fetchone(), ("delete",))
