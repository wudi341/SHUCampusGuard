"""SHU network monitor. The installer supplies the portal and gateway settings."""
import concurrent.futures
import ctypes
import hmac
import html
import json
import logging
import logging.handlers
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from urllib.parse import parse_qsl

ROOT = Path(__file__).resolve().parent
SYSTEM = Path(os.environ["SystemRoot"]) / "System32"
BROWSERS = {"edge": "Microsoft Edge", "chrome": "Google Chrome"}
BROWSER = "edge"  # Default for existing installations.
BROWSER_PATHS = {
    "edge": "Microsoft/Edge/Application/msedge.exe",
    "chrome": "Google/Chrome/Application/chrome.exe",
}
TEST = "http://www.msftconnecttest.com/connecttest.txt"
ORIGIN = "http://192.0.2.1"  # Documentation example used for offline tests only.
BASE = ORIGIN + "/eportal/index.jsp?"
GATEWAYS = {}
STATE = ROOT / "status.json"
STOP = ROOT / "stop.flag"
log = logging.getLogger("SHU")


def browser_exe(name):
    """Resolve a known browser only, never an executable supplied in config."""
    relative = BROWSER_PATHS[name]
    for var in ("ProgramW6432", "ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
        base = os.environ.get(var)
        if base:
            candidate = Path(base) / relative
            if candidate.is_absolute() and candidate.is_file():
                return candidate
    raise FileNotFoundError(BROWSERS[name])


def run(*args):
    return subprocess.run(args, capture_output=True, timeout=9, check=True,
                          creationflags=subprocess.CREATE_NO_WINDOW).stdout


def adapters():
    # Use live addresses, excluding Meta and other virtual routes.
    routes = run(SYSTEM / "route.exe", "print", "-4").decode("ascii", "ignore")
    result = {}
    for line in routes.splitlines():
        row = line.split()
        if len(row) == 5 and row[:2] == ["0.0.0.0"] * 2 and row[2] in GATEWAYS:
            name, prefix = GATEWAYS[row[2]]
            if row[3].startswith(prefix) and re.fullmatch(r"[\d.]+", row[3]):
                result[name] = row[3]
    return result


def valid(url):
    if not url.startswith(BASE) or len(url) > 4096:
        return False
    query = url[len(BASE):]
    if not re.fullmatch(r"[\w=&.-]+", query, re.ASCII):
        return False
    fields = parse_qsl(query, keep_blank_values=True)
    data = dict(fields)
    expected = {"wlanuserip", "wlanacname", "ssid", "nasip", "mac", "t", "url"}
    return (len(fields) == len(expected) and set(data) == expected
            and data["t"] in ("wireless-v2", "wired-v2")
            and all(re.fullmatch("[0-9a-fA-F]{8,3072}", data[k]) for k in expected - {"t"}))


def classify(response):
    body, _, meta = response.rpartition(b"\nSHU-STATUS:")
    if not meta:
        return "未知", None
    status, _, redirect = meta.decode("latin1").partition(" ")
    if status == "200" and body.strip() == b"Microsoft Connect Test":
        return "在线", None
    if status in {"301", "302", "303", "307", "308"} and valid(redirect):
        return "待认证", redirect
    if status == "200":
        doc = html.unescape(body.decode("latin1"))
        for url in re.findall(re.escape(BASE) + r"""[^'"\s<>]+""", doc):
            if valid(url):
                return "待认证", url
    return "未知", None


def request(ip, url):
    # No redirects, cookies, proxy, user curl config, or credentials.
    return classify(run(SYSTEM / "curl.exe", "-q", "-4", "-sS", "--noproxy", "*",
                        "--interface", ip, "--max-time", "6", "--max-filesize", "131072",
                        "-H", "Cache-Control: no-cache", "-w",
                        "\nSHU-STATUS:%{http_code} %{redirect_url}", url))


def probe(ip):
    for address in (TEST, ORIGIN + "/"):
        try:
            result = request(ip, address)
            if result[0] != "未知":
                return result
        except (OSError, subprocess.SubprocessError):
            pass
    return "未知", None


def inspect():
    links = adapters()
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        return dict(zip(links, pool.map(probe, links.values())))


def launch(url):
    if not valid(url):
        raise ValueError("unexpected URL")
    exe = browser_exe(BROWSER)
    keyfile = ROOT / BROWSER / "local.js"
    key = json.loads(keyfile.read_text("ascii").split("=", 1)[1].strip().rstrip(";"))
    if not re.fullmatch("[0-9a-f]{64}", key):
        raise ValueError("Invalid local launch key")
    stamp = int(time.time())
    tag = hmac.digest(bytes.fromhex(key), f"{stamp}|{url}".encode(), "sha256").hex()
    url += f"#shu-{stamp}-{tag}"
    subprocess.Popen([str(exe), url], stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


class Monitor:
    def __init__(self, last=0, attempted=None):
        self.last = last
        self.attempted = set(attempted or [])
        self.previous = {}
        self.healthy = {}

    def check(self, result, now, opener):
        # Only one browser launch per outage. Two healthy checks re-arm a link.
        states = {k: v[0] for k, v in result.items()}
        for label in ("有线", "无线"):
            self.healthy[label] = self.healthy.get(label, 0) + 1 if states.get(label) == "在线" else 0
            if self.healthy[label] >= 2:
                self.attempted.discard(label)
        if states != self.previous:
            log.info("线路状态 %s", states or "未发现已配置的校园网网关")
        previous, self.previous = self.previous, states
        if now - self.last < 900:
            return
        for label in ("有线", "无线"):
            status, url = result.get(label, (None, None))
            if (status == previous.get(label) == "待认证" and label not in self.attempted
                    and url and valid(url)):
                opener(url)
                self.last = now
                self.attempted.update(k for k, v in states.items() if v == "待认证")
                log.info("%s连续两次跳转到认证页，已请求 %s 打开。等待联网复核。", label, BROWSERS[BROWSER])
                return


def watch():
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateMutexW.restype = ctypes.c_void_p
    mutex = kernel.CreateMutexW(None, False, r"Local\SHUCampusGuard_v1")
    if not mutex or ctypes.get_last_error() == 183:
        return
    handler = logging.handlers.RotatingFileHandler(ROOT / "guard.log", maxBytes=256000,
                                                   backupCount=2, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
    log.addHandler(handler)
    log.setLevel(logging.INFO)
    log.info("守护已启动，认证浏览器为 %s", BROWSERS[BROWSER])
    try:
        prior = json.loads(STATE.read_text("utf-8"))
        monitor = Monitor(prior["last"], prior["attempted"])
    except (ValueError, OSError, KeyError, TypeError):
        monitor = Monitor()
    while not STOP.exists():
        try:
            result = inspect()
            if STOP.exists():
                break
            monitor.check(result, int(time.time()), launch)
            data = dict(checked=time.strftime("%Y-%m-%d %H:%M:%S"), pid=os.getpid(),
                        browser=BROWSER, links=monitor.previous, last=monitor.last,
                        attempted=sorted(monitor.attempted))
            tmp = STATE.with_suffix(".tmp")
            tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), "utf-8")
            tmp.replace(STATE)
        except Exception as err:
            monitor.previous = {}
            log.warning("本轮未完成 %s", type(err).__name__)
        for _ in range(30):
            if STOP.exists():
                break
            time.sleep(1)
    log.info("守护已停止")


if __name__ == "__main__":
    config_file = ROOT / "config.local.json"
    if not config_file.is_file():
        raise SystemExit("Run the installer first.")
    config = json.loads(config_file.read_text("utf-8"))
    BROWSER = config.get("browser", "edge")
    if BROWSER not in BROWSERS:
        raise SystemExit("Unsupported browser")
    ORIGIN = "http://" + config["portal"]
    BASE = ORIGIN + "/eportal/index.jsp?"
    GATEWAYS = config["gateways"]
    if sys.argv[1:] == ["--watch"]:
        watch()
    else:
        print({name: r[0] for name, r in inspect().items()})
