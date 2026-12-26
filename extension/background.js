const BRIDGE_BASE = "http://127.0.0.1:38472";
const CLIENT_HEADER = "extension-v1";

async function checkBridgeHealth() {
  try {
    const res = await fetch(`${BRIDGE_BASE}/health`, { method: "GET" });
    if (!res.ok) return { ok: false };
    const data = await res.json();
    return { ok: Boolean(data && data.ok), app: data.app || "VeloGet", version: data.version || "" };
  } catch {
    return { ok: false };
  }
}

async function sendUrlToVeloGet(url, quality, playlist) {
  try {
    const payload = { url };
    if (quality) payload.quality = quality;
    if (playlist) payload.playlist = true;

    const res = await fetch(`${BRIDGE_BASE}/enqueue`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-VeloGet-Client": CLIENT_HEADER
      },
      body: JSON.stringify(payload)
    });
    const data = await res.json().catch(() => ({}));
    if (res.ok && data.ok) {
      return {
        ok: true,
        url: data.url || url,
        quality: data.quality || quality || null,
        playlist: Boolean(data.playlist)
      };
    }
    return { ok: false, error: data.error || `HTTP ${res.status}` };
  } catch {
    return { ok: false, error: "APP_OFFLINE" };
  }
}

chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
  if (!message || typeof message !== "object") return false;

  if (message.type === "VELOGET_HEALTH") {
    checkBridgeHealth().then(sendResponse);
    return true;
  }

  if (message.type === "VELOGET_SEND_URL" && typeof message.url === "string") {
    const quality = typeof message.quality === "string" ? message.quality : "";
    const playlist = Boolean(message.playlist);
    sendUrlToVeloGet(message.url, quality, playlist).then(sendResponse);
    return true;
  }

  return false;
});
