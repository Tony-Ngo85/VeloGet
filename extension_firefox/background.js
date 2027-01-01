const BRIDGE_BASE = "http://127.0.0.1:38472";
const CLIENT_HEADER = "extension-v1";

// Lưu tạm danh sách URL stream/video thực gần nhất theo tabId (chỉ trong RAM, xóa khi đóng tab)
const tabMediaMap = new Map();
const MAX_MEDIA_PER_TAB = 12;

function isCandidateMediaUrl(url) {
  if (!url || typeof url !== "string") return false;
  if (!/^https?:\/\//i.test(url)) return false;
  // Bỏ qua localhost/bridge và phân đoạn ngắn .ts/.m4s/.aac của HLS/DASH
  if (url.startsWith(BRIDGE_BASE)) return false;
  if (/\.(ts|m4s|vtt|srt|jpg|jpeg|png|webp|gif|svg|woff2?)(\?|$)/i.test(url)) return false;
  if (/\/(chunk|segment|frag|init-)[_-]?\d+/i.test(url)) return false;
  return /\.(m3u8|mp4|webm|mov|mpd)(\?|$)/i.test(url);
}

function recordTabMedia(tabId, url, contentType) {
  if (typeof tabId !== "number" || tabId < 0) return;
  const ct = String(contentType || "").toLowerCase();
  const looksLikeMedia =
    isCandidateMediaUrl(url) ||
    ct.includes("application/vnd.apple.mpegurl") ||
    ct.includes("application/x-mpegurl") ||
    (ct.startsWith("video/") && !ct.includes("mp2t"));

  if (!looksLikeMedia) return;
  if (!/^https?:\/\//i.test(url) || url.startsWith(BRIDGE_BASE)) return;
  if (/\.(ts|m4s)(\?|$)/i.test(url)) return;

  const list = tabMediaMap.get(tabId) || [];
  const filtered = list.filter((item) => item.url !== url);
  // Ưu tiên playlist .m3u8 / .mpd hoặc video gốc lên đầu
  const score = /\.(m3u8|mpd)(\?|$)/i.test(url) || ct.includes("mpegurl") ? 2 : 1;
  filtered.unshift({ url, score, ts: Date.now() });
  if (filtered.length > MAX_MEDIA_PER_TAB) filtered.length = MAX_MEDIA_PER_TAB;
  tabMediaMap.set(tabId, filtered);
}

if (chrome.webRequest && chrome.webRequest.onHeadersReceived) {
  try {
    chrome.webRequest.onHeadersReceived.addListener(
      (details) => {
        if (!details || details.tabId < 0) return;
        const headers = details.responseHeaders || [];
        let ct = "";
        for (const h of headers) {
          if (h.name && h.name.toLowerCase() === "content-type") {
            ct = h.value || "";
            break;
          }
        }
        recordTabMedia(details.tabId, details.url, ct);
      },
      { urls: ["http://*/*", "https://*/*"] },
      ["responseHeaders"]
    );
  } catch {
    // Bỏ qua nếu trình duyệt hạn chế listener
  }
}

if (chrome.tabs && chrome.tabs.onRemoved) {
  chrome.tabs.onRemoved.addListener((tabId) => tabMediaMap.delete(tabId));
}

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

chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
  if (!message || typeof message !== "object") return false;

  if (message.type === "VELOGET_HEALTH") {
    checkBridgeHealth().then(sendResponse);
    return true;
  }

  if (message.type === "VELOGET_GET_LAST_MEDIA") {
    const tabId = sender && sender.tab ? sender.tab.id : -1;
    const list = tabMediaMap.get(tabId) || [];
    // Ưu tiên link mới nhất có score cao (.m3u8 > .mp4/.webm)
    const sorted = [...list].sort((a, b) => (b.score - a.score) || (b.ts - a.ts));
    sendResponse({ ok: sorted.length > 0, url: sorted.length > 0 ? sorted[0].url : "" });
    return false;
  }

  if (message.type === "VELOGET_SEND_URL" && typeof message.url === "string") {
    const quality = typeof message.quality === "string" ? message.quality : "";
    const playlist = Boolean(message.playlist);
    sendUrlToVeloGet(message.url, quality, playlist).then(sendResponse);
    return true;
  }

  return false;
});
