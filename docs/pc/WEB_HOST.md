# PC Web Host

> 浏览器版上位机，复用桌面版的协议校验、SQLite、告警和来源事件。
> 模型在 K230 端；Web 只接收、存储、展示。

## 启动

一键启动（推荐）：

```powershell
.\pc_host\app\start_web.ps1
```

脚本会检查 venv、必要时启动 aedes、启动带登录的 Web host，并打开浏览器。

手动启动：

```powershell
& 'E:\Industrial monitoring\pc_host\.venv\Scripts\python.exe' `
  pc_host/web/server.py --host 127.0.0.1 --port 8000
```

浏览器打开：`http://127.0.0.1:8000`

局域网/手机访问（演示时再开）：

```powershell
& 'E:\Industrial monitoring\pc_host\.venv\Scripts\python.exe' `
  pc_host/web/server.py --host 0.0.0.0 --port 8000
```

然后访问 `http://192.168.0.105:8000`，并放行 Windows 防火墙 8000/TCP。
（IP 会随热点变化；以 `ipconfig` 的 WLAN IPv4 为准。）

## 依赖

已安装到 `pc_host/.venv`：

```text
fastapi
uvicorn
paho-mqtt
pyserial
pytest
httpx
```

桌面版仍使用 `algorithm/.venv` 或系统 Python。

## 视觉设计

- 侧边栏 + 顶栏 + KPI 卡片 + 主表 + 右侧态势栏；
- 深色工业监控风格，网格/光晕背景、状态呼吸灯；
- 原生 Canvas 实时图：延迟趋势、状态分布环、60 秒帧吞吐、小时堆叠柱；
- 实时动态列表、告警 Toast、演示模式、响应式布局；
- 无外部图表库，离线可用。

## 界面语言

- 页面标题、统计卡片、过滤、页签、表头、按钮、状态/类别/告警/来源事件均为中文；
- 原始 JSON 详情保留协议字段名（`message_id`、`status` 等），便于排障；
- 报表 `# PC 上位机运行摘要` 与表格表头已中文化。

## 告警设置与自动导出

- 右上角 `设置` 可改：
  - 连续未检测帧数、连续低置信帧数；
  - 低置信阈值、数据源超时、告警冷却；
  - 自动导出间隔（分钟，0 关闭）。
- 保存后立即生效；配置存 `pc_host/storage/web_config.json`。
- 自动导出写 `pc_host/storage/exports/auto_frames_*.csv` 与 `auto_report_*.md`。

## 局域网访问

默认只绑 `127.0.0.1`。手机/其他电脑访问：

```powershell
python pc_host/web/server.py --host 0.0.0.0 --port 8000
```

本机当前局域网 IP 为 `192.168.0.105`（以 `ipconfig` 为准），手机同一 Wi-Fi 打开：

```text
http://192.168.0.105:8000
```

若打不开，放行 Windows 防火墙 TCP 8000；不要把 `0.0.0.0` 暴露到不可信网络。

## 告警提示与演示模式

- 右上角 `告警 N` 徽标：新告警累计，进入“告警”页清零；
- 新告警弹出右下 toast，并短暂修改浏览器标题；
- `声音：关/开` 可切换提示音（WebAudio，需用户点击一次启用）；
- `演示模式`：隐藏筛选工具栏、放大卡片/表格，并尝试全屏；再次点击退出；
- 统计页 `导出小时统计` 下载 `hour,total,valid,ok` CSV。

## 页面

- **Frames**：实时帧表、分数、推理耗时、模型、message_id；
- **Search**：按 message_id / label / model / code 模糊检索；
- **Load older**：按 offset 分页加载历史（每页 100 条）；
- **Frame detail**：点击任意行，查看原始 JSON（Esc/点击遮罩关闭）；
- **Stats**：按小时统计 total/valid/ok，支持 6h/24h/72h/7d；
- **Alerts**：`NO_DETECTION` / `LOW_CONFIDENCE` / `SOURCE_STALE` / `SOURCE_RECOVERED`；
- **Source events**：MQTT/串口连接、断开、恢复；
- **Report**：Markdown 运行摘要（延迟 p50/p95、最近帧、告警）；
- 顶部：source/WS 状态、总数/有效/无效/延迟；
- 过滤：status、label、model、min score、since；
- `Pause`：暂停表格自动刷新，后台接收不停；
- `Clear view`：只清表格，不删数据库；
- `Export CSV`：按当前过滤条件导出。

## API

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/health` | 健康、source、计数 |
| GET | `/api/frames` | 最近帧 + summary；支持 status/label/model/min_score/since/q/limit/offset |
| GET | `/api/frames/{message_id}` | 单帧原始 JSON 详情 |
| GET | `/api/stats/hourly?hours=24` | 按小时 total/valid/ok |
| GET | `/api/summary` | 统计 + 延迟分位数 |
| GET | `/api/alerts` | 告警 |
| GET | `/api/events` | 来源事件 |
| GET | `/api/report` | Markdown 摘要 |
| GET | `/api/export.csv` | 当前过滤 CSV |
| WS | `/ws` | 新帧/告警/source 实时推送 |

## 验证

```powershell
& 'E:\Industrial monitoring\pc_host\.venv\Scripts\python.exe' -m pytest pc_host\tests -q
```

结果：`53 passed, 7 subtests passed`。

MQTT smoke：向 `industrial/k230/k230-lp4-01/detection` 发布一帧样例，`/api/frames` 返回 1 条有效帧、`inference_ms=19.0`。

## 安全边界

- 默认只绑 `127.0.0.1`；
- 局域网模式无登录，仅用于演示，不要暴露到公网；
- 不运行模型；
- 不删除生产 DB；演示前用 `archive_state.py` 归档。

## 与桌面版关系

- 桌面版 `pc_host/app/host.py` 保留：离线回放、串口调试、兜底；
- Web 版 `pc_host/web/server.py`：演示主界面；
- 两者共用 `HostStore` / `HostIngestor` / `k230_detection`，不复制协议逻辑。
## 登录与两种模式

Web 默认启动不带登录；演示/现场建议加 `--auth`：

```powershell
python pc_host/web/server.py --host 0.0.0.0 --port 8000 --auth
```

登录页：`http://127.0.0.1:8000/login`

| 账号 | 默认密码 | 进入模式 | 可见内容 |
|---|---|---|---|
| `user` | `user123` | 用户模式 | 监测概览、最近结果、缺陷分布、设备状态、最近 5 条结果 |
| `dev` | `dev123` | 开发者模式 | 帧记录、告警、数据源事件、统计、报表、设置、原始帧详情 |

生产/演示前用环境变量改密码：

```powershell
$env:PC_HOST_USER_PASSWORD = "换成你的用户密码"
$env:PC_HOST_DEV_PASSWORD = "换成你的开发者密码"
```

用户模式不显示原始帧、message_id、模型名和 JSON；后端 `/api/frames` 等开发者接口对 `user` 返回 403，不是仅前端隐藏。

退出登录：右上角“退出”。
