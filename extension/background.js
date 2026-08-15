"use strict";

const SERVER = "http://127.0.0.1:8777";

async function apiCall(path, options = {}) {
  const resp = await fetch(SERVER + path, {
    method: options.method || "GET",
    headers: { "Content-Type": "application/json" },
    body: options.body ? JSON.stringify(options.body) : undefined,
  });
  let data;
  try {
    data = await resp.json();
  } catch (e) {
    throw new Error("服务返回非 JSON（HTTP " + resp.status + "）");
  }
  return data;
}

async function handleMessage(msg) {
  try {
    switch (msg.type) {
      case "health":
        return await apiCall("/api/health");
      case "download_group":
        return await apiCall("/api/download_group", {
          method: "POST",
          body: {
            bangumiId: msg.bangumiId,
            subtitleGroupId: msg.subtitleGroupId,
            bangumiTitle: msg.bangumiTitle,
            subtitleGroupName: msg.subtitleGroupName,
          },
        });
      case "subscribe":
        return await apiCall("/api/subscribe", {
          method: "POST",
          body: {
            bangumiId: msg.bangumiId,
            subtitleGroupId: msg.subtitleGroupId,
            bangumiTitle: msg.bangumiTitle,
            subtitleGroupName: msg.subtitleGroupName,
          },
        });
      case "download_magnets":
        return await apiCall("/api/download_magnets", {
          method: "POST",
          body: {
            magnets: msg.magnets || [],
            titles: msg.titles || [],
          },
        });
      case "subscriptions":
        return await apiCall("/api/subscriptions");
      case "delete_subscription":
        return await apiCall("/api/subscriptions/" + encodeURIComponent(msg.id), {
          method: "DELETE",
        });
      case "downloads":
        return await apiCall("/api/downloads?limit=30");
      case "tasks":
        return await apiCall("/api/tasks");
      default:
        return { ok: false, error: "未知消息类型 " + msg.type };
    }
  } catch (err) {
    return { ok: false, error: String(err && err.message || err) };
  }
}

browser.runtime.onMessage.addListener((msg) => {
  return handleMessage(msg);
});
