(() => {
    if (window !== top || location.origin !== "http://192.0.2.1" ||
        location.pathname !== "/eportal/index.jsp") return;
    const marker = /^#shu-(check-)?(\d{10})-([a-f0-9]{64})$/.exec(location.hash);
    if (!marker) return;
    const checkOnly = marker[1] === "check-";
    const url = location.href.split("#")[0];
    let manual = false;
    let banner;
    const byId = id => document.getElementById(id);
    const visible = el => !!el && el.getClientRects().length > 0 &&
        getComputedStyle(el).visibility === "visible";
    function report(reason) {
        if (!document.body) {
            document.addEventListener("DOMContentLoaded", () => report(reason), {once:true});
            return;
        }
        if (!banner) {
            banner = document.createElement("div");
            banner.style.cssText = "position:fixed;bottom:12px;right:12px;z-index:2147483647;" +
                "font:14px/1.6 system-ui;background:#17334a;color:white;padding:8px 14px;" +
                "pointer-events:none;border-radius:8px;max-width:80vw";
            document.body.appendChild(banner);
        }
        const label = (checkOnly ? "助手自检（不提交） · " : "上大助手 · ") + reason;
        banner.textContent = label;
        if (checkOnly) document.title = label;
    }
    for (const event of ["pointerdown", "keydown", "click", "pagehide"]) {
        window.addEventListener(event, e => { if (e.isTrusted) manual = true; }, true);
    }
    // School scripts fill fields themselves. Check only the browser's empty-field
    // flag, restoring the required attribute synchronously even if validation fails.
    function nonempty(el, type) {
        if (!visible(el) || el.tagName !== "INPUT" || el.type !== type ||
            el.disabled || el.readOnly || !el.willValidate) return false;
        const required = el.required;
        try {
            if (!required) el.required = true;
            return el.validity.valueMissing === false;
        } finally {
            if (!required) el.required = false;
        }
    }
    function blockReason() {
        if (visible(byId("validCode")) || visible(byId("isDisplayValidCode"))) return "需要验证码";
        if (visible(byId("operatorPwd")) || visible(byId("operatorUserId")) ||
            visible(byId("isNoOperatorPasswordFrameId")) ||
            visible(byId("isNoOperatorUserIdFrameId"))) return "需要运营商信息";
        if (visible(byId("tjYesA"))) return "网页已勾选自动连接";
        if (byId("errorInfo_center")?.textContent.trim()) return "网页提示错误，请查看页面";
        return "";
    }
    function isLogin(button) {
        return visible(button) && button.tagName === "A" && !button.hasAttribute("href") &&
            button.getAttribute("onclick")?.includes("doauthen()") &&
            !button.matches('[disabled],[aria-disabled="true"]');
    }
    async function tryOnce() {
        history.replaceState(history.state, "", url);
        const accepted = await chrome.runtime.sendMessage({url, stamp:marker[2], tag:marker[3], checkOnly});
        if (accepted !== true) return report("启动标记无效或已过期");
        const deadline = Date.now() + 30000;
        let stable = 0, previousButton, waiting = "等待网页加载";
        const pause = () => new Promise(resolve => setTimeout(resolve, 500));
        while (Date.now() < deadline) {
            if (manual) return report("检测到手动操作，已停止");
            if (location.href !== url) return report("地址已变化，已停止");
            if (document.readyState === "complete") {
                const blocked = blockReason();
                if (blocked) return report(blocked);
                const button = byId("loginLink");
                const user = byId("username"), pwd = byId("pwd");
                const reason = !nonempty(user, "text") ? "等待学号填入" :
                    !nonempty(pwd, "password") ? "等待密码填入" :
                    !isLogin(button) ? "等待认证按钮" : "";
                waiting = reason || "表单已填，正在确认";
                stable = reason ? 0 : button === previousButton ? stable + 1 : 1;
                previousButton = button;
                if (stable >= 4) {
                    if (checkOnly) {
                        const oldReady = user.matches(":-webkit-autofill") &&
                            pwd.matches(":-webkit-autofill");
                        return report(oldReady ? "可点击，两个框都有浏览器标记" :
                            "可点击，旧版填充标记不齐");
                    }
                    report("已尝试点击一次，等待网页响应");
                    button.click();
                    await pause();
                    if (location.href === url && blockReason()) report(blockReason());
                    return;
                }
            }
            report(waiting);
            await pause();
        }
        report("已超时 · " + waiting);
    }
    tryOnce().catch(() => report("扩展运行出错，未继续操作"));
})();
