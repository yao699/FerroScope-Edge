# PC 上位机演示 Runbook

> 目标：从 K230 采集 → P4 → C5 → 本地 MQTT → PC 上位机，完成一次可复现的演示。
> 模型冻结；本 Runbook 只覆盖 PC 主线，不改模型。

## 0.1 两种界面

**Web（演示主界面）**：

```powershell
& 'E:\Industrial monitoring\pc_host\.venv\Scripts\python.exe' `
  pc_host/web/server.py --host 127.0.0.1 --port 8000
```

浏览器打开 `http://127.0.0.1:8000`。局域网/手机演示再加 `--host 0.0.0.0` 并放行 8000/TCP。

**桌面版（回放/兜底）**：

```powershell
& 'E:\Industrial monitoring\algorithm\.venv\Scripts\python.exe' `
  pc_host/app/host.py --mqtt --broker 127.0.0.1
```

Web 与桌面版共用同一个 `host.db`/协议校验；不要同时写同一个 DB 来做演示。

## 0. 当前网络与端口

| 设备 | 地址/端口 |
|---|---|
| PC WLAN | `192.168.0.105`（以 `ipconfig` 为准） |
| C5 | `192.168.0.106` |
| MQTT broker | `192.168.0.105:1883`（以 `ipconfig` 为准） |
| K230 USB CDC | `COM16` |
| P4 | `COM12`（2026-12-06 当前；以设备管理器为准） |
| C5 USB | `COM5`（2026-12-06 当前；以设备管理器为准） |
| K230→P4 UART | K230 `JP1-10` → P4 `J2-38`，GND 共地 |
| P4↔C5 UART | P4 `GPIO10/11` ↔ C5 `IO4/IO5` |

## 1. 演示前自检

```powershell
& 'E:\Industrial monitoring\algorithm\.venv\Scripts\python.exe' `
  pc_host/app/preflight.py --broker 127.0.0.1 --port 1883 --db pc_host/storage/host.db
```

必须全部 `YES`：

- `python_module:serial`
- `python_module:paho.mqtt.client`
- `db_dir_writable`
- `disk_free`
- `broker_tcp`

## 2. 一键启动（broker + host）

```powershell
powershell -ExecutionPolicy Bypass -File pc_host/app/run_demo.ps1
```

脚本行为：

1. 若 `127.0.0.1:1883` 未监听，启动 `aedes`；
2. 跑 `preflight.py`，失败则停止；
3. 启动 `host.py --mqtt --broker 127.0.0.1`；
4. 关闭 UI 后，若 broker 是本脚本启动的，自动停止。

不自动启动 broker：

```powershell
powershell -ExecutionPolicy Bypass -File pc_host/app/run_demo.ps1 -NoBroker
```

## 3. 手工启动

终端 A（broker）：

```powershell
aedes start --host 0.0.0.0 --port 1883
```

终端 B（host UI）：

```powershell
& 'E:\Industrial monitoring\algorithm\.venv\Scripts\python.exe' `
  pc_host/app/host.py --mqtt --broker 127.0.0.1 --port 1883
```

无界面验证：

```powershell
& 'E:\Industrial monitoring\algorithm\.venv\Scripts\python.exe' `
  pc_host/app/host.py --mqtt --broker 127.0.0.1 --port 1883 --headless --duration 30
```

## 4. 演示步骤

1. 确认 C5 日志出现 `C5_WIFI status=CONNECTED`、`C5_MQTT CONNECTED`；
2. 确认 P4 日志为 `P4_BRIDGE_READY version=2`；
3. 在 K230 上运行 T13（保持 v4 基线脚本不动）；
4. PC Host 顶部显示 `source=mqtt:CONNECTED`；
5. 放 good 样件，观察 0 框；
6. 放 scratch 样件，观察结果（当前板端 v4 对 scratch 不稳定，演示时如实说明“链路基线、模型待重训”）；
7. 切到 `Alerts` / `Source events` 展示告警与断线恢复；
8. 切到 `Report` 展示延迟 p50/p95 与汇总；
9. `Export CSV` 导出本次记录。

## 5. 演示前归档

```powershell
& 'E:\Industrial monitoring\algorithm\.venv\Scripts\python.exe' `
  pc_host/app/archive_state.py
```

只复制，不删除；输出 `pc_host/storage/archive/<timestamp>/MANIFEST.json`。

## 6. 禁止事项

- 不要删除 `pc_host/storage/host.db` / `host.jsonl` 作为“清空演示”。
- 不要用 `Clear view` 当删除；它只清表格。
- 不要改 K230 v4 基线脚本或模型路径。
- 不要把 C5 切回公共 broker 作为正式演示。
- 不要在演示前重训/重量化模型。

## 7. 常见故障

| 现象 | 检查 |
|---|---|
| preflight `broker_tcp NO` | `aedes` 是否启动，防火墙 1883 |
| C5 不连 | C5 是否在 2.4G、C5 IP 是否 `192.168.0.106`、broker 是否为 `192.168.0.105:1883` |
| PC 收不到帧 | P4 `fwd` 是否增加，C5 `pub_ok` 是否增加 |
| UI 卡 | 点 `Pause`，检查 source 状态 |
| DB 太大 | 先 `archive_state.py`，再人工决定是否新建 DB |
### 两种角色登录

```powershell
python pc_host/web/server.py --host 0.0.0.0 --port 8000 --auth
```

- 用户模式账号 `user`，默认密码 `user123`；
- 开发者模式账号 `dev`，默认密码 `dev123`；
- 演示前用 `PC_HOST_USER_PASSWORD` / `PC_HOST_DEV_PASSWORD` 改密码；
- 用户模式只显示结果/趋势/设备状态，不显示原始帧和内部编号；
- 开发者模式保留帧记录、告警、事件、统计、报表和设置。
