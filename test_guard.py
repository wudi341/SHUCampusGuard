import unittest
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from guard import BASE, valid, classify, Monitor, probe
from prepare_edge import choose, portal_hint, stage, private_ip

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
        with patch("prepare_edge.discover", return_value=hint), \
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
        with patch("prepare_edge.discover", return_value=None), patch("builtins.print"):
            with patch("builtins.input", side_effect=["1", "172.22.3.4", "y"]):
                self.assertEqual(choose(routes)["portal"], "172.22.3.4")
            with patch("builtins.input", side_effect=["1", "172.22.3.4", "n"]):
                with self.assertRaises(SystemExit):
                    choose(routes)


if __name__ == "__main__":
    unittest.main()
