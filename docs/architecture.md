# 架构

Neko Deck 是 Neko 三件套的只读聚合层。它不存业务数据，每次刷新都直接问实例的 API。

## 组件

```text
nekodeck/
├── config.py     DeckConfig / Instance；实例列表、管理 token
├── clients.py    三个适配器：cloud / gate / watch 的摘要
├── aggregate.py  并发 collect() 与事件墙 collect_alerts()
├── api.py        Handler（控制台、管理 API、透明代理）
├── server.py     build_app() / run()
├── cli.py        命令行
└── static/index.html   控制台
```

## 数据流

```text
浏览器 ──GET /api/v1/summary──> Deck
                                  ├─ 线程 A ─> cloud  /api/v1/health,stats,files
                                  ├─ 线程 B ─> gate   /api/v1/health,stats,services,devices,audit
                                  └─ 线程 C ─> watch  /api/v1/health,dashboard,report
                              <── 拼成 {instances:[...], totals:{...}} ──
```

- 每个实例用 `Remote`（`urllib` + Bearer token）访问，5 秒超时。
- 连接失败 / 超时 / 非 2xx 都翻译成 `status=down`，`detail` 带原始原因。
- `totals` 只统计在线实例，避免掉线把总数算成 0。

## 实例形状

`config.json`：

```json
{
  "host": "127.0.0.1",
  "port": 8840,
  "instances": [
    {"name": "cloud", "kind": "cloud", "url": "http://127.0.0.1:8787", "token": "neko_..."},
    {"name": "gate", "kind": "gate", "url": "http://127.0.0.1:9090", "token": "gate_..."},
    {"name": "watch", "kind": "watch", "url": "http://127.0.0.1:8811", "token": "watch_..."}
  ]
}
```

- `token` 只在服务端使用，列表 API 只返回 `has_token`。
- 透明代理只允许已登记实例，`/api/v1/proxy/<name>/<path>` 拼成 `url + path`。

## 事件墙

- watch：`/api/v1/alerts?limit=30` → `level=warn`（未处置）/`info`（已处置）。
- gate：`/api/v1/audit?limit=30`，状态码 ≥ 400 的事件；≥500 标 `error`，其余 `warn`。
- cloud：当前没有事件源。
- 按时间倒序合并，最多 100 条。

## 安全模型

- 控制台与 API 用 `~/.nekodeck/token`（`deck_` 前缀）；回环请求自动注入。
- 实例 token 存在 `config.json`（0600），不落日志。
- 代理不接收任意 URL，避免 SSRF / 开放代理。

## 里程碑

| 版本 | 内容 |
| --- | --- |
| v0.1.0 | M1：实例管理、并发聚合、事件墙、透明代理、控制台 |
| v0.2.0 | M2：跨实例统一搜索 |
| v0.3.0 | M3：定时巡检与日报 |
| v1.0.0 | M4：MCP 聚合视图 |
