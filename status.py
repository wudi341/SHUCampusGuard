import json
import os
from pathlib import Path
import time

folder = Path(os.environ["LOCALAPPDATA"]) / "SHUCampusGuard"
status = folder / "status.json"
print("上大校园网 · 守护状态\n")
if (folder / "stop.flag").exists():
    print("守护已停用，以下为历史记录。")
elif status.exists() and time.time() - status.stat().st_mtime < 100:
    print("守护近期有更新")
else:
    print("近期没有检测记录。可双击“恢复守护并开启自启”。")
if status.exists():
    data = json.loads(status.read_text("utf-8"))
    print("认证浏览器", {"edge": "Microsoft Edge", "chrome": "Google Chrome"}.get(
        data.get("browser", "edge"), "未知"))
    print("上次检查", data["checked"])
    for name in ("有线", "无线"):
        print(name, data["links"].get(name, "未发现配置中的网关"))
    if data["last"]:
        print("最近请求打开认证页", time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(data["last"])))
        if data["last"] + 900 > time.time():
            print("冷却至", time.strftime("%H:%M:%S", time.localtime(data["last"] + 900)))
        if data["attempted"]:
            print("以下线路需连续两次在线才会重新触发", "、".join(data["attempted"]))
        elif data["last"] + 900 <= time.time():
            print("冷却已结束，已重新允许触发。")
    else:
        print("尚未触发自动认证")
    print("\n近期日志")
    print("\n".join((folder / "guard.log").read_text("utf-8").splitlines()[-8:]))
