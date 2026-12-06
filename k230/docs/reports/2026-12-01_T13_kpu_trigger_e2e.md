# T13 — K230 KPU 实机推理与光电触发输出

- 日期：2026-12-01
- 板卡：01Studio CanMV-K230-LP4-V3.0，OV5647 CSI2，CanMV v1.8-85-g80daa49
- 主机：Windows 11，COM16（`1209:abd1`）
- 结论：**IMPLEMENTED / 真实板端软件触发端到端 PASS / 真实光电触发 UNVERIFIED / 精度未评估 / 非 VERIFIED**
- 未 commit；仅写 `k230/**`。

## 1. Preflight

| 检查项 | 结果 |
|---|---|
| 任务板 | t13 已认领，attempt 2；依赖 t11/t4/t36 均完成 |
| 已有成果 | T11 uint8 kmodel、T36 触发/去抖逻辑、T39 800×480 RGB565 + ROI 400×300 基线 |
| 复用判断 | 复用官方 `libs.YOLO.YOLO11`、`AI2D`、`ai2d`、T36 `trigger_logic/board_pin`；不重写后处理/NMS，不训练 |
| 范围 | `k230/kpu_pipeline/**`、`k230/docs/**`；未改 algorithm/pc/其他域 |
| 硬件 | 相机/板卡在线；光电传感器未接线；LCD 未接 |

## 2. 尝试历史

- **Attempt 1** `361c345e…`：Python 层 800×480 整帧 `to_rgb888()`/切片导致 USB CDC 复位，COM16 消失；无结果。报告 `2026-12-01_T13_kpu_trigger_e2e_BLOCKED.md`。
- **Attempt 2** `34827235…`：按 Captain 约束改用 **sensor chn1 400×300**，不转换整帧；完成真实端到端。

## 3. 实现

```text
OV5647 → chn0 800×480 RGB565（未转换）
       → chn1 400×300 RGB565 → RGB888 → CHW uint8 [3,300,400]
       → YOLO11.config_preprocess (AI2D pad/resize) → KPU uint8
       → YOLO11.postprocess (yolov5_det_postprocess/NMS) → JSON
```

关键点：

- chn1 必须先 `set_pixformat(Sensor.RGB888, chn=CAM_CHN_ID_1)` 再 `run()`；否则
  `RuntimeError: sensor(0) chn(1) pixel format not set before run`。
- `set_framesize` 必须用 `width=`/`height=`/`chn=`；位置参数会把 720 当 chn。
- chn1 实际为 RGB565；`to_rgb888()` 得到 3 通道，但该对象 `save()` 报
  `OSError: current format not support save function!`；保存改用 RGB565 copy。
- 相机必须先 `sensor.run()`；只 `MediaManager.init()` 后 snapshot 报
  `sensor(0) snapshot chn(0) failed(3)`。
- 模型在 `sensor.stop()` 后加载，避免相机缓冲与模型峰值；模型常驻/连续流未验证。
- 触发：软件模式产生 50 ms 有效脉冲，走 T36 `DebouncedTrigger` 同一路径；
  GPIO 模式使用 GPIO52/下降沿/10 ms 去抖/20 ms 释放；真实传感器未接。

## 4. 真实结果

运行命令：

```powershell
python -m mpremote connect COM16 exec "exec(open('/sdcard/kpu_pipeline/t13_pipeline.py').read())"
```

4 次真实运行（软件触发）：

| run | total ms | infer ms | load ms | dets | JPEG B |
|---|---:|---:|---:|---:|---:|
| 1 | 1856 | 20 | 742 | 4 | 26,388 |
| 2 | 1853 | 19 | 737 | 2 | 26,327 |
| 3 | 1867 | 19 | 743 | 3 | 26,164 |
| 4 | 1864 | 20 | 743 | 10 | 26,225 |

run4 分段：`trigger_to_capture=10`、`snapshot=0`、`convert=3`、`save=51`、
`chw=10`、`preprocess=1`、`inference=20`、`postprocess=1`、`stop=996`、`deinit=0`。
**T54 语义修正**：这里的 `trigger_to_capture=10` 是旧实现“触发→采集阶段结束”，
不是 T54 之后的“触发→snapshot 返回”；新运行值会略大（包含 snapshot 调用本身），
两者不能直接比较。
冷启动单次约 **1.86 s**；主要开销 `sensor.stop()` 约 **1.0 s**、模型加载约
**0.74 s**、保存约 50 ms；KPU 前向 **19–20 ms**。**不能把 20 ms 写成端到端 FPS。**

输出：`[1,8,2100]`，dtype `102`（float32）；输入 `[3,300,400]`；ROI JPEG
400×300。检测分数 0.2522–0.5034；无真值，**精度未评估**，不能据此判断漏检/误检。

内存：`free_before≈3.89 MB`、`free_after_load≈3.85 MB`、`free_end≈3.88 MB`
（相机缓冲不完全计入 `gc.mem_free()`）。未出现 Attempt 1 的整帧转换复位。

## 5. 触发证据

- 软件触发：4/4 次 `trigger_id=1`、`status=ok`、`hardware_trigger=false`。
- GPIO 模式未接线：

```text
T13_RESULT timeout rc 2
T13_ERROR no trigger event within 1.000 s
```

只证明 GPIO52 轮询/去抖/超时路径，**不是光电触发 PASS**。

## 6. 证据与校验

`k230/docs/evidence/t13/`：

| 文件 | 大小 | SHA-256 |
|---|---:|---|
| `t13_run1.json` | 1,605 | `612be9cf827ed6fcbb9d886ec84e473ce8bac7866806b35cc50e4b1438e27ec2` |
| `t13_run1_roi.jpg` | 26,388 | `63a4dd5b13b5321f3b2a4e9cc41901846e266a0836c3f8bd7faf4805f89e91f2` |
| `t13_run2.json` | 1,411 | `f948cb381670f283f35a72189b88e0f9fc8facb6fb06b36d3d28d217a6fb46b7` |
| `t13_run2_roi.jpg` | 26,327 | `24075964046d5e8a0dde1e8598e220f91167cc5236e085b2ee9e22f2a287ecfd` |
| `t13_run3.json` | 1,503 | `a393336a64f88c37dcfe79983dbaf54a295394d59c0aafaef50f8f36c08272f4` |
| `t13_run3_roi.jpg` | 26,164 | `61a60829b61a9e405a578fe71fdb75c43cd0197628aebcb9f7450d01e543594f` |
| `t13_run4.json` | 2,201 | `f016e806556ccff483a08a0b7b2295c7c602e2eaa767b8f13e1c8430420eec8e` |
| `t13_run4_roi.jpg` | 26,225 | `3ae9551d676b4729beafee011d683218192479049442eaba2f5e5eefe551d84d` |
| `t13_gpio_timeout.json` | 805 | `91017a27b256aa5d82995c67f333792545b3ca93c7fdfe382b62abc663dbe47a` |

校验命令：

```powershell
python k230\kpu_pipeline\tests\verify_t13.py
```

输出：`T13_ASSERT_OK`；每张 JPEG 400×300 RGB、SHA 与 JSON 一致、输出
`[1,8,2100]`、框在 ROI 内、GPIO 超时可复现。

## 7. 验收矩阵

| 要求 | 结果 |
|---|---|
| 真实相机取帧 | PASS：OV5647 chn1 400×300，JPEG 可打开 |
| KPU 实机推理 | PASS：T11 uint8 kmodel，输出 `[1,8,2100]`，19–20 ms/次 |
| 后处理/NMS/结构化输出 | PASS：类别/分数/框 JSON；无真值，精度未评 |
| 由光电触发驱动 | **UNVERIFIED**：软件台架走同一逻辑；GPIO 只验证超时，真实传感器未接 |
| 逐段计时 | PASS：wait/capture/convert/stop/load/chw/pre/infer/post/total |
| 不伪造 | 无合成样张、无实机触发 PASS、无精度结论 |
| 整体 | **IMPLEMENTED，非 VERIFIED** |

## 8. 已知限制

1. 真实光电触发未接线；GPIO52 正式接线需隔离/光耦/钳位并由 Lead/用户批准。
2. 单次冷启动 1.86 s，`sensor.stop()` 占 1.0 s；连续流/实时 FPS 未验证。
3. 精度未评估：无金属样件、无标注真值；暗场景下 10 个低分框可能是误检。
4. 曝光仍 30,004.83 µs，运动件拖影风险；未做低曝光+补光试验。
5. 板 RTC 未校时，JSON 时间显示 2025-01-01；只作相对标记。

## 9. 下一步

- 接真实光电传感器（隔离侧）后，用 `--trigger gpio` 跑 20 次遮挡，记录
  `trigger_id/capture_ok/latency`，与软件台架对比。
- 若需要连续检测：让模型常驻、相机保持 `run()`，只在触发时 snapshot，
  避免每次 `stop/deinit`；重新做内存/稳定性测试。
- 需要精度时：用有真值的金属样件与 T08/T11 口径评估，不在本任务内声称。