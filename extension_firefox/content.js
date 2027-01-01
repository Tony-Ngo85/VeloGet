(() => {
  const BTN_ATTR = "data-veloget-attached";
  const MIN_WIDTH = 260;
  const MIN_HEIGHT = 150;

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

    const src = videoEl.currentSrc || videoEl.src || "";
    if (/^https?:\/\//i.test(src) && /\.(mp4|webm|m3u8|mov)(\?|$)/i.test(src)) {
      return src;
    }
    return href;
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
        // Trên trang watch YouTube, neo vào #player để nút nổi nằm NGOÀI viền trên không che video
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

  function populateMenu(menu, widget, btn, getUrl) {
    menu.innerHTML = "";
    const targetUrl = getUrl();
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
      item.addEventListener("click", (ev) => {
        ev.preventDefault();
        ev.stopPropagation();
        widget.classList.remove("veloget-open");

        const urlToSend = getUrl();
        setButtonState(btn, "idle", "Đang gửi...");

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

  function createWidget(modeClass, getUrl) {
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
      if (willOpen) populateMenu(menu, widget, btn, getUrl);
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

  function attachButtonToVideo(videoEl) {
    if (!(videoEl instanceof HTMLVideoElement)) return;
    if (videoEl.getAttribute(BTN_ATTR) === "1") return;
    // Bỏ qua nếu đây là iframe YouTube/Vimeo/Dailymotion đã được trang ngoài gắn nút bên trên
    if (isKnownEmbedFrame()) return;

    const rect = videoEl.getBoundingClientRect();
    if (rect.width < MIN_WIDTH || rect.height < MIN_HEIGHT) return;

    const container = pickAnchorContainer(videoEl);
    if (!container || container.querySelector(".veloget-widget")) {
      videoEl.setAttribute(BTN_ATTR, "1");
      return;
    }

    ensurePositioned(container);

    let modeClass = "veloget-above";
    if (isYouTubeInlinePreview(videoEl)) {
      modeClass = "veloget-preview";
    } else if (window.self !== window.top) {
      modeClass = "veloget-embed";
    } else if (container.getBoundingClientRect().top < 40) {
      // Nếu sát mép trên trình duyệt thì lùi xuống trong khung để không bị khuất
      modeClass = "veloget-preview";
    }

    const widget = createWidget(modeClass, () => resolveBestVideoUrl(videoEl));
    container.appendChild(widget);
    videoEl.setAttribute(BTN_ATTR, "1");
  }

  const trackedFloatingWidgets = [];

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
      if (rect.width < MIN_WIDTH || rect.height < MIN_HEIGHT) {
        widget.style.display = "none";
        continue;
      }
      widget.style.display = "block";
      const widgetW = widget.offsetWidth || 92;
      const topPx = Math.max(4, rect.top + window.scrollY - 34);
      const leftPx = Math.max(4, rect.right + window.scrollX - widgetW);
      widget.style.top = `${topPx}px`;
      widget.style.left = `${leftPx}px`;
    }
  }

  function attachButtonToEmbedIframe(iframeEl) {
    if (window.self !== window.top) return;
    if (!(iframeEl instanceof HTMLIFrameElement)) return;
    if (iframeEl.getAttribute(BTN_ATTR) === "1") return;

    const embedUrl = extractEmbedVideoUrl(iframeEl.src || iframeEl.getAttribute("data-src") || "");
    if (!embedUrl) return;

    const rect = iframeEl.getBoundingClientRect();
    if (rect.width < MIN_WIDTH || rect.height < MIN_HEIGHT) return;

    // Gắn thẳng lên document.body theo tọa độ tuyệt đối của iframe để KHÔNG thẻ cha overflow:hidden nào cắt được
    const widget = createWidget("veloget-floating-page", () =>
      extractEmbedVideoUrl(iframeEl.src || iframeEl.getAttribute("data-src") || "") || embedUrl
    );
    document.body.appendChild(widget);
    trackedFloatingWidgets.push({ el: iframeEl, widget });
    iframeEl.setAttribute(BTN_ATTR, "1");
    updateFloatingPositions();
  }

  window.addEventListener("scroll", updateFloatingPositions, { passive: true });
  window.addEventListener("resize", updateFloatingPositions, { passive: true });

  function scanMedia() {
    document.querySelectorAll("video").forEach(attachButtonToVideo);
    if (window.self === window.top) {
      document.querySelectorAll("iframe").forEach(attachButtonToEmbedIframe);
      updateFloatingPositions();
    }
  }

  scanMedia();
  const observer = new MutationObserver(() => scanMedia());
  observer.observe(document.documentElement, { childList: true, subtree: true });
  setInterval(scanMedia, 1500);
})();
