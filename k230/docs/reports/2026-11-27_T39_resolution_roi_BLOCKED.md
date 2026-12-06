# T39 K230 采集分辨率与 ROI 基线 — 收口报告

- 任务：t39「K230 采集分辨率与 ROI 基线测试（800×480 / 720p / 1080p）」
- Attempt：1，`d4ceb9b8-9874-473b-9959-97b498d082c1`
- 日期：2026-11-27
- 状态：**failed / BLOCKED: no K230 CDC / no real three-resolution data**
- 结论：脚本、纯逻辑单测、host 分析器和结果模板已完成；**三种分辨率的真实 FPS/JPEG/内存/FOV/px-per-mm 一行都没有**，因此本任务不能 PASS，也不能给默认分辨率/ROI/模型输入结论。

## 1. Preflight

- 任务板：t39 依赖 t4；t4 已以“camera PASS; LCD UNVERIFIED”收口，OV5647 CSI2 已在 T04 实机识别。
- 已有成果：`k230/camera_lcd/app_common.py`、`fps_stats.py`、`cli_utils.py`、`config.py`（`camera_id=2`）；`k230/docs/env_report.md`、`k230/docs/runbook_camera_lcd.md`；没有重复的分辨率基线实现。
- 复用：`app_common` 的 sensor/media 生命周期、`fps_stats` 的 ticks/percentile、`cli_utils` 参数解析；新增纯逻辑与板端采集，不引入第三方库。
- 范围：只写 `k230/**`；不 commit、不训练、不生成最终数据集；不接 P4、不 claim 下游。

## 2. 交付物

| 文件 | 说明 |
|---|---|
| `k230/camera_lcd/resolution_logic.py` | 纯几何/ROI/FOV/模型输入密度/推荐逻辑，无 machine/media 依赖 |
| `k230/camera_lcd/resolution_roi.py` | 板端三分辨率采集：单帧 JPEG、snapshot/save 计时、30 帧 FPS、内存、失败模式 `supported=false` |
| `k230/camera_lcd/host/analyze_resolution_roi.py` | host 分析：target_pixels/target_mm/distance_mm/ROI → FOV/px-mm/密度表/Markdown |
| `k230/camera_lcd/tests/test_resolution_logic.py` | 12 个逻辑单测 |
| `k230/docs/resolution_roi_baseline.md` | 方法、采集清单、结果模板；当前全部 `UNVERIFIED` |
| `k230/docs/evidence/resolution_roi/README.md` | 板端证据目录规范（空，未放仿真产物） |

## 3. 实际执行的验证

### 3.1 单元测试

```powershell
cmd /c "python -m unittest discover -s k230/camera_lcd/tests -p ""test_*.py"" -v 2>&1"
```

结果：`Ran 22 tests ... OK`，exit 0（T04 10 个 + T39 12 个）。

### 3.2 字节编译

```powershell
python -m py_compile k230/camera_lcd/resolution_logic.py k230/camera_lcd/resolution_roi.py `
  k230/camera_lcd/host/analyze_resolution_roi.py k230/camera_lcd/tests/test_resolution_logic.py `
  k230/camera_lcd/app_common.py k230/camera_lcd/fps_stats.py
```

结果：`PY_COMPILE_EXIT=0`。

### 3.3 离线管线（stub，**不是**板端证据）

用 `tests/offline_sim/stubs/media`、`K230_SIM=1`、`K230_SIM_FRAME_MS=5` 和
`t38_preview.jpg` 跑 `resolution_roi.main([...])`：

- 三模式均 `supported=true`、`simulated=true`，输出 `summary.json`/`metrics.csv`/3 张 JPEG；
- host 分析器加合成 target（`800x480=400,1280x720=640,1920x1080=960`，100 mm，300 mm）→ exit 0；
- 该结果只证明脚本/字段/公式可跑通；**不得**把 168/185 FPS、38,882 B 或 FOV 36.87° 当作 K230 实测。

### 3.4 板端状态

```powershell
Get-CimInstance Win32_SerialPort
Get-PnpDevice -PresentOnly | Where-Object { $_.InstanceId -match 'VID_1209|VID_1A86|CanMV|CH34' }
```

结果：只有 Bluetooth COM3/4/8/9/10/14；无 COM16、无 `VID_1209` CanMV、无 CH343/CH342。板子未枚举，故没有执行
`resolution_roi.py`，没有 800×480/720p/1080p 的真实数据。

## 4. 验收矩阵

| 验收项 | 结果 | 说明 |
|---|---|---|
| 三种分辨率有真实数据 | **FAILED** | 0/3；无 COM16，未执行板端脚本 |
| FOV / 像素密度可复算 | **UNVERIFIED** | 公式/分析器已交付，但没有 `target_pixels` 实测 |
| 明确推荐配置与限制 | **FAILED** | 无 FPS/内存/真实尺度，不能给默认分辨率/ROI/输入结论 |
| 无法测的模式标 UNVERIFIED | PASS | 文档和模板全部显式标 UNVERIFIED，未编造 |
| 只写 k230/**、不 commit | PASS | 未改其他域，未 commit |

## 5. 根因与下一步

- 根因：K230 的 USB CDC（COM16）在本轮开始前已消失；重新插 Type-C 后仍未枚举。没有串口就没有可信的 FPS/JPEG/内存/静态图，不能进入三分辨率测量。
- 不是脚本错误：离线 stub 已跑通；host 分析器已跑通；22 个单测通过。
- 恢复条件：用户重新插 K230 的 **OTG/CDC Type-C 数据口**（不是 CH342 UART 口），设备管理器出现 CDC COM；按
  `k230/docs/resolution_roi_baseline.md` §5 放直尺/棋盘格，记录 `target_mm`、每模式 `target_pixels`、`distance_mm`、对焦/光照。
- 恢复后步骤：部署 `resolution_logic.py`/`resolution_roi.py` 及 `camera_lcd` 依赖 → 跑三模式 → 复制 `summary.json`/JPEG/串口日志到
  `k230/docs/evidence/resolution_roi/` → 用 host 分析器回填 `resolution_roi_baseline.md` → 再开新 attempt，不在本 attempt 伪造 PASS。

## 6. 风险/限制

- 800×480 可能是 sensor 缩放模式，FPS/视场与 720p/1080p 不同；以实测为准。
- 固定 400×300 ROI 在三种分辨率下覆盖的物理范围不同；跨分辨率比较需按物理 ROI 缩放。
- 30 帧 FPS 是采集侧上限，不含 JPEG 写卡/推理；`gc.mem_free` 只作趋势。
- 没有真实缺陷样件，本任务不产生数据集、不训练、不做模型精度结论。

## 7. 证据与边界

- 代码/文档：见 §2；均未 commit。
- 不声称 `VERIFIED`、`HARDWARE_TESTED` 或 `PASS`；本报告是 BLOCKED 收口。
- 仿真产物只用于离线管线验证，未复制进 `k230/docs/evidence/resolution_roi/`。