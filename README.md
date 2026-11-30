<p align="center">
  <a href="https://github.com/AAAAyano206/nekodeck/actions/workflows/test.yml"><img alt="test" src="https://github.com/AAAAyano206/nekodeck/actions/workflows/test.yml/badge.svg"></a>
  <a href="https://github.com/AAAAyano206/nekodeck/releases"><img alt="release" src="https://img.shields.io/github/v/release/AAAAyano206/nekodeck"></a>
</p>

# Neko Deck ฅ(・ω・ฅ)

<p align="center"><img src="docs/screenshot.png" alt="Neko Deck 控制台" width="880"></p>

Neko 三件套的聚合总控台：一个面板看全你的云、网关和监控。

[nekocloud](https://github.com/AAAAyano206/nekocloud) 管文件，[nekogate](https://github.com/AAAAyano206/nekogate) 管入口，[nekohub](https://github.com/AAAAyano206/nekohub) 管指标——它们各自都有一块控制台，但想同时知道「云里有多少文件、网关今天报了几个错、监控有没有告警」时，得开三个标签页来回切。Neko Deck 把这三块收进一个面板：只读聚合 + 透明代理，不复制数据，也不替你管理凭据。

## 特性

| 能力 | 说明 |
| --- | --- |
| 三件套聚合 | 云（文件/占用/去重）、网关（请求/错误/服务/设备）、监控（CPU/内存/告警/探测）一张总览 |
| 统一事件墙 | 监控的告警 + 网关的错误请求合并成一条时间线，按级别标色 |
| 并发拉取 | 每个实例一个线程，掉线只标红不拖垮面板 |
| 跨实例搜索 | 一个关键词同时搜云的文件内容、网关的审计、监控的告警 |
| 定时巡检与日报 | 每 5 分钟把聚合结果存一份快照，按天算在线率、文件变化、请求/错误/告警 |
| MCP 接入 | `nekodeck mcp` 起 stdio MCP 服务器，AI 客户端直接看聚合视图 |
| 一键部署 | `nekodeck stack up` 自动挑端口、初始化三件套、起进程并登记；`down` 收掉 |
| 透明代理 | `/api/v1/proxy/<实例>/...` 把请求原样转发给实例，前端不用处理 CORS |
| 实例管理 | 名字、种类、地址、Bearer token 存在本地 `config.json`，token 只在服务端使用 |
| 零依赖 | 标准库 `ThreadingHTTPServer` + `urllib` + 单页 HTML |
| 暗色控制台 | 15 秒自动刷新，顶部 token 栏、卡片、事件墙、登记表单 |

## 安装

```bash
pipx install "git+https://github.com/AAAAyano206/nekodeck"
# 或者用 uv
uv tool install "git+https://github.com/AAAAyano206/nekodeck"
```

也可以从 [Releases](https://github.com/AAAAyano206/nekodeck/releases) 下载 wheel：

```bash
pip install nekodeck-0.1.0-py3-none-any.whl
```

## 快速开始

```bash
# 1. 初始化（数据目录默认 ~/.nekodeck）
nekodeck init --port 8840

# 2. 登记三件套（token 用各项目自己的）
nekodeck instance add cloud --kind cloud --url http://127.0.0.1:8787 --token "$NEKO_CLOUD_TOKEN"
nekodeck instance add gate  --kind gate  --url http://127.0.0.1:9090 --token "$NEKO_GATE_TOKEN"
nekodeck instance add watch --kind watch --url http://127.0.0.1:8811 --token "$NEKO_WATCH_TOKEN"

# 3. 起面板
nekodeck serve
# Neko Deck 起来了喵：http://127.0.0.1:8840
```

没装三件套也能玩：`nekodeck serve` 起一个空面板，点「登记实例」把任意一个已经在跑的服务加进来。

## 用法示例

```bash
# 一次性聚合摘要（适合脚本 / cron）
$ nekodeck summary
实例 3 个，在线 3 个；文件 4 个、占用 38 B；请求 70 次、错误 7 次；告警 1 条
  ✓ cloud      云     文件 4、占用 38 B（2.2 ms）
  ✓ gate       网关    请求 70、错误 7、服务 1 个（2.5 ms）
  ✓ watch      监控    CPU 10.2%、内存 72%、告警 1 条（3.4 ms）

# 事件墙：监控告警 + 网关错误
$ nekodeck alerts
[warn] gate       2026-11-30T09:10:11Z POST /api/v1/devices → 400（-）
[warn] gate       2026-11-30T09:10:11Z GET /cloud/api/v1/stats → 401（anonymous）
[warn] gate       2026-11-30T09:10:11Z GET /nope → 404（-）
[warn] watch      2026-11-30T09:09:43+00:00 坏掉的本地服务 最近 1 次探测全部失败

# 检查单个实例，看看它到底哪里不对
$ nekodeck check watch
{
  "name": "watch",
  "kind": "watch",
  "status": "ok",
  "data": { "values": { "cpu_percent": 10.2, ... }, ... }
}
```

## 命令

| 命令 | 说明 |
| --- | --- |
| `nekodeck init [--port] [--host]` | 初始化数据目录、生成管理 token |
| `nekodeck serve [--port] [--open]` | 起聚合面板 |
| `nekodeck instance add <名字> --kind cloud\|gate\|watch --url ... [--token ...]` | 登记实例 |
| `nekodeck instance ls` / `rm` | 列出 / 删除实例 |
| `nekodeck summary [--timeout]` | 一次性聚合摘要 |
| `nekodeck alerts [--limit]` | 事件墙（监控告警 + 网关错误） |
| `nekodeck search <关键词>` | 跨实例搜索（文件 / 审计 / 告警） |
| `nekodeck inspect` | 立即巡检一次，快照写进 `deck.db` |
| `nekodeck daily [--date] [--json]` | 当天日报（UTC 日期） |
| `nekodeck mcp` | 以 MCP stdio 服务器运行 |
| `nekodeck stack status\|plan\|up\|down` | 一键部署三件套（`--dry-run` 可预演） |
| `nekodeck check <名字>` | 检查单个实例，输出 JSON |
| `nekodeck token` | 打印管理 token |

## API

管理 token 走 `Authorization: Bearer <deck token>`（回环访问控制台时自动注入）。

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/v1/health` | 健康检查（免 token） |
| GET | `/api/v1/instances` | 实例列表（token 只返回有没有） |
| POST | `/api/v1/instances` | 登记 `{"name","kind","url","token"}` |
| DELETE | `/api/v1/instances/<名字>` | 删除实例 |
| POST | `/api/v1/instances/<名字>/check` | 单独检查一个实例 |
| GET | `/api/v1/summary?timeout=5` | 聚合摘要 |
| GET | `/api/v1/alerts` | 事件墙 |
| GET | `/api/v1/search?q=&limit=20` | 跨实例搜索 |
| POST | `/api/v1/inspect` | 立即巡检 |
| GET | `/api/v1/daily?date=` | 日报 |
| GET | `/api/v1/snapshots?limit=20` | 最近的巡检快照 |
| GET | `/api/v1/proxy/<实例>/<路径>` | 透明转发到实例（任意方法） |

## 架构

```text
nekodeck/
├── config.py     实例列表、管理 token、数据目录
├── clients.py    三个适配器：云 / 网关 / 监控的摘要（掉线翻译成 status=down）
├── aggregate.py  并发聚合、事件墙
├── api.py        标准库 ThreadingHTTPServer + 控制台 + 透明代理
├── server.py     启动入口
└── cli.py        命令行入口
```

Neko Deck 不存业务数据：`config.json` 里有实例列表和 token，`token` 是它自己的管理凭据。每次刷新都是去实例的 API 现场拉一遍，所以它看到的就是实例真实的当下。

更细的分层和扩展点见 [docs/architecture.md](docs/architecture.md)。

## 一键部署

三件套装在同一台机器上时，一条命令把它们拉起来：

```bash
# 先装好三件套（nekocloud / nekogate / nekohub），再：
nekodeck stack up
# ✓ cloud  端口 8788  pid 76680
# ✓ gate   端口 9091  pid 76682
# ✓ watch  端口 8812  pid 76684
# 三件套已登记到总控台，面板记得重启喵

nekodeck stack status   # 看装了没、跑没跑、登记没
nekodeck stack down     # 收掉并移除实例
```

会自动做这些事：挑空闲端口（默认 8787/9090/8811，被占用就顺延）、跑各自的 `init`、用 `python -m <包名>` 起进程（避开 `neko` 入口重名）、把各自的 token 读出来登记成实例。

## MCP

`nekodeck mcp` 会起一个只读的 MCP 服务器，六个工具：`deck_summary`、`deck_alerts`、`deck_search`、`deck_check`、`deck_daily`、`deck_instances`。Claude Desktop 的配置示例见 [docs/mcp.md](docs/mcp.md)。

## 安全边界

- 默认只监听 `127.0.0.1`，请不要把端口直接暴露到公网；要远程看就走 nekogate。
- `~/.nekodeck/config.json` 里存着各实例的 token（文件权限 0600），别提交到仓库。
- 透明代理只转发到已登记的实例地址，不接收任意 URL，避免变成开放代理。
- 事件墙是只读视图：处置告警、改规则仍然回到 nekohub 自己的控制台。

## 路线图

- [x] **M1**：实例管理、并发聚合、事件墙、透明代理、控制台（v0.1.0）
- [x] **M2**：跨实例统一搜索（云的文件 + 监控的告警 + 网关的审计），v0.2.0
- [x] **M3**：定时巡检与日报（快照对比、掉线趋势），v0.3.0
- [x] **M4**：MCP 暴露聚合视图，v1.0.0

## 开发

```bash
uv venv .venv && uv pip install -e ".[dev]"
.venv/bin/python -m pytest -q
```

## 发版

1. 改 `pyproject.toml` 和 `nekodeck/__init__.py` 的版本号
2. 在 `CHANGELOG.md` 里加一段 `## vX.Y.Z — 日期`
3. 提交并推送 main，然后打 tag：

```bash
git tag -a v0.2.0 -m "v0.2.0" && git push origin v0.2.0
```

`release.yml` 会校验 tag 与版本号一致，跑测试、构建 wheel/sdist 并创建 Release。
注意别把 tag 打在 `[skip ci]` 的 bot 提交上——GitHub 会跳过那次 push 的所有工作流。

## License

MIT
