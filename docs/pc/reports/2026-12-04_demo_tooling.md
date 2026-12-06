# PC 演示工具链（2026-12-04）

## 新增

- `pc_host/app/preflight.py`
  - 检查 pyserial / paho、DB 目录可写、磁盘空间、broker TCP；
  - 可选检查指定串口；
  - 支持 Markdown / JSON 输出，失败返回 1。
- `pc_host/app/archive_state.py`
  - 把 DB / JSONL / alerts / source events 复制到 `pc_host/storage/archive/<timestamp>/`；
  - 生成 `MANIFEST.json`（size + SHA-256）；
  - 只复制，不删除。
- `pc_host/app/run_demo.ps1`
  - 若 1883 未监听，启动 aedes；
  - 跑 preflight，失败停止；
  - 启动 host UI；
  - 退出时只停止本脚本启动的 broker。
- `docs/pc/DEMO_RUNBOOK.md`
  - 网络/端口、启动、演示步骤、归档、禁止事项、常见故障。

## 验证

```text
51 passed, 7 subtests passed in 0.89s
```

preflight 实测（本地 broker 已启动）：

```text
python_module:serial               YES
python_module:paho.mqtt.client     YES
db_dir_writable                    YES
disk_free                          YES
broker_tcp                         YES
-> PASS
```

## 说明

- 模型冻结；演示工具不涉及训练/量化。
- `archive_state.py` 不删除生产 DB；`Clear view` 只清表格。
- 一键脚本默认使用 `algorithm/.venv/Scripts/python.exe`（若存在），否则用 `python`。