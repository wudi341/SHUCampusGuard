import unittest
import json
import os
import hmac
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from guard import BASE, valid, classify, Monitor, probe, browser_exe, launch
from prepare_browser import choose, portal_hint, stage, private_ip, pick_browser, switch_browser

URL = BASE + "&".join(k + "=" + "a" * 16 for k in
    ("wlanuserip", "wlanacname", "ssid", "nasip", "mac", "url")) + "&t=wireless-v2"


class Tests(unittest.TestCase):
    def test_redirect(self):
        self.assertEqual(classify(("\nSHU-STATUS:302 " + URL).encode()), ("待认证", URL))
        self.assertEqual(classify(b"Microsoft Connect Test\nSHU-STATUS:200 "), ("在线", None))

    def test_script(self):
        body = '<script>location.href="' + URL.replace("&", "&amp;") + '";</script>'
        self.assertEqual(classify((body + "\nSHU-STATUS:200 ").encode()), ("待认证", URL))

    def test_confusing_urls(self):
        for url in (URL + "#fake", URL + "&mac=cccccccc", URL + "&url=https://other",
                    URL.replace("2.1/", "2.1.evil/"), URL.replace("2.1/", "2.1@evil/"),
                    URL.replace("2.1/", "2.1:8080/"), URL.replace("mac", "x"), BASE):
            self.assertFalse(valid(url))

    @patch("guard.request", side_effect=OSError)
    def test_timeout(self, request):
        self.assertEqual(probe("0.0.0.0"), ("未知", None))

    def test_incidents(self):
        opened = []
        m = Monitor()
        up = ("在线", None)
        portal = ("待认证", URL)
        unknown = ("未知", None)
        for n, r in enumerate([portal, unknown, up, portal, up, portal]):
            m.check({"有线": r, "无线": up}, 2000+n*30, opened.append)
        self.assertEqual(opened, [])
        new_url = URL.replace("aaaa", "bbbb")
        m.check({"有线": ("待认证", new_url), "无线": up}, 2200, opened.append)
        self.assertEqual(opened, [new_url])
        m = Monitor(m.last, list(m.attempted))
        for result in [portal, portal, up, unknown, portal, portal, up, up, portal]:
            m.check({"有线": result}, 5000, opened.append)
        self.assertEqual(opened, [new_url])
        m.check({"有线": portal}, 5030, opened.append)
        self.assertEqual(opened, [new_url, URL])


class SetupTests(unittest.TestCase):
    def test_exclude_non_campus(self):
        for address in ["localhost", "127.0.0.1", "8.8.8.8", "169.254.1.2", "172.22.3.4:80", URL]:
            self.assertFalse(private_ip(address))
        self.assertIsNone(portal_hint(URL.encode()))

    def test_setup(self):
        ip = "172.22.3.4"  # Fictional test network
        hint = portal_hint(URL.replace("192.0.2.1", ip).encode())
        self.assertEqual(hint, ip)
        routes = [dict(adapter="LAN", wifi=False, ip="172.22.3.100", gateway="172.22.3.1")]
        with patch("prepare_browser.discover", return_value=hint), \
                patch("builtins.input", side_effect=["1", "", "y"]), patch("builtins.print"):
            config = choose(routes)
        self.assertEqual(config["gateways"]["172.22.3.1"], ["有线", "172.22."])
        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "guard"
            stage(root, config)
            manifest = json.loads((root/"edge/manifest.json").read_text("utf-8"))
            self.assertEqual(manifest["content_scripts"][0]["matches"], [f"http://{ip}/eportal/index.jsp*"])
            self.assertNotIn("wlanuserip", (root/"config.local.json").read_text("utf-8"))
            self.assertTrue((root/"edge/local.js").is_file())
            with self.assertRaises(FileExistsError):
                stage(root, config)

    def test_manual_setup_and_cancel(self):
        routes = [dict(adapter="Wi-Fi", wifi=True, ip="172.22.3.100", gateway="172.22.3.1")]
        with patch("prepare_browser.discover", return_value=None), patch("builtins.print"):
            with patch("builtins.input", side_effect=["1", "172.22.3.4", "y"]):
                self.assertEqual(choose(routes)["portal"], "172.22.3.4")
            with patch("builtins.input", side_effect=["1", "172.22.3.4", "n"]):
                with self.assertRaises(SystemExit):
                    choose(routes)


class BrowserTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "SHUCampusGuard"
        self.config = {"portal": "172.22.3.4", "gateways": {"172.22.3.1": ["有线", "172.22."]}}

    def test_chrome_only(self):
        exe = self.root / "Google/Chrome/Application/chrome.exe"
        exe.parent.mkdir(parents=True)
        exe.touch()
        with patch.dict(os.environ, {"LOCALAPPDATA":str(self.root)}, clear=True):
            self.assertEqual(browser_exe("chrome"), exe)
            with self.assertRaises(FileNotFoundError):
                browser_exe("edge")
            with patch("builtins.input",return_value=""),patch("builtins.print"):
                self.assertEqual(pick_browser(), "chrome")

    def test_install_chrome_and_launch(self):
        stage(self.root, {**self.config, "browser":"chrome"})
        folder = self.root / "chrome"
        self.assertFalse((self.root / "edge").exists())
        manifest = json.loads((folder / "manifest.json").read_text("utf-8"))
        self.assertEqual(manifest["manifest_version"], 3)
        self.assertNotIn("permissions", manifest)
        self.assertEqual(manifest["content_scripts"][0]["matches"],
                         ["http://172.22.3.4/eportal/index.jsp*"])
        url = URL.replace("192.0.2.1",self.config["portal"])
        with patch.multiple("guard", ROOT=self.root, BROWSER="chrome", BASE=url.split("?")[0]+"?"), \
                patch("guard.browser_exe", return_value=Path("chrome.exe")) as resolve, \
                patch("guard.subprocess.Popen") as opened:
            launch(url)
            resolve.assert_called_once_with("chrome")
            opened.assert_called_once()
            exe, signed = opened.call_args.args[0]
            self.assertEqual(exe, "chrome.exe")
            base, marker = signed.split("#shu-")
            self.assertEqual(base, url)
            stamp, tag = marker.split("-")
            key = json.loads((folder / "local.js").read_text().split("=")[1].strip().rstrip(";"))
            self.assertEqual(tag,hmac.digest(bytes.fromhex(key),f"{stamp}|{url}".encode(),"sha256").hex())

    def test_switch_keeps_original_key_and_status(self):
        stage(self.root, self.config)
        original = (self.root / "edge/local.js").read_bytes()
        (self.root / "status.json").write_text('{"last":1234}')
        with patch("prepare_browser.pick_browser",side_effect=["chrome","edge"]), \
                patch("builtins.print"), patch("builtins.input",return_value="y"):
            for browser in ["chrome","edge"]:
                switch_browser(self.root)
                config = json.loads((self.root / "config.local.json").read_text("utf-8"))
                self.assertEqual(config, {**self.config,"browser":browser})
        self.assertEqual((self.root / "status.json").read_text(),'{"last":1234}')
        self.assertEqual((self.root / "edge/local.js").read_bytes(),original)
        self.assertNotEqual((self.root / "chrome/local.js").read_bytes(),original)

    def test_legacy_migration_and_cancel(self):
        self.root.mkdir()
        old = 'BASE = "http://172.22.3.4/eportal/index.jsp?"\nGATEWAYS = {"172.22.3.1": ("有线", "172.22.")}\nraise RuntimeError()'
        (self.root / "guard.py").write_text(old,"utf-8")
        with patch("prepare_browser.pick_browser",return_value="chrome"), \
                patch("builtins.print"), patch("builtins.input",side_effect=["n","y"]):
            with self.assertRaises(SystemExit):
                switch_browser(self.root)
            self.assertEqual((self.root / "guard.py").read_text("utf-8"),old)
            self.assertFalse((self.root / "config.local.json").exists())
            switch_browser(self.root)
        self.assertEqual(json.loads((self.root / "config.local.json").read_text("utf-8")),
                         {**self.config, "browser":"chrome"})

    def test_unsupported_browser_rejected(self):
        with self.assertRaises(ValueError):
            stage(self.root,{**self.config, "browser":"../other"})
        self.assertFalse(self.root.exists())


if __name__ == "__main__":
    unittest.main()
