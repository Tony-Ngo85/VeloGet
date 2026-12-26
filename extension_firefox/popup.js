const statusEl = document.getElementById("status");
const msgEl = document.getElementById("msg");
const sendBtn = document.getElementById("sendBtn");

chrome.runtime.sendMessage({ type: "VELOGET_HEALTH" }, (resp) => {
  if (resp && resp.ok) {
    statusEl.innerHTML = '<span class="ok">● Đã kết nối VeloGet Desktop</span>';
  } else {
    statusEl.innerHTML = '<span class="off">● Chưa mở ứng dụng VeloGet</span>';
  }
});

sendBtn.addEventListener("click", () => {
  msgEl.textContent = "Đang gửi link...";
  chrome.tabs.query({ active: true, currentWindow: true }, (tabs) => {
    const tab = tabs && tabs[0];
    if (!tab || !tab.url) {
      msgEl.textContent = "Không đọc được URL tab.";
      return;
    }
    chrome.runtime.sendMessage({ type: "VELOGET_SEND_URL", url: tab.url }, (resp) => {
      if (resp && resp.ok) {
        msgEl.textContent = "Đã gửi về VeloGet ✓";
      } else if (resp && resp.error === "APP_OFFLINE") {
        msgEl.textContent = "Hãy mở ứng dụng VeloGet trước.";
      } else {
        msgEl.textContent = (resp && resp.error) || "Trang này không nằm trong danh sách hỗ trợ.";
      }
    });
  });
});
