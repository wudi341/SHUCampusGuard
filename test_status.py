"""Exercise the read-only status command with temporary local data."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest


class StatusTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "SHUCampusGuard"
        self.root.mkdir()
        self.status = self.root / "status.json"
        self.log = self.root / "guard.log"

    def run_status(self):
        result = subprocess.run(
            [sys.executable, "-I", "-B", "-X", "utf8", str(Path(__file__).with_name("status.py"))],
            env={**os.environ, "LOCALAPPDATA": str(self.root.parent)},
            capture_output=True, text=True, encoding="utf-8", timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def write_sample(self):
        self.status.write_text(json.dumps({
            "checked": "2026-12-26 10:11:12", "links": {"有线": "在线"},
            "browser": "chrome", "last": 0, "attempted": [],
        }), encoding="utf-8")

    def test_not_installed(self):
        self.root.rmdir()
        self.assertIn("未安装", self.run_status())
        self.assertFalse(self.root.exists())

    def test_missing_log(self):
        self.write_sample()
        output = self.run_status()
        self.assertIn("Google Chrome", output)
        self.assertIn("有线 在线", output)
        self.assertIn("暂无可读日志", output)
        self.assertFalse(self.log.exists())

    def test_unreadable_state(self):
        for content in (b"{", b"[]", b'{"checked":"sample"}', b"\xff"):
            with self.subTest(content=content):
                self.status.write_bytes(content)
                self.assertIn("无法读取", self.run_status())
                self.assertEqual(self.status.read_bytes(), content)

    def test_cooldown_and_attempted_line(self):
        self.write_sample()
        data = json.loads(self.status.read_text(encoding="utf-8"))
        data.update(last=int(time.time()), attempted=["有线"])
        self.status.write_text(json.dumps(data), encoding="utf-8")
        output = self.run_status()
        self.assertIn("冷却至", output)
        self.assertIn("需连续两次在线才会重新触发 有线", output)

    def test_log_without_state(self):
        self.log.write_text("历史日志", encoding="utf-8")
        output = self.run_status()
        self.assertIn("暂无检测记录", output)
        self.assertIn("历史日志", output)

    def test_disabled_without_state(self):
        (self.root / "stop.flag").touch()
        self.assertIn("已停用", self.run_status())

    def test_recent_lines_and_stale_state(self):
        self.write_sample()
        os.utime(self.status, (1, 1))
        self.log.write_text("\n".join(f"line-{i}" for i in range(10)), encoding="utf-8")
        output = self.run_status()
        self.assertIn("历史记录", output)
        self.assertNotIn("line-1", output)
        self.assertIn("line-2", output)
        self.assertIn("line-9", output)


if __name__ == "__main__":
    unittest.main()
