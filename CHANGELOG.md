# Changelog

## v1.1.0 — 2026-11-30

一键部署。

- `nekodeck stack status|plan|up|down`：自动挑端口、初始化三件套、起进程、读 token 并登记
- `--dry-run` 预演命令，不碰文件系统
- 用 `python -m <包名>` 启动，绕开 nekocloud 与 nekohub 都叫 `neko` 的入口冲突


## v1.0.0 — 2026-11-30

M4：MCP 与收尾。路线图四个里程碑全部完成。

- `nekodeck mcp`：stdio MCP 服务器，六个只读工具（摘要 / 事件墙 / 搜索 / 单实例检查 / 日报 / 实例列表）
- 文档 `docs/mcp.md`：Claude Desktop 配置与工具表
- M1–M3 的能力保持不变：实例管理、并发聚合、事件墙、透明代理、跨实例搜索、巡检日报


## v0.3.0 — 2026-11-30

M3：定时巡检与日报。

- 后台每 5 分钟自动巡检一次，聚合快照存本地 `deck.db`（不复制实例数据）
- `nekodeck inspect` 手动巡检；`nekodeck daily [--date] [--json]` 看日报
- 日报：在线率、文件数变化、请求/错误/告警汇总、一句话结论
- API：`/api/v1/inspect`、`/api/v1/daily`、`/api/v1/snapshots`
- 控制台加「巡检与日报」面板，手动巡检按钮 + 今日摘要

## v0.2.0 — 2026-11-30

M2：跨实例搜索。

- 一个关键词同时问三个实例：云的文件全文、网关的审计记录、监控的告警消息
- API：`/api/v1/search?q=&limit=`；CLI：`nekodeck search`
- 控制台加搜索面板，支持 `?q=` 直达
- 掉线的实例进 `failures`，不打断其他结果

## v0.1.0 — 2026-11-30

第一个版本（M1）。

- 实例管理：`nekodeck instance add|ls|rm`，支持 cloud / gate / watch 三种实例
- 并发聚合：每个实例一个线程拉摘要，掉线只标 `status=down`，不拖垮整体
- 统一事件墙：nekohub 告警 + nekogate 错误审计合并成一条时间线
- 透明代理：`/api/v1/proxy/<实例>/<路径>` 转发到已登记实例（任意方法）
- 暗色控制台：总览卡片、事件墙、登记表单，15 秒自动刷新
- CLI：`init` / `serve` / `instance` / `summary` / `alerts` / `check` / `token`
- 零运行时依赖，标准库实现
