(function () {
  "use strict";

  const SERVER = "http://127.0.0.1:8777";
  const runtime = typeof browser !== "undefined" ? browser : chrome;

  let observer = null;

  function toast(message) {
    let el = document.createElement("div");
    el.className = "ma-toast";
    el.textContent = message;
    document.body.appendChild(el);
    setTimeout(() => el.remove(), 4200);
  }

  function sendMessage(msg) {
    return runtime.runtime.sendMessage(msg).catch((err) => {
      return { ok: false, error: String(err && err.message || err) };
    });
  }

  function setBtnDisabled(btn, disabled) {
    btn.disabled = !!disabled;
  }

  async function onDownloadGroup(btn, groupInfo) {
    setBtnDisabled(btn, true);
    const res = await sendMessage({ type: "download_group", ...groupInfo });
    setBtnDisabled(btn, false);
    if (res && res.ok && res.stats) {
      const s = res.stats;
      toast(`已发送到 aria2：新增 ${s.added}，跳过 ${s.duplicate_db + s.duplicate_aria2}（已下载/已有任务），失败 ${s.error}`);
    } else {
      toast("下载失败：" + ((res && res.error) || "无法连接本地服务"));
    }
  }

  async function onSubscribe(btn, groupInfo) {
    setBtnDisabled(btn, true);
    const res = await sendMessage({ type: "subscribe", ...groupInfo });
    setBtnDisabled(btn, false);
    if (res && res.ok) {
      toast("订阅成功：将自动下载后续新集（不补旧集，如需补旧请点“本组全部”）");
    } else {
      toast("订阅失败：" + ((res && res.error) || "无法连接本地服务"));
    }
  }

  async function onSendChecked(btn, table) {
    const checked = Array.from(table.querySelectorAll(".js-episode-select:checked"));
    if (!checked.length) {
      toast("请先勾选要下载的番剧集数");
      return;
    }
    const magnets = checked.map((el) => el.getAttribute("data-magnet")).filter(Boolean);
    const titles = checked.map((el) => {
      const row = el.closest("tr");
      const a = row && row.querySelector("a.magnet-link-wrap");
      return a ? a.textContent.trim() : "";
    });
    setBtnDisabled(btn, true);
    const res = await sendMessage({ type: "download_magnets", magnets, titles });
    setBtnDisabled(btn, false);
    if (res && res.ok && res.stats) {
      const s = res.stats;
      toast(`已发送：新增 ${s.added}，跳过 ${s.duplicate_db + s.duplicate_aria2}，失败 ${s.error}`);
    } else {
      toast("发送失败：" + ((res && res.error) || "无法连接本地服务"));
    }
  }

  function getBangumiInfo(li) {
    const subBtn = li.querySelector(".js-subscribe_bangumi");
    const bangumiId = subBtn && subBtn.getAttribute("data-bangumiid");
    const subtitleGroupId = subBtn && subBtn.getAttribute("data-subtitlegroupid");
    const nameEl = li.querySelector(".tag-res-name");
    const subtitleGroupName = nameEl ? (nameEl.getAttribute("title") || nameEl.textContent.trim()) : "";
    let bangumiTitle = null;
    const rowFrame = li.closest(".an-res-row-frame");
    if (rowFrame && rowFrame.previousElementSibling) {
      const titleEl = rowFrame.previousElementSibling.querySelector("a.an-text");
      if (titleEl) bangumiTitle = titleEl.getAttribute("title") || titleEl.textContent.trim();
    }
    return { bangumiId, subtitleGroupId, bangumiTitle, subtitleGroupName };
  }

  function injectGroupButtons(li) {
    if (li.dataset.maInjected) return;
    li.dataset.maInjected = "1";
    const span = document.createElement("span");
    span.className = "ma-actions";

    const btnAll = document.createElement("button");
    btnAll.className = "ma-btn";
    btnAll.textContent = "本组全部";
    btnAll.title = "把该翻译组已发布的所有集数发送到 aria2";
    btnAll.addEventListener("click", () => onDownloadGroup(btnAll, getBangumiInfo(li)));

    const btnSub = document.createElement("button");
    btnSub.className = "ma-btn ma-subscribe";
    btnSub.textContent = "订阅";
    btnSub.title = "订阅该翻译组，自动下载后续新集";
    btnSub.addEventListener("click", () => onSubscribe(btnSub, getBangumiInfo(li)));

    span.appendChild(btnAll);
    span.appendChild(btnSub);
    li.appendChild(span);
  }

  function injectSearchPanel() {
    document.querySelectorAll(".episode-table").forEach((table) => {
      if (table.dataset.maInjected) return;
      table.dataset.maInjected = "1";

      const copyRow = table.querySelector(".copy-info-row");
      if (!copyRow) return;
      const btn = document.createElement("button");
      btn.className = "ma-btn ma-panel-btn";
      btn.textContent = "发送勾选到 aria2";
      btn.addEventListener("click", () => onSendChecked(btn, table));
      copyRow.appendChild(btn);
    });
  }

  function injectAll() {
    document.querySelectorAll("li.js-expand_bangumi-subgroup").forEach(injectGroupButtons);
    injectSearchPanel();
  }

  function startObserver() {
    if (observer) return;
    observer = new MutationObserver(() => injectAll());
    observer.observe(document.body, { childList: true, subtree: true });
  }

  if (document.body) {
    injectAll();
    startObserver();
  } else {
    document.addEventListener("DOMContentLoaded", () => {
      injectAll();
      startObserver();
    });
  }
})();
