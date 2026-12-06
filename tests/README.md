# tests · 测试

上位机与协议的自动化测试，以及双平台联调的集成/端到端用例。

- 负责人：`pc_agent`
- 状态：**已有首批用例**。`tests/unit/` 下 T14 协议校验器 40 个用例通过（含 T13 真实证据回放）；其余模块随任务补充。

## 目录

```text
tests/
├── unit/         # 纯逻辑：协议校验、字段映射、存储、统计
├── integration/  # 多模块协作：串口/MQTT 接入 + 存储 + 导出（可用假设备/回放）
└── e2e/          # 双平台同测试集评测流程（需硬件或录制的报文）
```

## 约定

1. 命名 `test_<被测对象>.py`，用例名写清"场景_期望"。
2. 无硬件也必须能跑：硬件相关用例用回放报文或跳过标记（`skipif` 说明原因）。
3. 不把测试写成"只看不校验"：断言具体字段、数量、错误类型。
4. 运行方式（pytest 未安装，当前统一用标准库 unittest；T20 定稿后在根 `README.md` 同步）：

```powershell
python -m unittest discover -s tests\unit -v
python -m unittest discover -s pc_host\tests -v
```

5. 测试数据放 `tests/data/`，体积小的文本样本可入库；图片/视频按 `.gitignore` 规则不入库。