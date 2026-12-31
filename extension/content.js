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

  function resolveBestVideoUrl(videoEl) {
    const href = window.location.href;
    const host = (location.hostname || "").toLowerCase();

    // Các nền tảng lớn: luôn gửi URL trang/bài viết để yt-dlp chọn chất lượng tốt nhất (4K/1080p/MP3)
    if (host.includes("youtube.com") || host.includes("youtube-nocookie.com")) {
      const embedMatch = (location.pathname || "").match(/^\/embed\/([a-zA-Z0-9_-]{6,})/);
      if (embedMatch) {
        return `https://www.youtube.com/watch?v=${embedMatch[1]}`;
      }
      return href;
    }
    if (
      host.includes("youtu.be") ||
      host.includes("tiktok.com") ||
      host.includes("instagram.com") ||
      host.includes("vimeo.com")
    ) {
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

    // Các trang web khác: ưu tiên link video trực tiếp (mp4/webm/m3u8/mov), bỏ qua blob:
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
      // Bỏ qua YouTube Mix/Radio vô hạn (list=RD... hoặc start_radio=1)
      if (listId.toUpperCase().startsWith("RD") || u.searchParams.has("start_radio")) {
        return false;
      }
      return true;
    } catch {
      return false;
    }
  }

  function pickAnchorContainer(videoEl) {
    const ytPlayer = videoEl.closest("#movie_player, ytd-player .html5-video-player");
    if (ytPlayer) return ytPlayer;
    return videoEl.parentElement || document.body;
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

  function populateMenu(menu, widget, btn, videoEl) {
    menu.innerHTML = "";
    const targetUrl = resolveBestVideoUrl(videoEl);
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

        const urlToSend = resolveBestVideoUrl(videoEl);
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

  function attachButtonToVideo(videoEl) {
    if (!(videoEl instanceof HTMLVideoElement)) return;
    if (videoEl.getAttribute(BTN_ATTR) === "1") return;

    const rect = videoEl.getBoundingClientRect();
    if (rect.width < MIN_WIDTH || rect.height < MIN_HEIGHT) return;

    const container = pickAnchorContainer(videoEl);
    if (!container || container.querySelector(".veloget-widget")) {
      videoEl.setAttribute(BTN_ATTR, "1");
      return;
    }

    const computedPos = window.getComputedStyle(container).position;
    if (computedPos === "static") {
      container.style.position = "relative";
    }

    const widget = document.createElement("div");
    widget.className = "veloget-widget";

    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "veloget-float-btn";
    btn.title = "Chọn chất lượng tải ngay bằng VeloGet";
    btn.innerHTML = `${DOWNLOAD_SVG}<span class="veloget-label">Tải về</span><span class="veloget-caret">▾</span>`;

    const menu = document.createElement("div");
    menu.className = "veloget-menu";

    btn.addEventListener("click", (ev) => {
      ev.preventDefault();
      ev.stopPropagation();
      const willOpen = !widget.classList.contains("veloget-open");
      closeAllMenus(widget);
      if (willOpen) {
        // Dựng lại menu lúc bấm để luôn nhận đúng trạng thái ?list=... trên YouTube SPA
        populateMenu(menu, widget, btn, videoEl);
      }
      widget.classList.toggle("veloget-open", willOpen);
    });

    menu.addEventListener("click", (ev) => {
      ev.stopPropagation();
    });

    widget.appendChild(btn);
    widget.appendChild(menu);
    container.appendChild(widget);
    videoEl.setAttribute(BTN_ATTR, "1");
  }

  function scanVideos() {
    document.querySelectorAll("video").forEach(attachButtonToVideo);
  }

  scanVideos();
  const observer = new MutationObserver(() => scanVideos());
  observer.observe(document.documentElement, { childList: true, subtree: true });
  setInterval(scanVideos, 1500);
})();
