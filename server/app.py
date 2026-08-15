"""Mikan Aria2 本地服务入口。"""
from __future__ import annotations

import argparse
import logging
import os
import re
import threading
import time
from pathlib import Path

from flask import Flask, jsonify, request

from aria2 import Aria2Client, Aria2Error
from config import load_config, default_db_path
from mikan import (Episode, fetch_bangumi_title, fetch_expand_bangumi,
                   fetch_episode_table, get_group_all_episodes,
                   parse_expand_bangumi, _parse_episode_table,
                   extract_info_hash)
from store import Store

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
log = logging.getLogger("mikan-aria2")

app = Flask(__name__)

_cfg = None
_store = None
_aria2 = None


def get_store() -> Store:
    global _store
    if _store is None:
        raise RuntimeError("store 未初始化")
    return _store


def get_aria2() -> Aria2Client:
    global _aria2
    if _aria2 is None:
        raise RuntimeError("aria2 客户端未初始化")
    return _aria2


def sanitize_name(name: str | None, fallback: str = "未分类") -> str:
    name = (name or "").strip()
    name = re.sub(r"[/\\:\*\?\"<>|]", "_", name)
    name = re.sub(r"\s+", " ", name).strip(" .")
    if not name:
        name = fallback
    return name[:120]


def download_dir_for(bangumi_title: str | None, subgroup_name: str | None) -> Path:
    root = Path(_cfg["download_root"])
    d = root / sanitize_name(bangumi_title, "未分类番剧") / sanitize_name(subgroup_name, "未分类翻译组")
    return d


def add_episode_to_aria2(ep: Episode, *, bangumi_id: str | None = None,
                         bangumi_title: str | None = None,
                         subtitle_group_id: str | None = None,
                         subtitle_group_name: str | None = None) -> tuple[str, dict]:
    """添加单集。返回 (action, detail)，action: added / duplicate_db / duplicate_aria2 / error。"""
    info_hash = ep.info_hash
    if not info_hash:
        return "error", {"message": "磁链无法解析 infoHash", "title": ep.title}

    if get_store().has_info_hash(info_hash):
        return "duplicate_db", {"title": ep.title, "infoHash": info_hash}

    try:
        if get_aria2().find_task_by_infohash(info_hash):
            return "duplicate_aria2", {"title": ep.title, "infoHash": info_hash}
    except Aria2Error as exc:
        log.warning("aria2 任务查询失败，继续尝试添加: %s", exc)

    d = download_dir_for(bangumi_title, subtitle_group_name)
    d.mkdir(parents=True, exist_ok=True)

    try:
        options = {"dir": str(d)}
        if _cfg.get("aria2_pause_new_tasks"):
            options["pause"] = "true"
        gid = get_aria2().add_uri([ep.magnet], options)
    except Aria2Error as exc:
        return "error", {"message": str(exc), "title": ep.title}

    get_store().add_download(
        info_hash=info_hash,
        bangumi_id=str(bangumi_id) if bangumi_id is not None else None,
        bangumi_title=bangumi_title,
        subtitle_group_id=str(subtitle_group_id) if subtitle_group_id is not None else None,
        subtitle_group_name=subtitle_group_name,
        title=ep.title,
        magnet=ep.magnet,
        size=ep.size,
        status="added",
    )
    return "added", {"gid": gid, "title": ep.title, "infoHash": info_hash, "dir": str(d)}


@app.after_request
def add_cors_headers(resp):
    resp.headers["Access-Control-Allow-Origin"] = "*"
    resp.headers["Access-Control-Allow-Headers"] = "Content-Type"
    resp.headers["Access-Control-Allow-Methods"] = "GET, POST, DELETE, OPTIONS"
    return resp


@app.get("/api/health")
def api_health():
    aria2_ok = False
    aria2_version = None
    aria2_error = None
    try:
        v = get_aria2().get_version()
        aria2_ok = True
        aria2_version = v.get("version")
    except Aria2Error as exc:
        aria2_error = str(exc)
    return jsonify({
        "ok": True,
        "server": "mikan-aria2",
        "download_root": _cfg["download_root"],
        "aria2": {
            "ok": aria2_ok,
            "version": aria2_version,
            "error": aria2_error,
        },
        "counts": {
            "downloads": get_store().count_downloads(),
            "subscriptions": len(get_store().list_subscriptions()),
        },
    })


@app.post("/api/download_group")
def api_download_group():
    """整体下载某番剧某翻译组的全部集数。"""
    body = request.get_json(force=True, silent=True) or {}
    bangumi_id = str(body.get("bangumiId") or "").strip()
    subgroup_id = str(body.get("subtitleGroupId") or "").strip()
    bangumi_title = body.get("bangumiTitle") or None
    subgroup_name = body.get("subtitleGroupName") or None
    if not bangumi_id or not subgroup_id:
        return jsonify({"ok": False, "error": "缺少 bangumiId 或 subtitleGroupId"}), 400

    try:
        html = fetch_expand_bangumi(bangumi_id)
        groups = parse_expand_bangumi(html)
        group = next((g for g in groups if g.subtitle_group_id == subgroup_id), None)
        if group is None:
            return jsonify({"ok": False, "error": f"未找到翻译组 {subgroup_id}"}), 404
        if not subgroup_name:
            subgroup_name = group.name
        if not bangumi_title:
            bangumi_title = fetch_bangumi_title(bangumi_id)
        episodes = get_group_all_episodes(bangumi_id, subgroup_id)
    except Exception as exc:
        log.exception("抓取蜜柑失败")
        return jsonify({"ok": False, "error": f"抓取蜜柑失败: {exc}"}), 502

    return jsonify(_add_episodes(episodes, bangumi_id=bangumi_id,
                                 bangumi_title=bangumi_title,
                                 subtitle_group_id=subgroup_id,
                                 subtitle_group_name=subgroup_name))


def _add_episodes(episodes: list[Episode], **kwargs) -> dict:
    stats = {"added": 0, "duplicate_db": 0, "duplicate_aria2": 0, "error": 0}
    items = []
    for ep in episodes:
        action, detail = add_episode_to_aria2(ep, **kwargs)
        stats[action] = stats.get(action, 0) + 1
        items.append({"action": action, **detail})
    return {"ok": True, "stats": stats, "items": items}


@app.post("/api/download_magnets")
def api_download_magnets():
    """手动/搜索页勾选：直接添加一批磁链。"""
    body = request.get_json(force=True, silent=True) or {}
    magnets = body.get("magnets") or []
    if not isinstance(magnets, list) or not magnets:
        return jsonify({"ok": False, "error": "magnets 不能为空"}), 400
    bangumi_title = body.get("bangumiTitle") or None
    subgroup_name = body.get("subtitleGroupName") or None
    episodes = [Episode(title=body.get("titles", [""] * len(magnets))[i] if isinstance(body.get("titles"), list) and i < len(body["titles"]) else "",
                        magnet=m,
                        info_hash=extract_info_hash(m))
                for i, m in enumerate(magnets)]
    return jsonify(_add_episodes(episodes, bangumi_id=str(body.get("bangumiId") or "") or None,
                                 bangumi_title=bangumi_title,
                                 subtitle_group_id=str(body.get("subtitleGroupId") or "") or None,
                                 subtitle_group_name=subgroup_name))


@app.get("/api/downloads")
def api_downloads():
    limit = request.args.get("limit", 50, type=int)
    rows = get_store().list_downloads(min(max(limit, 1), 500))
    return jsonify({"ok": True, "downloads": [dict(r) for r in rows]})


@app.get("/api/tasks")
def api_tasks():
    """返回 aria2 当前任务列表（活动/等待/已结束），含进度信息。"""
    try:
        tasks = get_aria2().list_all_tasks()
    except Aria2Error as exc:
        return jsonify({"ok": False, "error": str(exc)}), 502
    items = []
    for t in tasks:
        bt = t.get("bittorrent") or {}
        total = int(t.get("totalLength") or 0)
        completed = int(t.get("completedLength") or 0)
        name = (bt.get("info") or {}).get("name") or ""
        if not name:
            files = t.get("files") or []
            if files:
                name = (files[0].get("path") or "").rsplit("/", 1)[-1]
        items.append({
            "gid": t.get("gid"),
            "status": t.get("status"),  # active / waiting / paused / complete / error / removed
            "name": name or t.get("gid", "")[:12],
            "totalLength": total,
            "completedLength": completed,
            "progress": round(completed / total * 100, 1) if total else 0.0,
            "downloadSpeed": int(t.get("downloadSpeed") or 0),
            "uploadSpeed": int(t.get("uploadSpeed") or 0),
            "numSeeders": int(t.get("numSeeders") or 0),
            "connections": int(t.get("connections") or 0),
            "dir": t.get("dir"),
            "infoHash": (bt.get("infoHash") or "").lower(),
            "errorMessage": t.get("errorMessage"),
            "followedBy": t.get("followedBy") or [],
        })
    return jsonify({"ok": True, "tasks": items})


@app.get("/api/subscriptions")
def api_subscriptions():
    rows = get_store().list_subscriptions()
    return jsonify({"ok": True, "subscriptions": [dict(r) for r in rows]})


@app.post("/api/subscribe")
def api_subscribe():
    """订阅番剧的某个翻译组：自动追更。"""
    body = request.get_json(force=True, silent=True) or {}
    bangumi_id = str(body.get("bangumiId") or "").strip()
    subgroup_id = str(body.get("subtitleGroupId") or "").strip()
    bangumi_title = body.get("bangumiTitle") or None
    subgroup_name = body.get("subtitleGroupName") or None
    if not bangumi_id or not subgroup_id:
        return jsonify({"ok": False, "error": "缺少 bangumiId 或 subtitleGroupId"}), 400

    if not bangumi_title:
        bangumi_title = fetch_bangumi_title(bangumi_id)
    if not subgroup_name:
        try:
            html = fetch_expand_bangumi(bangumi_id)
            groups = parse_expand_bangumi(html)
            group = next((g for g in groups if g.subtitle_group_id == subgroup_id), None)
            if group:
                subgroup_name = group.name
        except Exception as exc:
            log.warning("获取翻译组名失败: %s", exc)
    sid = get_store().add_subscription(
        bangumi_id=bangumi_id,
        bangumi_title=bangumi_title,
        subtitle_group_id=subgroup_id,
        subtitle_group_name=subgroup_name,
    )
    result = {"ok": True, "subscriptionId": sid, "initialDownload": False}
    if _cfg.get("subscribe_initial_download"):
        try:
            html = fetch_expand_bangumi(bangumi_id)
            groups = parse_expand_bangumi(html)
            group = next((g for g in groups if g.subtitle_group_id == subgroup_id), None)
            if group:
                episodes = get_group_all_episodes(bangumi_id, subgroup_id)
                r = _add_episodes(episodes, bangumi_id=bangumi_id,
                                  bangumi_title=bangumi_title or group.name,
                                  subtitle_group_id=subgroup_id,
                                  subtitle_group_name=subgroup_name or group.name)
                result["initialDownload"] = True
                result["initialStats"] = r["stats"]
        except Exception as exc:
            log.exception("订阅初始下载失败")
            result["initialDownloadError"] = str(exc)
    return jsonify(result)


@app.delete("/api/subscriptions/<int:sid>")
def api_delete_subscription(sid: int):
    ok = get_store().remove_subscription(sid)
    return jsonify({"ok": ok})


def check_subscription(sub: dict) -> dict:
    """检查单个订阅，返回本次新增/跳过统计。"""
    stats = {"added": 0, "duplicate_db": 0, "duplicate_aria2": 0, "error": 0}
    try:
        html = fetch_episode_table(sub["bangumi_id"], sub["subtitle_group_id"], take=50)
        episodes = _parse_episode_table(html)
        for ep in episodes:
            action, _ = add_episode_to_aria2(
                ep,
                bangumi_id=sub["bangumi_id"],
                bangumi_title=sub["bangumi_title"],
                subtitle_group_id=sub["subtitle_group_id"],
                subtitle_group_name=sub["subtitle_group_name"],
            )
            stats[action] = stats.get(action, 0) + 1
        get_store().touch_subscription(sub["id"])
    except Exception as exc:
        log.exception("检查订阅失败 id=%s", sub["id"])
        stats["error"] += 1
    return stats


def scheduler_loop():
    interval = int(_cfg.get("check_interval_seconds", 900))
    while True:
        time.sleep(interval)
        subs = get_store().list_subscriptions()
        if not subs:
            continue
        log.info("开始检查 %d 个订阅", len(subs))
        for sub in subs:
            sub_dict = dict(sub)
            stats = check_subscription(sub_dict)
            if stats["added"]:
                log.info("订阅 [%s/%s] 新增 %s 集",
                         sub_dict.get("bangumi_title") or sub_dict["bangumi_id"],
                         sub_dict.get("subtitle_group_name") or sub_dict["subtitle_group_id"],
                         stats["added"])


def init():
    global _cfg, _store, _aria2
    _cfg = load_config()
    _store = Store(os.environ.get("MIKAN_ARIA2_DB", default_db_path()))
    _aria2 = Aria2Client(
        host=_cfg.get("aria2_host", "127.0.0.1"),
        port=int(_cfg.get("aria2_port", 6800)),
        secret=_cfg.get("aria2_secret"),
    )
    threading.Thread(target=scheduler_loop, daemon=True, name="subscription-scheduler").start()
    log.info("配置: %s", {k: v for k, v in _cfg.items() if k != "aria2_secret"})


def main():
    parser = argparse.ArgumentParser(description="Mikan Aria2 本地服务")
    parser.add_argument("--host", default=None)
    parser.add_argument("--port", type=int, default=None)
    args = parser.parse_args()
    init()
    host = args.host or _cfg.get("server_host", "127.0.0.1")
    port = int(args.port or _cfg.get("server_port", 8777))
    log.info("服务启动: http://%s:%d", host, port)
    app.run(host=host, port=port, threaded=True, debug=False)


if __name__ == "__main__":
    main()
