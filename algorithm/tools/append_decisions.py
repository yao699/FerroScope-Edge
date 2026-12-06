from pathlib import Path

ADD = """

## D-024 板端 letterbox 必须与训练一致（2026-12-03）

- **状态**：生效（Lead 实测）
- **问题**：CanMV 厂商 `YOLO11.config_preprocess()` 先对 400x300 ROI 补成 400x380 再压到 320x320，纵横比被拉伸；Ultralytics 训练用的是「等比缩放 + 上下对称补边」。同一张参考 ROI，float 模型在正确 letterbox 下 scratch=0.745，在厂商几何下只有 stain=0.24。
- **决策**：
  1. 板端预处理以训练几何为准：先补到 400x400（上下各 50，补 114），再等比缩放到 320x320。
  2. 用 `k230/kpu_pipeline/pp_fix.py` 覆盖 `YOLO11.config_preprocess`，不修改厂商库文件。
  3. 校验方式：PC 端两种几何 A/B 对比 `0.7445 / 0.7451`；AI2D 实测输出网格与 PC 一致到重采样核差异范围内。
- **影响**：所有上板推理脚本必须先 `import pp_fix`，否则结果不可与 PC 对比。
- **证据**：`k230/kpu_pipeline/pp_fix.py`、`k230/kpu_pipeline/ai2d_probe.py`、`dataset/raw/_tmp_ppfix.txt`。

## D-025 板端文件传输通道（2026-12-03）

- **状态**：生效（Lead 实测）
- **问题**：`mpremote fs cp` 写板恒为 0 字节；`mpremote exec` 超过约 250-320 字符即 `unexpected read during raw paste: b''`；每次 `mpremote` 会话都会重置板端 VM，运行时 patch 无法跨调用保留。
- **决策**：
  1. 小脚本用 base64 分块（100 字符/次）写入 `/sdcard/*.b64` 再用 `a2b_base64` 还原，实测可靠。
  2. 大文件用 `k230/tools/serial_put_fast.py`（普通 REPL，2048 字符/行，逐行等提示符）；单行超过 2 KB 会被静默截断，必须做最终 size 校验。
  3. 3 MB 级 kmodel 仍以 SD 卡拷贝为主，串口约 1.6 KB/s，仅作备用通道。
- **证据**：`k230/tools/serial_put_fast.py`、`k230/kpu_pipeline/det_decode.py` 上传记录。
"""

p = Path("docs/DECISIONS.md")
p.write_text(p.read_text(encoding="utf-8") + ADD, encoding="utf-8")
print("APPENDED", len(ADD))