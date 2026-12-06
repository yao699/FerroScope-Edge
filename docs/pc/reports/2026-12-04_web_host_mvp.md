# Web 上位机 MVP（2026-12-04）

## 目标

把 PC 主线从 Tkinter 桌面版扩展到浏览器版，桌面版保留作回放/兜底。

## 实现

- `pc_host/web/server.py`
  - FastAPI + Uvicorn；
  - MQTT 订阅 `/industrial/k230/+/detection`，复用 `HostIngestor` / `HostStore`；
  - REST：`/api/health`、`/api/frames`、`/api/summary`、`/api/alerts`、`/api/events`、`/api/report`、`/api/export.csv`；
  - WebSocket `/ws`：新帧、summary、alert、source 实时推送；
  - 静态页 `/`、`/static/*`。
- `pc_host/web/static/`
  - `index.html`：统计卡片、过滤、Frames/Alerts/Events/Report 四页；
  - `app.js`：WebSocket 自动重连、实时表格、暂停/清空、CSV；
  - `style.css`：深色工业 HMI 布局，窄屏自适应。
- `pc_host/tests/test_web.py`
  - REST/静态页/CSV/Report/WebSocket 初始 summary。

## 验证

```text
53 passed, 1 warning, 7 subtests passed
```

真实 Uvicorn smoke：

- `GET /api/health` → 200；
- `GET /` → 200；
- 向 `industrial/k230/k230-lp4-01/detection` 发布 1 帧样例；
- `GET /api/frames` → 1 条有效帧，`inference_ms=19.0`。

## 启动

```powershell
& 'E:\Industrial monitoring\pc_host\.venv\Scripts\python.exe' `
  pc_host/web/server.py --host 127.0.0.1 --port 8000
```

文档：[PC Web Host](docs/pc/WEB_HOST.md)。

## 追加：历史分页与检索

- `/api/frames` 新增 `offset`、`q`（message_id/label/model/code 模糊匹配）；
- Frames 页新增 `Search`、`Load older`（每页 100 条）；
- 测试：`53 passed, 7 subtests passed`；
- 本机 smoke：`total=18`，`q=crack` 命中 3 条。

## 追加：帧详情弹窗

- `HostStore.get(message_id)` 返回单帧 + 原始 JSON；
- `GET /api/frames/{message_id}`；
- Frames 表点击行打开详情弹窗，Esc/遮罩关闭；
- 本机 smoke：`k230-lp4-01:20250101_080550_350927:1` → `no_detection` / `t08_full_v4_320_uint8`。

## 追加：按小时统计

- `HostStore.hourly(hours)` 用 `substr(received_at,1,13)` 聚合；
- `GET /api/stats/hourly?hours=24`；
- 前端 Stats 页三色柱：total / valid / ok，窗口 6h/24h/72h/7d；
- smoke：24h 内 18 条。

## 追加：中文界面

- 页面标题、卡片、过滤、页签、表头、按钮、弹窗、统计页全部中文化；
- 状态/类别/告警类型/级别/来源状态显示中文；
- 报表标题改为 `# PC 上位机运行摘要`，表头与类别分布中文化；
- 原始 JSON 详情保留协议字段名，便于排障；
- 测试：`53 passed, 7 subtests passed`。

## 追加：告警提示、演示模式与统计导出

- 新告警：徽标累计、右下 toast、标题闪烁、可选提示音（默认关，需点击启用）；
- 告警页自动清零徽标；
- `演示模式`：隐藏筛选工具栏、放大卡片/表格、尝试全屏；
- 统计页新增 `导出小时统计`，接口 `/api/stats/hourly.csv?hours=24`；
- 测试：`53 passed, 7 subtests passed`；CSV 首行 `hour,total,valid,ok`。

## 追加：专业监控台视觉重构

- 侧边栏导航、顶栏、KPI 卡片、主内容 + 右侧态势栏；
- 深色工业风、状态呼吸灯、网格/光晕背景、响应式布局；
- 原生 Canvas：延迟 sparkline、状态分布环、60 秒帧吞吐、小时堆叠柱；
- 实时动态列表、数字滚动、告警 Toast、演示模式；
- 不引入前端框架/图表库，离线可运行；
- 测试：`53 passed, 7 subtests passed`。

## 追加：设置页、自动导出与局域网

- `设置` 弹窗可改告警阈值/冷却/自动导出间隔；配置持久化到 `pc_host/storage/web_config.json`；
- `PUT /api/config` 立即应用并重置告警计数；
- 自动导出线程按间隔写 `pc_host/storage/exports/auto_frames_*.csv` 与 `auto_report_*.md`；
- 支持 `--host 0.0.0.0` 局域网访问；文档给出 `http://192.168.0.106:8000`；
- 测试：`53 passed, 7 subtests passed`。

## 边界

- Web 不运行模型；
- 默认仅本机；局域网模式无登录；
- 不删除桌面版；
- 不与桌面版同时写同一个 DB 做演示。
## 追加：用户模式 / 开发者模式登录

- `/login` 登录页，两角色卡片；
- `user` 进入用户模式：监测概览、最近结果、缺陷分布、设备状态、最近 5 条结果；不显示原始帧/message_id/模型名/JSON；
- `dev` 进入开发者模式：保留全部帧、告警、事件、统计、报表与设置；
- 后端权限：`user` 调 `/api/frames`、`/api/export.csv` 等返回 403，不是纯前端隐藏；
- 默认账号 `user/user123`、`dev/dev123`，可用 `PC_HOST_USER_PASSWORD` / `PC_HOST_DEV_PASSWORD` 覆盖；
- 测试：`54 passed, 7 subtests passed`。
