"use strict";

const runtime = typeof browser !== "undefined" ? browser : chrome;
const statusEl = document.getElementById("status");
const subsEl = document.getElementById("subs");
const downloadsEl = document.getElementById("downloads");
const tasksEl = document.getElementById("tasks");

function esc(s) {
  const div = document.createElement("div");
  div.textContent = s == null ? "" : String(s);
  return div.innerHTML;
}

function fmtSize(n) {
  n = Number(n) || 0;
  if (n <= 0) return "0 B";
  const units = ["B", "KB", "MB", "GB", "TB"];
  let i = 0;
  while (n >= 1024 && i < units.length - 1) { n /= 1024; i++; }
  return (i === 0 ? n : n.toFixed(1)) + " " + units[i];
}

function fmtSpeed(n) {
  return fmtSize(n) + "/s";
}

function fmtPct(p) {
  return (Number(p) || 0).toFixed(1) + "%";
}

const STATUS_LABEL = {
  active: "下载中",
  waiting: "等待",
  paused: "已暂停",
  complete: "完成",
  error: "出错",
  removed: "已移除",
};

async function send(msg) {
  return runtime.runtime.sendMessage(msg);
}

function renderTasks(tasks) {
  if (!tasks.length) {
    tasksEl.innerHTML = '<li class="muted">暂无下载任务。在蜜柑页面点“本组全部”或“订阅”开始下载。</li>';
    return;
  }
  tasksEl.innerHTML = "";
  for (const t of tasks) {
    const li = document.createElement("li");
    const status = t.status || "unknown";
    const label = STATUS_LABEL[status] || status;
    const isDone = status === "complete";
    const isError = status === "error" || status === "removed";
    const pct = isDone ? 100 : t.progress;
    const speed = status === "active" && !isDone ? " · ↓ " + fmtSpeed(t.downloadSpeed) : "";
    // 磁链元数据任务：等待获取种子信息，单独标注
    const isMeta = /^\[METADATA\]/.test(t.name);
    const shown = isMeta ? "获取种子元数据…" + esc(t.name.replace(/^\[METADATA\]/, "").slice(0, 8)) : t.name;

    li.innerHTML =
      '<span class="task-title"><b>' + esc(shown) + "</b></span>" +
      '<span class="badge ' + esc(status) + '">' + esc(label) + "</span>" +
      '<span class="task-meta">' + esc(fmtPct(pct)) + " · " +
        esc(fmtSize(t.completedLength)) + " / " + esc(fmtSize(t.totalLength)) +
        esc(speed) + "</span>" +
      '<div class="progress' + (isDone ? " done" : "") + '"><div style="width:' +
        esc(Math.max(0, Math.min(100, pct))) + '%"></div></div>' +
      (t.errorMessage ? '<div class="task-meta" style="color:#c0392b">' + esc(t.errorMessage) + "</div>" : "");
    tasksEl.appendChild(li);
  }
}

async function refresh() {
  const health = await send({ type: "health" });
  if (health && health.ok !== false && health.aria2) {
    if (health.aria2.ok) {
      statusEl.className = "status ok";
      statusEl.textContent = "服务正常 | aria2 v" + (health.aria2.version || "?") +
        " | 下载根目录: " + health.download_root +
        " | 已记录 " + health.counts.downloads + " 条，订阅 " + health.counts.subscriptions + " 个";
    } else {
      statusEl.className = "status err";
      statusEl.textContent = "本地服务正常，但 aria2 未连接：" + (health.aria2.error || "请检查 aria2");
    }
  } else {
    statusEl.className = "status err";
    statusEl.textContent = "无法连接本地服务（127.0.0.1:8777），请确认已启动。";
  }

  const tasks = await send({ type: "tasks" });
  if (tasks && tasks.ok && Array.isArray(tasks.tasks)) {
    renderTasks(tasks.tasks);
  } else {
    tasksEl.innerHTML = '<li class="muted">无法获取任务列表' +
      (tasks && tasks.error ? "：" + esc(tasks.error) : "") + "</li>";
  }

  const subs = await send({ type: "subscriptions" });
  if (subs && subs.ok && subs.subscriptions) {
    if (!subs.subscriptions.length) {
      subsEl.innerHTML = '<li class="muted">无订阅。在蜜柑页面展开番剧，点翻译组旁的“订阅”。</li>';
    } else {
      subsEl.innerHTML = "";
      for (const s of subs.subscriptions) {
        const li = document.createElement("li");
        li.innerHTML = '<button class="del" data-id="' + s.id + '">删除</button>' +
          "<b>" + esc(s.bangumi_title || s.bangumi_id) + "</b> / " +
          esc(s.subtitle_group_name || s.subtitle_group_id) +
          '<div class="muted">上次检查: ' + esc(s.last_checked_at || "尚未检查") + "</div>";
        subsEl.appendChild(li);
      }
      subsEl.querySelectorAll(".del").forEach((btn) => {
        btn.addEventListener("click", async () => {
          await send({ type: "delete_subscription", id: Number(btn.dataset.id) });
          refresh();
        });
      });
    }
  }

  const dls = await send({ type: "downloads" });
  if (dls && dls.ok && dls.downloads) {
    if (!dls.downloads.length) {
      downloadsEl.innerHTML = '<li class="muted">还没有通过本助手发送过任务。</li>';
    } else {
      downloadsEl.innerHTML = "";
      for (const d of dls.downloads.slice(0, 20)) {
        const li = document.createElement("li");
        li.innerHTML = "<b>" + esc(d.bangumi_title || "?") + "</b> / " +
          esc(d.subtitle_group_name || "?") +
          '<div class="muted">' + esc(d.title || d.info_hash) + "</div>" +
          '<div class="muted">' + esc(d.info_hash) + " · " + esc(d.added_at) + "</div>";
        downloadsEl.appendChild(li);
      }
    }
  }
}

document.getElementById("refresh").addEventListener("click", refresh);

// 打开弹窗时立即刷新，并每 2 秒自动刷新（进度实时更新；弹窗关闭即停止）
refresh();
setInterval(refresh, 2000);
