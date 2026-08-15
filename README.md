# Mikan Aria2 下载助手
deepseek,nb！
从 [mikan.tangbai.cc](https://mikan.tangbai.cc/)（蜜柑计划镜像）抓取番剧磁链，推送到本地 aria2 下载。支持：

- **指定翻译组整体下载**：一键把某个番剧某个翻译组已发布的所有集数加入 aria2。
- **订阅追更**：订阅某番剧的某翻译组后，服务端每 15 分钟检查一次，发现新集自动下载；不补旧集。
- **跳过已下载**：按 infoHash 去重。SQLite 记录所有已发送过的任务；同时检查 aria2 中是否已有相同 infoHash 的任务（含正在下载的），避免重复。
- **下载进度**：插件弹窗实时显示任务进度（进度条、速度、种子数），每 2 秒自动刷新。
- **断点续传**：HTTP 任务 `continue=true` 断点续传；磁链任务保存种子元数据（`bt-save-metadata`），aria2 重启后直接续传无需重新联网。
- 搜索页勾选磁链直接发送。

## 目录结构

```
mikan-aria2/
├── server/                 # Python 本地服务
│   ├── app.py              # Flask API 入口 + 订阅调度
│   ├── config.py           # 配置管理
│   ├── aria2.py            # aria2 JSON-RPC 客户端
│   ├── store.py            # SQLite 记录（下载 + 订阅）
│   ├── mikan.py            # 蜜柑页面抓取/解析
│   └── requirements.txt
├── extension/              # Firefox 浏览器插件（Manifest V2）
│   ├── manifest.json
│   ├── content.js          # 页面注入按钮
│   ├── background.js       # 调用本地服务
│   ├── popup.html/js       # 弹窗：状态、订阅、最近发送
│   └── inject.css
├── scripts/
│   ├── install.sh          # 一键安装：systemd 用户服务 + 开机自启
│   └── aria2.conf.template
└── README.md
```

## 安装

### 1. 前置条件

- Linux（带 systemd）
- 已安装 `aria2c`（脚本会检测；`sudo apt install aria2` 可安装）
- Python 3.10+
- Firefox 102+

### 2. 运行安装脚本

```bash
cd ~/mikan-aria2   # 项目放在哪里都可以
bash scripts/install.sh
```

脚本会：

1. 安装 Python 依赖（flask、requests、beautifulsoup4）。
2. 创建/补齐 `~/.aria2/aria2.conf`：
   - 若不存在则生成，含随机 `rpc-secret`、`enable-rpc=true`、仅监听本机、默认下载目录 `~/Videos/mikan`。
   - 若已存在则**不覆盖**，只补齐 `enable-rpc`、`rpc-listen-all=false`、`rpc-secret`。
3. 创建 `~/.config/mikan-aria2/config.json`（本地服务配置）。
4. 写入并启用 systemd **用户**服务：
   - `aria2.service`
   - `mikan-aria2.service`
5. 执行 `loginctl enable-linger $USER` 实现开机自启（无需登录桌面）。

### 3. 验证

```bash
curl http://127.0.0.1:8777/api/health
```

返回：

```json
{
  "ok": true,
  "aria2": {"ok": true, "version": "1.36.0", ...},
  "download_root": "/home/you/Videos/mikan",
  "counts": {"downloads": 0, "subscriptions": 0}
}
```

### 4. 加载 Firefox 插件

1. 打开 `about:debugging#/runtime/this-firefox`
2. 点击 **临时载入附加组件**
3. 选择 `extension/manifest.json`

> 临时加载的插件重启浏览器后会消失。如需长期使用，可打包成 `.xpi` 后正式签名安装（或使用 Firefox ESR/Developer 的签名策略）。

## 使用

### 整体下载（指定翻译组）

1. 打开 <https://mikan.tangbai.cc/>。
2. 点击番剧封面展开该番剧的资源面板。
3. 每个翻译组标签旁会出现 **“本组全部”** 按钮。
4. 点击后，该翻译组已发布的所有集数会被依次加入 aria2（自动跳过已下载/已有任务的集数）。

### 订阅追更

1. 展开番剧面板。
2. 点击翻译组旁的 **“订阅”** 按钮。
3. 服务端每 15 分钟检查一次该翻译组的最新 50 集，发现新集自动加入 aria2。
4. 在插件弹窗中可查看/删除订阅。

> “本组全部”是一次性补全；“订阅”是持续追更，两者相互独立。想补旧集再点“本组全部”。

### 搜索页

在蜜柑搜索页的表格上方会注入 **“发送勾选到 aria2”** 按钮，勾选想要的行后点击即可。

## 配置

本地服务配置：`~/.config/mikan-aria2/config.json`

| 键 | 默认值 | 说明 |
| --- | --- | --- |
| `aria2_host` | `127.0.0.1` | aria2 RPC 地址 |
| `aria2_port` | `6800` | aria2 RPC 端口 |
| `aria2_secret` | 自动读 `~/.aria2/aria2.conf` | RPC 密钥 |
| `download_root` | `~/Videos/mikan` | 下载根目录，任务按 `番剧名/翻译组/` 存放 |
| `server_host` | `127.0.0.1` | 本地服务监听地址 |
| `server_port` | `8777` | 本地服务端口 |
| `check_interval_seconds` | `900` | 订阅检查间隔（秒） |
| `subscribe_initial_download` | `false` | 订阅时是否立即补全已有集数 |
| `aria2_pause_new_tasks` | `false` | 调试用：新任务以暂停状态添加 |

修改配置后重启服务：

```bash
systemctl --user restart mikan-aria2
```

## 服务管理

```bash
# 查看状态
systemctl --user status aria2 mikan-aria2

# 重启
systemctl --user restart aria2 mikan-aria2

# 查看日志
journalctl --user -u aria2 -u mikan-aria2 -f

# 停止/禁用
systemctl --user disable --now mikan-aria2 aria2
```

## API 概览

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/health` | 服务与 aria2 状态 |
| POST | `/api/download_group` | 整体下载某番剧某翻译组 |
| POST | `/api/subscribe` | 添加订阅 |
| GET | `/api/subscriptions` | 订阅列表 |
| DELETE | `/api/subscriptions/<id>` | 删除订阅 |
| POST | `/api/download_magnets` | 批量添加磁链（搜索页用） |
| GET | `/api/downloads?limit=50` | 最近发送记录 |
| GET | `/api/tasks` | aria2 当前任务列表（含进度/速度/状态） |

## 常见问题

- **插件按钮没出现**：刷新蜜柑页面；展开番剧后按钮在翻译组标签右侧。
- **提示无法连接本地服务**：确认 `systemctl --user status mikan-aria2` 正常，`curl http://127.0.0.1:8777/api/health` 可访问。
- **aria2 未连接**：确认 `~/.aria2/aria2.conf` 中 `enable-rpc=true`、`rpc-listen-port=6800`，且 `systemctl --user status aria2` 正常。
- **想修改下载目录**：编辑 `~/.config/mikan-aria2/config.json` 的 `download_root`，然后 `systemctl --user restart mikan-aria2`。
