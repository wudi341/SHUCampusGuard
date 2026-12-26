// This per-install key authenticates local launch requests only, never the university server.
importScripts("local.js");
const bytes = hex => Uint8Array.from(hex.match(/../g), x => parseInt(x, 16));
let last = 0;
async function allowed({url, stamp, tag, checkOnly = false}, sender) {
    if (sender.id !== chrome.runtime.id || sender.frameId !== 0 ||
        sender.url?.split("#")[0] !== url ||
        !url.startsWith("http://192.0.2.1/eportal/index.jsp?") ||
        !/^\d{10}$/.test(stamp) || !/^[a-f0-9]{64}$/.test(tag) ||
        Math.abs(Date.now() / 1000 - Number(stamp)) > 90) return false;
    const key = await crypto.subtle.importKey("raw", bytes(launchKey),
        {name: "HMAC", hash: "SHA-256"}, false, ["verify"]);
    const message = new TextEncoder().encode((checkOnly ? "check|" : "") + stamp + "|" + url);
    if (!await crypto.subtle.verify("HMAC", key, bytes(tag), message) || Number(stamp) <= last)
        return false;
    last = Number(stamp);
    return true;
}
chrome.runtime.onMessage.addListener((message, sender, respond) => {
    allowed(message, sender).then(respond, () => respond(false));
    return true;
});
