# pc_host · Python 上位机

Windows 可运行的检测结果接入与展示端，覆盖串口 / MQTT 接入、协议校验、实时展示、
SQLite/CSV 存储、统计图表与报告导出。

- 负责人：`pc_agent`
- 状态：**仅骨架**（目录占位）。协议在 T14 交付，可运行上位机与依赖锁定在 T20 交付。

## 目录约定

```text
pc_host/
├── app/        # 入口与界面：接入、展示、图表、导出
├── protocol/   # 统一 JSON 协议：schema.json + 校验器 + 双平台字段映射示例
└── storage/    # 存储层：SQLite 建表/写入、CSV 导出
```

## 约定

1. **单一协议来源**：字段定义只在 `pc_host/protocol/schema.json`；
   设备端实现与之对齐，任何变更先走 RFC（见根 `PROJECT_PLAN.md` 第 10 节）。
2. **依赖锁定**：`requirements.lock` 记录精确版本，Windows 上可一键安装；
   不引入未锁定依赖。
3. **可测试**：解析、校验、存储、统计逻辑与界面解耦，能在 `tests/` 里无硬件跑通。
4. **不伪造数据**：无设备时用显式标记的模拟报文（`--replay` 模式）演示，
   报告中标明是回放而非实测。
5. **输出不入库**：`results/`、`exports/`、`*.sqlite` 已被 `.gitignore` 排除。

## 计划中的入口（T20 完成后生效）

```powershell
python -m pc_host.app --port COM5 --baud 115200          # 串口接入（K230）
python -m pc_host.app --mqtt mqtt://127.0.0.1:1883 --topic vision/#   # MQTT 接入（P4/C5）
python -m pc_host.app --replay tests\data\samples.jsonl  # 回放演示（非实测）
```

以上命令当前**尚不可用**，请勿据此判断功能已完成。