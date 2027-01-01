"""Show the last local check without starting the monitor or changing its files."""
import json
import os
from pathlib import Path
import time


def print_state(data, now):
    checked = data["checked"]
    links = data["links"]
    last = data["last"]
    attempted = data.get("attempted", [])
    if not (isinstance(checked, str) and isinstance(links, dict)
            and isinstance(last, (int, float)) and last >= 0
            and isinstance(attempted, list) and all(isinstance(s, str) for s in attempted)):
        raise ValueError("Invalid status")
    print("认证浏览器", {"edge": "Microsoft Edge", "chrome": "Google Chrome"}.get(
        data.get("browser", "edge"), "未知"))
    print("上次检查", checked)
    for name in ("有线", "无线"):
        print(name, links.get(name, "未发现配置中的网关"))
    if not last:
        print("尚未触发自动认证")
        return
    print("最近请求打开认证页", time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(last)))
    if last + 900 > now:
        print("冷却至", time.strftime("%H:%M:%S", time.localtime(last + 900)))
    if attempted:
        print("以下线路需连续两次在线才会重新触发", "、".join(attempted))
    elif last + 900 <= now:
        print("冷却已结束，已重新允许触发。")


def main():
    folder = Path(os.environ["LOCALAPPDATA"]) / "SHUCampusGuard"
    print("上大校园网 · 守护状态\n")
    if not folder.is_dir():
        print("当前用户未安装守护程序。请先阅读使用说明。")
        return
    status = folder / "status.json"
    stopped = (folder / "stop.flag").exists()
    if stopped:
        print("守护已停用。已有记录仅供回看。")
    try:
        now = time.time()
        age = now - status.stat().st_mtime
        data = json.loads(status.read_text("utf-8"))
        if not stopped:
            if 0 <= age < 100:
                print("守护近期有更新")
            else:
                print("近期没有检测记录，以下为历史记录。请运行一键自检。")
        print_state(data, now)
    except FileNotFoundError:
        print("暂无检测记录。刚安装时请等待一轮检测。")
    except (OSError, KeyError, TypeError, ValueError, OverflowError):
        print("无法读取守护状态，请稍后重试或运行一键自检。")

    print("\n近期日志")
    try:
        lines = (folder / "guard.log").read_text("utf-8").splitlines()
    except (OSError, UnicodeError):
        lines = []
    print("\n".join(lines[-8:]) or "暂无可读日志。")


if __name__ == "__main__":
    main()
