# MCP 接入

Neko Deck 内置一个 MCP（Model Context Protocol）服务器，让支持 MCP 的 AI 客户端直接看三件套的聚合视图。

## 启动

```bash
nekodeck mcp
```

它从 `~/.nekodeck/config.json` 读实例，用 stdio 收发按行 JSON-RPC。

## Claude Desktop 配置

在 `~/Library/Application Support/Claude/claude_desktop_config.json` 里加：

```json
{
  "mcpServers": {
    "nekodeck": {
      "command": "/Users/你/.local/bin/nekodeck",
      "args": ["mcp"]
    }
  }
}
```

## 工具

| 工具 | 参数 | 返回 |
| --- | --- | --- |
| `deck_summary` | — | 在线实例、文件数、云占用、请求/错误、告警数 |
| `deck_alerts` | `limit`（默认 50） | 统一事件墙（监控告警 + 网关错误） |
| `deck_search` | `query`、`limit`（默认 20） | 跨实例搜索结果 |
| `deck_check` | `name` | 单个实例的自己的摘要 |
| `deck_daily` | `date`（YYYY-MM-DD，默认今天 UTC） | 巡检日报 |
| `deck_instances` | — | 实例列表（不含 token 本身） |

## 边界

- 工具是只读的：不登记/删除实例、不改规则、不处置告警。
- 返回的是聚合视图，不复制实例数据；实例掉线时对应部分显示 `status=down`。
- token 只在本机 `config.json` 里，MCP 输出不会带出 token 原文。
