#!/usr/bin/env bash
# 安装 Mikan Aria2 助手：aria2 systemd 用户服务 + 本地 Python 服务 + 开机自启
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SERVER_DIR="$PROJECT_DIR/server"
CONFIG_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/mikan-aria2"
ARIA2_CONF="$HOME/.aria2/aria2.conf"
DOWNLOAD_ROOT="${MIKAN_DOWNLOAD_ROOT:-$HOME/Videos/mikan}"
SYSTEMD_USER_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"

echo "==> 项目目录: $PROJECT_DIR"
echo "==> 下载根目录: $DOWNLOAD_ROOT"

# 1. 创建目录
mkdir -p "$CONFIG_DIR" "$HOME/.aria2" "$DOWNLOAD_ROOT" "$SYSTEMD_USER_DIR"

# 2. Python 依赖
if ! python3 -c 'import flask, requests, bs4' >/dev/null 2>&1; then
    echo "==> 安装 Python 依赖..."
    python3 -m pip install --user -r "$SERVER_DIR/requirements.txt"
else
    echo "==> Python 依赖已就绪"
fi

# 3. aria2 配置：不覆盖已有配置，只补齐 RPC 相关项
RPC_SECRET=""
if [ -f "$ARIA2_CONF" ]; then
    echo "==> 检测到已有 aria2 配置: $ARIA2_CONF"
    RPC_SECRET="$(grep -E '^\s*rpc-secret\s*=' "$ARIA2_CONF" | head -1 | sed 's/^[^=]*=//' | tr -d '[:space:]' || true)"
    if [ -z "$RPC_SECRET" ]; then
        RPC_SECRET="$(python3 -c 'import secrets; print(secrets.token_hex(16))')"
        printf '\n# Mikan Aria2 助手补充\nrpc-secret=%s\n' "$RPC_SECRET" >> "$ARIA2_CONF"
        echo "==> 已追加 rpc-secret"
    fi
    if ! grep -qE '^\s*enable-rpc\s*=\s*true' "$ARIA2_CONF"; then
        printf 'enable-rpc=true\n' >> "$ARIA2_CONF"
        echo "==> 已追加 enable-rpc=true"
    fi
    if ! grep -qE '^\s*rpc-listen-all\s*=' "$ARIA2_CONF"; then
        printf 'rpc-listen-all=false\n' >> "$ARIA2_CONF"
        echo "==> 已追加 rpc-listen-all=false"
    fi
else
    RPC_SECRET="$(python3 -c 'import secrets; print(secrets.token_hex(16))')"
    sed -e "s|__RPC_SECRET__|$RPC_SECRET|g" \
        -e "s|__DOWNLOAD_ROOT__|$DOWNLOAD_ROOT|g" \
        -e "s|__HOME__|$HOME|g" \
        "$PROJECT_DIR/scripts/aria2.conf.template" > "$ARIA2_CONF"
    echo "==> 已创建 aria2 配置: $ARIA2_CONF"
fi

# 模板的 input-file 指向 session 文件，须先创建空文件否则 aria2 启动失败
SESSION_FILE="$(grep -E '^\s*input-file\s*=' "$ARIA2_CONF" | head -1 | sed 's/^[^=]*=//' | tr -d '[:space:]' || true)"
if [ -n "$SESSION_FILE" ] && [ ! -e "$SESSION_FILE" ]; then
    touch "$SESSION_FILE"
    echo "==> 已创建 aria2 session 文件: $SESSION_FILE"
fi

# 4. mikan-aria2 服务配置（写入 aria2 地址和 secret）
if [ ! -f "$CONFIG_DIR/config.json" ]; then
    python3 - "$CONFIG_DIR/config.json" "$RPC_SECRET" <<'PY'
import json, sys
from pathlib import Path
p = Path(sys.argv[1])
p.parent.mkdir(parents=True, exist_ok=True)
p.write_text(json.dumps({
    "aria2_host": "127.0.0.1",
    "aria2_port": 6800,
    "aria2_secret": sys.argv[2],
    "download_root": str(Path.home() / "Videos" / "mikan"),
    "server_host": "127.0.0.1",
    "server_port": 8777,
    "check_interval_seconds": 900,
    "subscribe_initial_download": False,
    "aria2_pause_new_tasks": False,
}, ensure_ascii=False, indent=2), encoding="utf-8")
print("已创建配置:", p)
PY
else
    echo "==> 已存在服务配置: $CONFIG_DIR/config.json（如需修改 aria2 secret，请手动编辑）"
fi

# 5. 生成 systemd 用户服务
PY_BIN="$(command -v python3)"
ARIA2_BIN="$(command -v aria2c)"

cat > "$SYSTEMD_USER_DIR/aria2.service" <<UNIT
[Unit]
Description=Aria2 Download Manager (user)
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
ExecStart=$ARIA2_BIN --conf-path=$ARIA2_CONF
Restart=on-failure
RestartSec=5

[Install]
WantedBy=default.target
UNIT

cat > "$SYSTEMD_USER_DIR/mikan-aria2.service" <<UNIT
[Unit]
Description=Mikan Aria2 Download Helper Server (user)
After=aria2.service network-online.target
Wants=aria2.service network-online.target

[Service]
Type=simple
WorkingDirectory=$SERVER_DIR
ExecStart=$PY_BIN $SERVER_DIR/app.py
Restart=on-failure
RestartSec=5

[Install]
WantedBy=default.target
UNIT

echo "==> 已写入 systemd 用户服务"

# 6. 启用服务与开机自启
if command -v loginctl >/dev/null 2>&1; then
    loginctl enable-linger "$USER" >/dev/null 2>&1 || \
        echo "!! 无法启用 linger，请手动执行: loginctl enable-linger $USER"
fi
systemctl --user daemon-reload
systemctl --user enable --now aria2.service mikan-aria2.service

echo
echo "✅ 安装完成"
echo "   aria2 RPC:      http://127.0.0.1:6800/jsonrpc (secret=$RPC_SECRET)"
echo "   本地服务:        http://127.0.0.1:8777"
echo "   下载根目录:      $DOWNLOAD_ROOT"
echo
echo "   验证: curl http://127.0.0.1:8777/api/health"
echo "   Firefox 插件:    在 about:debugging#/runtime/this-firefox 中"
echo "                    选择“临时载入附加组件”，载入 $PROJECT_DIR/extension/manifest.json"
echo "   查看日志:        journalctl --user -u aria2 -u mikan-aria2 -f"
