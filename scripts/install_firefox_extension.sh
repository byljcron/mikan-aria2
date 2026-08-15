#!/usr/bin/env bash
# 把 Mikan Aria2 扩展安装到 Firefox 默认 profile（需要 root，因为当前环境 profile 目录只读）
#
# 用法:
#   sudo bash install_firefox_extension.sh
#
# 它会：
#   1. 打包扩展为 xpi（若 dist 下没有）
#   2. 复制到 Firefox 默认 profile 的 extensions 目录
#   3. 写入 user.js，关闭扩展签名强制（Firefox 正式版可能仍会阻止未签名扩展，
#      如果失败请改用 about:debugging 临时加载）
#   4. 可选地复制到 /usr/lib/firefox/distribution/extensions（系统级）
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
XPI="$PROJECT_DIR/dist/mikan-aria2.xpi"
ADDON_ID="mikan-aria2@local"

if [ "$(id -u)" -ne 0 ]; then
    echo "请用 root 运行：sudo bash $0" >&2
    exit 1
fi

# 1. 打包 xpi
if [ ! -f "$XPI" ]; then
    mkdir -p "$PROJECT_DIR/dist"
    ( cd "$PROJECT_DIR/extension" && zip -r -FS "$XPI" . -x '*.xpi' )
    echo "已打包: $XPI"
fi

# 2. 找到 Firefox 默认 profile
PROFILES_INI="$HOME/.mozilla/firefox/profiles.ini"
if [ ! -f "$PROFILES_INI" ]; then
    echo "找不到 $PROFILES_INI" >&2
    exit 1
fi
PROFILE_DIR="$(awk -F'=' '
    /^Default=1$/ { dflt=1; next }
    /^Path=/ { if (dflt) { sub(/\r$/, "", $2); print $2; exit } }
' "$PROFILES_INI")"

# 如果 awk 没找到 Default=1，就取第一个 Path
if [ -z "$PROFILE_DIR" ]; then
    PROFILE_DIR="$(awk -F'=' '/^Path=/ { sub(/\r$/, "", $2); print $2; exit }' "$PROFILES_INI")"
fi
case "$PROFILE_DIR" in
    /*) PROFILE_PATH="$PROFILE_DIR" ;;
    *)  PROFILE_PATH="$HOME/.mozilla/firefox/$PROFILE_DIR" ;;
esac
echo "Firefox profile: $PROFILE_PATH"

if [ ! -d "$PROFILE_PATH" ]; then
    echo "profile 目录不存在: $PROFILE_PATH" >&2
    exit 1
fi

# 3. 复制到 profile extensions
EXT_DIR="$PROFILE_PATH/extensions"
mkdir -p "$EXT_DIR"
cp -f "$XPI" "$EXT_DIR/$ADDON_ID.xpi"
chown "$(stat -c '%U:%G' "$PROFILE_PATH")" "$EXT_DIR/$ADDON_ID.xpi" 2>/dev/null || true
echo "已安装到: $EXT_DIR/$ADDON_ID.xpi"

# 4. 写 user.js 尝试关闭签名强制（部分正式版可能忽略此设置）
if ! grep -q 'xpinstall.signatures.required' "$PROFILE_PATH/user.js" 2>/dev/null; then
    echo 'user_pref("xpinstall.signatures.required", false);' >> "$PROFILE_PATH/user.js"
    echo "已写入 $PROFILE_PATH/user.js"
else
    echo "user.js 中已有 xpinstall.signatures.required 设置，跳过"
fi

# 5. 系统级安装（可选，对发行版打包的 Firefox 更稳）
DIST_EXT="/usr/lib/firefox/distribution/extensions"
if [ -d /usr/lib/firefox/distribution ]; then
    mkdir -p "$DIST_EXT"
    cp -f "$XPI" "$DIST_EXT/$ADDON_ID.xpi"
    echo "已复制到系统扩展目录: $DIST_EXT/$ADDON_ID.xpi"
fi

echo
echo "完成。请重启 Firefox 后到 about:addons 查看扩展是否启用。"
echo "如果被 Firefox 提示未签名/已禁用（正式版可能强制签名），请使用："
echo "  1. 打开 about:debugging#/runtime/this-firefox"
echo "  2. 点击“临时载入附加组件”"
echo "  3. 选择 $PROJECT_DIR/extension/manifest.json"
