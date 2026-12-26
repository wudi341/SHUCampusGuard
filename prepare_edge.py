"""Configure a single SHU installation. Retain only the confirmed host and routes."""
import html
import ipaddress
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sys
import tempfile

SOURCE = Path(__file__).resolve().parent
EXAMPLE = "192.0.2.1"
PROBE = "http://www.msftconnecttest.com/connecttest.txt"
NETWORKS = tuple(map(ipaddress.ip_network, ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")))
SYSTEM = Path(os.environ["SystemRoot"]) / "System32"


def private_ip(text):
    try:
        ip = ipaddress.IPv4Address(text)
    except ValueError:
        return False
    return any(ip in net for net in NETWORKS)


def physical_routes():
    script = r"""
    $ErrorActionPreference='Stop'
    [Console]::OutputEncoding=[Text.UTF8Encoding]::new($false)
    $rows=foreach($a in Get-NetAdapter -Physical | Where-Object Status -eq 'Up'){
        $ip=Get-NetIPAddress -InterfaceIndex $a.ifIndex -AddressFamily IPv4 -ErrorAction SilentlyContinue |
            Where-Object AddressState -eq 'Preferred' | Select-Object -First 1
        $gw=Get-NetRoute -InterfaceIndex $a.ifIndex -AddressFamily IPv4 -DestinationPrefix '0.0.0.0/0' -ErrorAction SilentlyContinue |
            Sort-Object RouteMetric | Select-Object -First 1
        if ($ip -and $gw) {
            [pscustomobject]@{adapter=$a.Name;wifi=($a.ifType -eq 71 -or $a.NdisPhysicalMedium -in @(1,9));
                ip=$ip.IPAddress;gateway=$gw.NextHop}
        }
    }
    ConvertTo-Json -InputObject @($rows) -Compress
    """
    output = subprocess.check_output([SYSTEM / "WindowsPowerShell/v1.0/powershell.exe",
        "-NoProfile", "-NonInteractive", "-Command", script], timeout=35)
    return [r for r in json.loads(output.decode("utf-8-sig"))
            if private_ip(r["ip"]) and private_ip(r["gateway"])]


def portal_hint(response):
    page = html.unescape(response.decode("latin1"))
    hits = re.findall(r'http://([0-9.]+)/eportal/index\.jsp\?([a-zA-Z0-9._=&-]+)', page)
    candidates = {host for host, query in hits if private_ip(host) and
                  {"wlanuserip", "wlanacname", "nasip", "mac", "ssid", "url", "t"} ==
                  {key.partition("=")[0] for key in query.split("&")}}
    return next(iter(candidates)) if len(candidates) == 1 else None


def discover(ip):
    try:
        raw = subprocess.check_output([SYSTEM / "curl.exe", "-q", "-4", "-s", "--noproxy", "*",
            "--interface", ip, "--max-time", "5", "--max-filesize", "131072",
            "-w", "\n%{redirect_url}", PROBE], timeout=8)
        return portal_hint(raw)
    except (OSError, subprocess.SubprocessError):
        return None


def choose(routes):
    if not routes:
        raise SystemExit("未找到可用的校园网网卡。请先接上校园网网线或 Wi-Fi 后重试。")
    print("仅在上大校园网内使用。请选择要检测的校园网线路，勿选家庭或热点网络。")
    for n, row in enumerate(routes, 1):
        print(f'{n}. {row["adapter"]}   网关 {row["gateway"]}')
    selection = input("输入序号，可用空格分隔，例如 1 2，直接回车取消：").split()
    if not selection or any(s not in {str(i+1) for i in range(len(routes))} for s in selection):
        raise SystemExit("已取消，未安装。")
    selected = [routes[int(s)-1] for s in selection]
    gateways = {}
    for row in selected:
        label = "无线" if row["wifi"] else "有线"
        if label in {v[0] for v in gateways.values()} or row["gateway"] in gateways:
            raise SystemExit("每种线路最多选择一条，且网关不能相同。")
        gateways[row["gateway"]] = [label, ".".join(row["ip"].split(".")[:2]) + "."]
    hints = {h for row in selected if (h := discover(row["ip"]))}
    print("请对照学校认证页面地址栏核对 IP。无需输入学号、密码或完整链接。")
    if len(hints) == 1:
        hint = hints.pop()
        portal = input(f"识别到 {hint}，核实无误后按回车，或输入正确的 IPv4 地址：").strip() or hint
    else:
        portal = input("请输入认证页中 http:// 后、第一个 / 前的 IPv4 地址：").strip()
    if not private_ip(portal):
        raise SystemExit("只支持校内私有 IPv4 地址，已取消。")
    print(f"仅允许 http://{portal}/eportal/index.jsp 的认证页面。HTTP 不能验证服务器身份。")
    print("安装后会在登录 Windows 时启动，约每 30 秒检测一次。不会修改网卡和路由。")
    if input("已核实是学校认证地址并同意安装？输入 Y 确认：").strip().lower() != "y":
        raise SystemExit("已取消，未安装。")
    return {"portal": portal, "gateways": gateways}


def stage(root, config):
    if not private_ip(config["portal"]) or not config["gateways"]:
        raise ValueError("Invalid setup")
    if root.exists():
        raise FileExistsError(root)
    with tempfile.TemporaryDirectory(dir=root.parent) as temp:
        folder = Path(temp) / "SHUCampusGuard"
        edge = folder / "edge"
        edge.mkdir(parents=True)
        shutil.copyfile(SOURCE / "guard.py", folder / "guard.py")
        (folder / "config.local.json").write_text(json.dumps(config, ensure_ascii=False), "utf-8")
        for name in ("manifest.json", "verify.js", "portal.js"):
            text = (SOURCE / "edge" / name).read_text("utf-8")
            if text.count(EXAMPLE) != 1:
                raise ValueError(f"Unexpected template: {name}")
            (edge / name).write_text(text.replace(EXAMPLE, config["portal"]), "utf-8")
        (edge / "local.js").write_text("const launchKey = " + json.dumps(secrets.token_hex(32)) + ";", "ascii")
        folder.rename(root)


if __name__ == "__main__":
    if sys.version_info < (3, 10):
        raise SystemExit("请安装 Python 3.10 或更高版本。")
    root = Path(os.environ["LOCALAPPDATA"]) / "SHUCampusGuard"
    if root.exists():
        raise SystemExit("已存在安装目录，未覆盖。")
    if not (Path(os.environ["ProgramFiles(x86)"]) / "Microsoft/Edge/Application/msedge.exe").is_file():
        raise SystemExit("未找到默认位置的 Microsoft Edge。")
    print("正在识别本机物理网卡…")
    stage(root, choose(physical_routes()))
    print("请在 Edge 开发人员模式加载这个目录：")
    print(root / "edge")
