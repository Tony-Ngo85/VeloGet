(() => {
  const BTN_ATTR = "data-veloget-attached";
  const MIN_WIDTH = 220;
  const MIN_HEIGHT = 130;

  const DOWNLOAD_SVG =
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round">' +
    '<path d="M12 3v12"/>' +
    '<path d="m7 10 5 5 5-5"/>' +
    '<path d="M5 20h14"/>' +
    "</svg>";

  const BASE_OPTIONS = [
    { key: "best", label: "Tốt nhất", tag: "MAX" },
    { key: "4k", label: "Video 4K", tag: "2160p" },
    { key: "1440p", label: "Video 2K", tag: "1440p" },
    { key: "1080p", label: "Full HD", tag: "1080p" },
    { key: "720p", label: "Video HD", tag: "720p" },
    { key: "480p", label: "Video SD", tag: "480p" },
    { sep: true },
    { key: "m4a", label: "Âm thanh nhanh", tag: "M4A" },
    { key: "mp3", label: "Âm thanh", tag: "MP3" }
  ];

  const PLAYLIST_OPTIONS = [
    { sep: true },
    { key: "1080p", label: "Cả Playlist", tag: "1080p", playlist: true },
    { key: "m4a", label: "Cả Playlist", tag: "M4A", playlist: true },
    { key: "mp3", label: "Cả Playlist", tag: "MP3", playlist: true }
  ];

  function extractEmbedVideoUrl(src) {
    if (!src || typeof src !== "string") return "";
    const ytMatch = src.match(/https?:\/\/(?:www\.)?(?:youtube\.com|youtube-nocookie\.com)\/embed\/([a-zA-Z0-9_-]{6,})/i);
    if (ytMatch) return `https://www.youtube.com/watch?v=${ytMatch[1]}`;
    const vimeoMatch = src.match(/https?:\/\/player\.vimeo\.com\/video\/(\d+)/i);
    if (vimeoMatch) return `https://vimeo.com/${vimeoMatch[1]}`;
    const dmMatch = src.match(/https?:\/\/(?:www\.)?dailymotion\.com\/embed\/video\/([a-zA-Z0-9]+)/i);
    if (dmMatch) return `https://www.dailymotion.com/video/${dmMatch[1]}`;
    return "";
  }

  function isKnownEmbedFrame() {
    if (window.self === window.top) return false;
    return Boolean(extractEmbedVideoUrl(window.location.href));
  }

  function isYouTubeHost() {
    const host = (location.hostname || "").toLowerCase();
    return host.includes("youtube.com") || host.includes("youtube-nocookie.com") || host.includes("youtu.be");
  }

  function isKnownPlatformHost() {
    const host = (location.hostname || "").toLowerCase();
    return (
      isYouTubeHost() ||
      host.includes("tiktok.com") ||
      host.includes("instagram.com") ||
      host.includes("vimeo.com") ||
      host.includes("facebook.com") ||
      host.includes("fb.watch") ||
      host.includes("x.com") ||
      host.includes("twitter.com") ||
      host.includes("dailymotion.com")
    );
  }

  function isYouTubeInlinePreview(videoEl) {
    const host = (location.hostname || "").toLowerCase();
    if (!host.includes("youtube.com")) return false;
    return Boolean(
      videoEl.closest("#inline-preview-player, ytd-video-preview, ytd-rich-item-renderer #preview")
    );
  }

  function resolveInlinePreviewUrl(videoEl) {
    const previewContainer = videoEl.closest(
      "ytd-video-preview, ytd-rich-item-renderer, ytd-video-renderer, ytd-grid-video-renderer, ytd-compact-video-renderer"
    );
    if (previewContainer) {
      const link = previewContainer.querySelector(
        'a#media-container-link[href*="/watch"], a#thumbnail[href*="/watch"], a[href*="/watch?v="], a[href*="/shorts/"]'
      );
      if (link && link.href) return link.href;
    }
    return window.location.href;
  }

  function extractDirectVideoSrc(videoEl) {
    const candidates = [
      videoEl.currentSrc,
      videoEl.src,
      videoEl.getAttribute("src"),
      videoEl.getAttribute("data-src")
    ];
    videoEl.querySelectorAll("source").forEach((s) => {
      candidates.push(s.src, s.getAttribute("src"), s.getAttribute("data-src"));
    });
    for (const raw of candidates) {
      if (!raw || typeof raw !== "string") continue;
      if (/^blob:/i.test(raw) || /^data:/i.test(raw)) continue;
      try {
        const abs = new URL(raw, window.location.href).href;
        if (/^https?:\/\//i.test(abs)) return abs;
      } catch {
        // bỏ qua URL lỗi
      }
    }
    return "";
  }

  function resolveBestVideoUrl(videoEl) {
    const href = window.location.href;
    const host = (location.hostname || "").toLowerCase();

    if (host.includes("youtube.com") || host.includes("youtube-nocookie.com")) {
      const fromEmbed = extractEmbedVideoUrl(href);
      if (fromEmbed) return fromEmbed;
      if (isYouTubeInlinePreview(videoEl)) return resolveInlinePreviewUrl(videoEl);
      return href;
    }

    if (host.includes("youtu.be") || host.includes("tiktok.com") || host.includes("instagram.com") || host.includes("vimeo.com")) {
      return href;
    }

    if (host.includes("facebook.com") || host.includes("fb.watch") || host.includes("x.com") || host.includes("twitter.com")) {
      const container = videoEl.closest("article, [role='article'], [data-e2e='recommend-list-item-container']");
      if (container) {
        const link = container.querySelector(
          'a[href*="/videos/"], a[href*="/reel/"], a[href*="/watch"], a[href*="/video/"], a[href*="/status/"]'
        );
        if (link && link.href) return link.href;
      }
      return href;
    }

    const direct = extractDirectVideoSrc(videoEl);
    if (direct && /\.(mp4|webm|m3u8|mov|mpd)(\?|$)/i.test(direct)) {
      return direct;
    }
    return direct || href;
  }

  function resolveBestVideoUrlAsync(videoEl, fallbackUrl) {
    const syncUrl = resolveBestVideoUrl(videoEl) || fallbackUrl;
    if (isKnownPlatformHost()) return Promise.resolve(syncUrl);
    if (/\.(mp4|webm|m3u8|mov|mpd)(\?|$)/i.test(syncUrl)) return Promise.resolve(syncUrl);

    // Nếu là web lạ dùng blob: / trình phát riêng -> hỏi background lấy stream mạng .m3u8/.mp4 gần nhất của tab
    return new Promise((resolve) => {
      try {
        chrome.runtime.sendMessage({ type: "VELOGET_GET_LAST_MEDIA" }, (resp) => {
          if (!chrome.runtime.lastError && resp && resp.ok && resp.url) {
            resolve(resp.url);
          } else {
            resolve(syncUrl);
          }
        });
      } catch {
        resolve(syncUrl);
      }
    });
  }

  function hasPlaylistParam(urlStr) {
    try {
      const u = new URL(urlStr);
      if (u.pathname.includes("/playlist")) return true;
      const listId = (u.searchParams.get("list") || "").trim();
      if (!listId) return false;
      if (listId.toUpperCase().startsWith("RD") || u.searchParams.has("start_radio")) return false;
      return true;
    } catch {
      return false;
    }
  }

  function pickAnchorContainer(targetEl) {
    if (targetEl instanceof HTMLVideoElement) {
      if (isYouTubeInlinePreview(targetEl)) {
        return targetEl.closest("#inline-preview-player, #player-container") || targetEl.parentElement;
      }
      const ytPlayer = targetEl.closest("#player, #movie_player, ytd-player .html5-video-player");
      if (ytPlayer) {
        const outer = targetEl.closest("ytd-watch-flexy #player");
        if (outer) return outer;
        return ytPlayer;
      }
    }
    return targetEl.parentElement || document.body;
  }

  function setButtonState(btn, state, text) {
    btn.classList.remove("veloget-sent", "veloget-error");
    if (state === "sent") btn.classList.add("veloget-sent");
    if (state === "error") btn.classList.add("veloget-error");
    const label = btn.querySelector(".veloget-label");
    if (label) label.textContent = text;
  }

  function closeAllMenus(exceptWidget) {
    document.querySelectorAll(".veloget-widget.veloget-open").forEach((w) => {
      if (w !== exceptWidget) w.classList.remove("veloget-open");
    });
  }

  document.addEventListener("click", () => closeAllMenus(null), true);

  function populateMenu(menu, widget, btn, getUrlAsync) {
    menu.innerHTML = "";
    const targetUrl = window.location.href;
    const items = hasPlaylistParam(targetUrl) ? BASE_OPTIONS.concat(PLAYLIST_OPTIONS) : BASE_OPTIONS;

    items.forEach((opt) => {
      if (opt.sep) {
        const sep = document.createElement("div");
        sep.className = "veloget-menu-sep";
        menu.appendChild(sep);
        return;
      }
      const item = document.createElement("button");
      item.type = "button";
      item.className = "veloget-menu-item";
      item.innerHTML = `<span>${opt.label}</span><span class="veloget-menu-tag">${opt.tag}</span>`;
      item.addEventListener("click", async (ev) => {
        ev.preventDefault();
        ev.stopPropagation();
        widget.classList.remove("veloget-open");

        setButtonState(btn, "idle", "Đang gửi...");
        const urlToSend = await getUrlAsync();

        chrome.runtime.sendMessage(
          {
            type: "VELOGET_SEND_URL",
            url: urlToSend,
            quality: opt.key,
            playlist: Boolean(opt.playlist)
          },
          (resp) => {
            if (chrome.runtime.lastError || !resp || !resp.ok) {
              const isOffline = resp && resp.error === "APP_OFFLINE";
              setButtonState(btn, "error", isOffline ? "Mở VeloGet!" : "Lỗi gửi");
            } else {
              const doneText = opt.playlist ? `Playlist ${opt.tag} ✓` : `Đang tải ${opt.tag} ✓`;
              setButtonState(btn, "sent", doneText);
            }
            setTimeout(() => setButtonState(btn, "idle", "Tải về"), 2600);
          }
        );
      });
      menu.appendChild(item);
    });
  }

  function createWidget(modeClass, getUrlAsync) {
    const widget = document.createElement("div");
    widget.className = `veloget-widget ${modeClass}`.trim();

    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "veloget-float-btn";
    btn.innerHTML = `${DOWNLOAD_SVG}<span class="veloget-label">Tải về</span><span class="veloget-caret">▾</span>`;

    const menu = document.createElement("div");
    menu.className = "veloget-menu";

    btn.addEventListener("click", (ev) => {
      ev.preventDefault();
      ev.stopPropagation();
      const willOpen = !widget.classList.contains("veloget-open");
      closeAllMenus(widget);
      if (willOpen) populateMenu(menu, widget, btn, getUrlAsync);
      widget.classList.toggle("veloget-open", willOpen);
    });

    menu.addEventListener("click", (ev) => ev.stopPropagation());
    widget.appendChild(btn);
    widget.appendChild(menu);
    return widget;
  }

  function ensurePositioned(container) {
    const pos = window.getComputedStyle(container).position;
    if (pos === "static") container.style.position = "relative";
  }

  const trackedFloatingWidgets = [];

  function isElementVisible(el, rect) {
    if (rect.width < MIN_WIDTH || rect.height < MIN_HEIGHT) return false;
    if (rect.bottom < 0 || rect.right < 0) return false;
    if (rect.top > window.innerHeight || rect.left > window.innerWidth) return false;
    const style = window.getComputedStyle(el);
    if (style.display === "none" || style.visibility === "hidden" || parseFloat(style.opacity || "1") < 0.05) {
      return false;
    }
    return true;
  }

  function updateFloatingPositions() {
    for (let i = trackedFloatingWidgets.length - 1; i >= 0; i--) {
      const entry = trackedFloatingWidgets[i];
      const { el, widget } = entry;
      if (!document.documentElement.contains(el)) {
        widget.remove();
        trackedFloatingWidgets.splice(i, 1);
        continue;
      }
      const rect = el.getBoundingClientRect();
      if (!isElementVisible(el, rect)) {
        widget.style.display = "none";
        continue;
      }
      widget.style.display = "block";
      const widgetW = widget.offsetWidth || 92;
      // Nếu đủ chỗ phía trên thì đặt NGOÀI viền trên; nếu sát mép trên (như modal toàn màn hình) thì lùi gọn vào góc trên phải bên trong
      const topPx = rect.top >= 40 ? rect.top - 34 : Math.max(8, rect.top + 10);
      const rightEdge = Math.min(window.innerWidth - 8, rect.right);
      const leftPx = Math.max(8, rightEdge - widgetW);
      widget.style.top = `${Math.round(topPx)}px`;
      widget.style.left = `${Math.round(leftPx)}px`;
    }
  }

  function registerFloatingWidget(el, getUrlAsync) {
    if (trackedFloatingWidgets.some((entry) => entry.el === el)) return;
    const widget = createWidget("veloget-floating-page", getUrlAsync);
    document.body.appendChild(widget);
    trackedFloatingWidgets.push({ el, widget });
    updateFloatingPositions();
  }

  function attachButtonToVideo(videoEl) {
    if (!(videoEl instanceof HTMLVideoElement)) return;
    if (videoEl.getAttribute(BTN_ATTR) === "1") return;
    if (isKnownEmbedFrame()) return;

    const rect = videoEl.getBoundingClientRect();
    if (rect.width < MIN_WIDTH || rect.height < MIN_HEIGHT) return;

    // Trên YouTube giữ vị trí gọn đã duyệt (#player & inline preview)
    if (isYouTubeHost()) {
      const container = pickAnchorContainer(videoEl);
      if (!container || container.querySelector(".veloget-widget")) {
        videoEl.setAttribute(BTN_ATTR, "1");
        return;
      }
      ensurePositioned(container);
      let modeClass = "veloget-above";
      if (isYouTubeInlinePreview(videoEl)) {
        modeClass = "veloget-preview";
      } else if (container.getBoundingClientRect().top < 40) {
        modeClass = "veloget-preview";
      }
      const widget = createWidget(modeClass, () => resolveBestVideoUrlAsync(videoEl, window.location.href));
      container.appendChild(widget);
      videoEl.setAttribute(BTN_ATTR, "1");
      return;
    }

    // Mọi trang web khác (modal, popup, overflow:hidden, position:fixed...): gắn thẳng lên document.body!
    registerFloatingWidget(videoEl, () => resolveBestVideoUrlAsync(videoEl, window.location.href));
    videoEl.setAttribute(BTN_ATTR, "1");
  }

  function attachButtonToEmbedIframe(iframeEl) {
    if (window.self !== window.top) return;
    if (!(iframeEl instanceof HTMLIFrameElement)) return;
    if (iframeEl.getAttribute(BTN_ATTR) === "1") return;

    const embedUrl = extractEmbedVideoUrl(iframeEl.src || iframeEl.getAttribute("data-src") || "");
    if (!embedUrl) return;

    const rect = iframeEl.getBoundingClientRect();
    if (rect.width < MIN_WIDTH || rect.height < MIN_HEIGHT) return;

    registerFloatingWidget(iframeEl, () =>
      Promise.resolve(extractEmbedVideoUrl(iframeEl.src || iframeEl.getAttribute("data-src") || "") || embedUrl)
    );
    iframeEl.setAttribute(BTN_ATTR, "1");
  }

  function queryVideosDeep(root, results = []) {
    if (!root || !root.querySelectorAll) return results;
    root.querySelectorAll("video").forEach((v) => results.push(v));
    root.querySelectorAll("*").forEach((node) => {
      if (node.shadowRoot) queryVideosDeep(node.shadowRoot, results);
    });
    return results;
  }

  window.addEventListener("scroll", updateFloatingPositions, { passive: true });
  window.addEventListener("resize", updateFloatingPositions, { passive: true });

  function scanMedia() {
    queryVideosDeep(document).forEach(attachButtonToVideo);
    if (window.self === window.top) {
      document.querySelectorAll("iframe").forEach(attachButtonToEmbedIframe);
    }
    updateFloatingPositions();
  }

  scanMedia();
  const observer = new MutationObserver(() => scanMedia());
  observer.observe(document.documentElement, { childList: true, subtree: true });
  setInterval(scanMedia, 1000);
})();
