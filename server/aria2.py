"""aria2 JSON-RPC 客户端。"""
from __future__ import annotations

import requests


class Aria2Error(Exception):
    pass


class Aria2Client:
    def __init__(self, host: str = "127.0.0.1", port: int = 6800, secret: str | None = None, timeout: int = 30):
        self.host = host
        self.port = port
        self.secret = secret or None
        self.timeout = timeout
        self.url = f"http://{host}:{port}/jsonrpc"

    def _call(self, method: str, params: list | None = None):
        if params is None:
            params = []
        payload = {
            "jsonrpc": "2.0",
            "id": "mikan-aria2",
            "method": method,
            "params": params,
        }
        if self.secret:
            # aria2 的 JSON-RPC 以 params 第一个元素携带 token
            payload["params"] = [f"token:{self.secret}"] + params
        try:
            resp = requests.post(self.url, json=payload, timeout=self.timeout)
            resp.raise_for_status()
            data = resp.json()
        except Exception as exc:  # noqa: BLE001
            raise Aria2Error(f"无法连接 aria2 ({self.url}): {exc}") from exc
        if "error" in data:
            raise Aria2Error(f"aria2 返回错误: {data['error']}")
        return data.get("result")

    def ping(self) -> bool:
        try:
            self.get_version()
            return True
        except Aria2Error:
            return False

    def get_version(self) -> dict:
        return self._call("aria2.getVersion")

    def add_uri(self, uris: list[str], options: dict | None = None) -> str:
        """添加磁链/链接，返回 gid。"""
        return self._call("aria2.addUri", [uris, options or {}])

    def pause(self, gid: str):
        return self._call("aria2.pause", [gid])

    def remove(self, gid: str):
        return self._call("aria2.remove", [gid])

    def tell_status(self, gid: str, keys: list[str] | None = None):
        params = [gid]
        if keys:
            params.append(keys)
        return self._call("aria2.tellStatus", params)

    def _list(self, method: str, limit: int = 2000) -> list[dict]:
        keys = [
            "gid", "status", "bittorrent", "dir", "totalLength", "completedLength",
            "downloadSpeed", "uploadSpeed", "files", "errorMessage", "numSeeders",
            "connections", "followedBy",
        ]
        # aria2.tellActive 只接受 [keys]；tellWaiting/tellStopped 接受 [offset, num, keys]
        if method == "aria2.tellActive":
            return self._call(method, [keys]) or []
        return self._call(method, [0, limit, keys]) or []

    def list_all_tasks(self) -> list[dict]:
        tasks = []
        seen = set()
        for method in ("aria2.tellActive", "aria2.tellWaiting", "aria2.tellStopped"):
            try:
                for task in self._list(method):
                    gid = task.get("gid")
                    if gid and gid not in seen:
                        seen.add(gid)
                        tasks.append(task)
            except Aria2Error:
                continue
        return tasks

    def find_task_by_infohash(self, info_hash: str) -> dict | None:
        """在 aria2 所有任务中按 infoHash 查找。找不到返回 None。"""
        target = info_hash.lower()
        for task in self.list_all_tasks():
            bt = task.get("bittorrent") or {}
            ih = (bt.get("infoHash") or "").lower()
            if ih and ih == target:
                return task
        return None
