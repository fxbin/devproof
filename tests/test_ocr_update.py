"""
[INPUT]: 临时用户目录、模拟平台包、委托响应和时钟。
[OUTPUT]: 验证每日检查、兼容回退、完整性与禁更行为。
[POS]: 不访问网络或真实用户缓存。真实平台实测另行执行。
[PROTOCOL]: Update this header on change, then check AGENTS.md
"""
import base64
from datetime import date
import hashlib
import io
import os
from pathlib import Path
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import ocr_update as update


class DailyUpdates(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.cache = self.home / ".cache/devproof/ocr/linux-x64"
        self.installed = "1.2.9"
        self.new = "1.2.10"
        self.enterContext(patch.dict(os.environ, {"OCR_NO_UPDATE": ""}))
        self.enterContext(patch.object(Path, "home", return_value=self.home))
        self.enterContext(patch.object(update, "platform_id", return_value="linux-x64"))
        self.clock = self.enterContext(patch.object(update, "date"))
        self.clock.today.return_value = date(2026, 12, 31)
        self.lookup = self.enterContext(patch.object(update, "metadata", return_value={"version": self.new}))
        self.download = self.enterContext(patch.object(update, "download",
            side_effect=lambda release, system, path: path.write_text(release["version"], encoding="utf-8")))
        self.probe = self.enterContext(patch.object(update, "probe"))
        self.version = self.enterContext(patch.object(update, "version_of",
            side_effect=lambda binary: self.installed if binary == "ocr" else binary.read_text(encoding="utf-8")))
        self.review = Mock(return_value={"status": "pending_review"})

    def run_review(self, disabled=False):
        return update.run("ocr", self.review, None, disabled)["ocr"]

    def test_new_release_and_midnight(self):
        self.assertEqual(self.run_review(), {"version": self.new, "source": "cache", "update": "updated"})
        self.assertEqual(self.run_review()["update"], "already_checked")
        self.lookup.assert_called_once()
        self.clock.today.return_value = date(2027, 1, 1)
        self.assertEqual(self.run_review()["update"], "current")
        self.assertEqual(self.lookup.call_count, 2)
        self.download.assert_called_once()
        self.probe.assert_called_once()

    def test_explicit_opt_out_does_not_write_or_fetch(self):
        self.assertEqual(self.run_review(True)["update"], "disabled")
        with patch.dict(os.environ, {"OCR_NO_UPDATE": "1"}):
            self.assertEqual(self.run_review()["update"], "disabled")
        self.assertFalse(self.cache.exists())
        self.lookup.assert_not_called()
        self.version.assert_not_called()

    def test_offline_stays_on_previous_and_does_not_retry_today(self):
        self.run_review()
        self.clock.today.return_value = date(2027, 1, 1)
        self.lookup.side_effect = TimeoutError()
        self.assertEqual(self.run_review(), {"version": self.new, "source": "cache", "update": "update_failed"})
        self.assertEqual(self.run_review()["version"], self.new)
        self.assertEqual(self.lookup.call_count, 2)

    def test_bad_probe_never_reaches_target(self):
        self.probe.side_effect = ValueError("bad schema")
        self.assertEqual(self.run_review()["source"], "path")
        self.review.assert_called_once_with("ocr")
        self.assertFalse((self.cache / self.new).exists())

    def test_bad_target_response_does_not_activate(self):
        self.review.side_effect = [ValueError("wrong range"), {"status": "pending_review"}]
        self.assertEqual(self.run_review()["update"], "update_failed")
        self.assertFalse((self.cache / self.new).exists())
        self.assertEqual(self.review.call_args.args, ("ocr",))

    def test_unusable_cache_can_be_repaired(self):
        folder = self.cache / self.new
        folder.mkdir(parents=True)
        (folder / update.EXE).write_text("1.2.7", encoding="utf-8")
        self.assertEqual(self.run_review()["update"], "updated")
        self.assertEqual((folder / update.EXE).read_text(encoding="utf-8"), self.new)

    def assert_path_only(self):
        self.version.reset_mock()
        self.assertEqual(self.run_review()["source"], "path")
        self.version.assert_called_once_with("ocr")

    def test_changed_or_unrecorded_binary_is_not_executed(self):
        self.run_review()
        folder = self.cache / self.new
        (folder / update.EXE).write_text("changed", encoding="utf-8")
        self.assert_path_only()
        (folder / update.EXE).write_text(self.new, encoding="utf-8")
        (folder / update.DIGEST).unlink()
        self.assert_path_only()
        self.lookup.assert_called_once()

    @unittest.skipUnless(os.name == "posix", "POSIX permissions")
    def test_other_writable_cache_is_rejected_before_version_check(self):
        self.run_review()
        folder = self.cache / self.new
        for path in (folder, folder / update.EXE, folder / update.DIGEST):
            with self.subTest(path=path):
                path.chmod(0o722)
                self.assert_path_only()
                path.chmod(0o700)
        folder.chmod(0o722)
        self.clock.today.return_value = date(2027, 1, 1)
        self.assertEqual(self.run_review()["update"], "update_failed")

    def test_only_two_verified_copies_retained(self):
        for day, version in enumerate(("1.2.10", "1.2.11", "1.2.12"), 1):
            self.clock.today.return_value = date(2027, 1, day)
            self.lookup.return_value = {"version": version}
            self.assertEqual(self.run_review()["version"], version)
        self.assertFalse((self.cache / "1.2.10").exists())
        self.review.side_effect = [ValueError("wrong range"), {}]
        self.assertEqual(self.run_review(), {"version": "1.2.11", "source": "cache", "update": "cache_fallback"})

    def test_no_downgrade_and_no_prerelease(self):
        self.installed = "1.3.0"
        self.assertEqual(self.run_review()["version"], "1.3.0")
        self.clock.today.return_value = date(2027, 1, 1)
        self.lookup.return_value = {"version": "2.0.0-beta"}
        self.assertEqual(self.run_review()["source"], "path")
        self.download.assert_not_called()

    def test_missing_home_keeps_path(self):
        with patch.object(Path, "home", side_effect=RuntimeError()):
            self.assertEqual(self.run_review()["source"], "path")
        self.lookup.assert_not_called()

    def test_cached_failure_uses_path(self):
        self.run_review()
        self.review.side_effect = [OSError(), {}]
        self.assertEqual(self.run_review()["update"], "cache_fallback")
        self.assertEqual(self.review.call_args.args, ("ocr",))


class PlatformArchive(unittest.TestCase):
    def test_only_expected_file_and_integrity(self):
        payload = io.BytesIO()
        with tarfile.open(fileobj=payload, mode="w:gz") as archive:
            for path in ("../outside", "package/bin/" + update.EXE):
                member = tarfile.TarInfo(path)
                member.size = 3
                archive.addfile(member, io.BytesIO(b"ocr"))
        content = payload.getvalue()
        package = "@alibaba-group/ocr-linux-x64"
        release = {"version": "1.0.0", "optionalDependencies": {package: "1.0.0"}}
        dist = {"tarball": f"https://registry.npmjs.org/{package}/-/ocr-linux-x64-1.0.0.tgz",
                "integrity": "sha512-invalid"}
        with tempfile.TemporaryDirectory() as directory, patch.object(update, "metadata", return_value={"dist": dist}), \
                patch.object(update, "fetch", return_value=content):
            dest = Path(directory) / "bin" / update.EXE
            dest.parent.mkdir()
            with self.assertRaisesRegex(ValueError, "integrity"):
                update.download(release, "linux-x64", dest)
            self.assertFalse(dest.exists())
            dist["integrity"] = "sha512-" + base64.b64encode(hashlib.sha512(content).digest()).decode()
            update.download(release, "linux-x64", dest)
            self.assertEqual(dest.read_bytes(), b"ocr")
            self.assertFalse((Path(directory) / "outside").exists())
            dist["tarball"] = "https://example.invalid/other"
            with self.assertRaisesRegex(ValueError, "unexpected source"):
                update.download(release, "linux-x64", dest)
