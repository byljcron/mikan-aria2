"""配置管理：默认配置 + config.json 覆盖 + aria2.conf 自动探测。"""
import json
import os
import re
import secrets
from pathlib import Path


DEFAULT_CONFIG = {
    "aria2_host": "127.0.0.1",
    "aria2_port": 6800,
    "aria2_secret": None,          # None 表示自动从 ~/.aria2/aria2.conf 读取
    "download_root": None,          # None 表示 ~/Videos/mikan
    "server_host": "127.0.0.1",
    "server_port": 8777,
    "check_interval_seconds": 900,  # 订阅检查间隔，15 分钟
    "subscribe_initial_download": False,  # 订阅时是否立即补全已有集数
    "aria2_pause_new_tasks": False,  # 调试用：新任务是否以暂停状态添加
}


def _config_dir() -> Path:
    return Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))


def _data_dir() -> Path:
    return Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))


def default_config_path() -> Path:
    return _config_dir() / "mikan-aria2" / "config.json"


def default_db_path() -> Path:
    return _data_dir() / "mikan-aria2" / "mikan.db"


def _resolve_download_root(value):
    if value:
        return str(Path(value).expanduser())
    return str(Path.home() / "Videos" / "mikan")


def parse_aria2_conf(path: Path) -> dict:
    """从 aria2.conf 中提取 rpc-secret / rpc-listen-port / dir。"""
    result = {}
    if not path.exists():
        return result
    try:
        text = path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return result
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip().lower()
        value = value.strip()
        if key == "rpc-secret":
            result["aria2_secret"] = value
        elif key == "rpc-listen-port":
            try:
                result["aria2_port"] = int(value)
            except ValueError:
                pass
        elif key == "dir" and "aria2_dir" not in result:
            result["aria2_dir"] = value
    return result


def generate_secret() -> str:
    return secrets.token_hex(16)


def load_config(path: Path | None = None) -> dict:
    """加载配置。config.json 不存在时自动创建默认配置。

    环境变量 MIKAN_ARIA2_CONFIG 可覆盖配置文件路径。
    """
    cfg = dict(DEFAULT_CONFIG)
    if path is None:
        path = Path(os.environ.get("MIKAN_ARIA2_CONFIG", default_config_path()))
    path = Path(path)

    # 自动探测 aria2.conf，作为低优先级默认值
    aria2_conf = parse_aria2_conf(Path.home() / ".aria2" / "aria2.conf")
    if aria2_conf.get("aria2_secret"):
        cfg["aria2_secret"] = aria2_conf["aria2_secret"]
    if aria2_conf.get("aria2_port"):
        cfg["aria2_port"] = aria2_conf["aria2_port"]

    if path.exists():
        try:
            user_cfg = json.loads(path.read_text(encoding="utf-8"))
            cfg.update({k: v for k, v in user_cfg.items() if k in cfg})
        except Exception:
            pass
    else:
        # 生成默认配置（不覆盖用户已存在的 aria2.conf）
        cfg["download_root"] = _resolve_download_root(cfg.get("download_root"))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    cfg["download_root"] = _resolve_download_root(cfg.get("download_root"))
    cfg["config_path"] = str(path)
    return cfg
