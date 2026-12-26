"""Read-only installation and offline logic checks. No browser or network actions."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time

here = Path(__file__).resolve().parent
root = Path(os.environ["LOCALAPPDATA"]) / "SHUCampusGuard"
startup = Path(os.environ["APPDATA"]) / "Microsoft/Windows/Start Menu/Programs/Startup"
ok = True


def report(success, message):
    global ok
    ok = ok and success
    print("  [通过]" if success else "  [检查]", message, flush=True)


def offline(args):
    try:
        return subprocess.run(args, cwd=here, capture_output=True, timeout=15).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


print("校园网自检   ·   不断网，不打开浏览器，不提交表单\n")
try:
    status = root / "status.json"
    data = json.loads(status.read_text("utf-8"))
    age = int(time.time() - status.stat().st_mtime)
    report(0 <= age < 100 and not (root / "stop.flag").exists(),
           f'后台最近一次检测在 {age} 秒前  {data["checked"]}')
    for line in ("有线", "无线"):
        print("        ", line, data["links"].get(line, "未检测到"))
    if data["last"]:
        print("         最近一次请求打开认证页", time.strftime("%H:%M:%S", time.localtime(data["last"])))
        if data["last"] + 900 > time.time():
            print("         15 分钟冷却结束时间", time.strftime("%H:%M:%S", time.localtime(data["last"] + 900)))
        if data["attempted"]:
            print("         等待连续两次在线后重置", "、".join(data["attempted"]))
except (OSError, KeyError, ValueError):
    report(False, "暂时无法读取守护状态，请检查安装目录或稍后重试。")
report((startup / "SHUCampusGuard.lnk").is_file(), "当前用户的启动快捷方式")
files = ["manifest.json", "portal.js", "verify.js"]
config = root / "config.local.json"
browser = "edge"
try:
    settings = json.loads(config.read_text("utf-8")) if config.exists() else None
    if settings is not None:
        selected = settings.get("browser", "edge")
        if selected not in ("edge", "chrome"):
            raise ValueError("Unsupported browser")
        browser = selected
    print("         认证浏览器", browser.title())
    installed = json.loads((root / browser / files[0]).read_text("utf-8"))
    host = installed["content_scripts"][0]["matches"][0].split("/")[2]
    match = all((here / "extension" / f).read_text("utf-8").replace("192.0.2.1",host) ==
                (root / browser / f).read_text("utf-8") for f in files)
    if settings is not None:
        match = match and settings["portal"] == host and bool(settings["gateways"]) and (
            (here / "guard.py").read_text("utf-8") == (root / "guard.py").read_text("utf-8"))
    else:
        match = match and (root / "guard.py").is_file()
        print("         检测到旧版独立安装，仅对比扩展文件。")
except (OSError, ValueError, KeyError, TypeError, IndexError):
    match = False
report(match and (root / browser / "local.js").is_file(), "安装文件与扩展配置检查")
report(offline([sys.executable, "-B", "-E", "test_guard.py"]), "13 项网络、安装和浏览器切换测试")
report(offline(["node.exe", "test_extension.cjs"]), "21 项扩展测试（包括网页回填、只检查模式和单次点击）")
print("\n自检通过。" if ok else "\n自检有未通过项，请查看上方提示。")
print(f"自检无法确认实际填充、点击或登录。请在 {browser}://extensions/ 中确认扩展已开启。")
print("下次自然弹页后不操作，等待约 90 秒，再查看对应线路是否恢复在线。")
print("仅远程操作时请勿主动下线。")
sys.exit(0 if ok else 1)
