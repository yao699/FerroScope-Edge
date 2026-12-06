# v8 三类模型部署（scratch / dent / stain，无 crack）

## 文件

- `t08_full_v8_3class_320_uint8.kmodel`：3,068,776 B，SHA-256 `b7c5c0373fab622bad863d0c2942585c0d13fcc68b1e41421f2aeb8f061f6b4b`
- `t13_v8_3class.py`：T13 推理脚本，3 类输出，`LABELS = ["scratch","dent","stain"]`

## 拷贝到 K230 SD 卡

1. 拔 K230 SD 卡，接电脑读卡器。
2. 复制：
   - `t08_full_v8_3class_320_uint8.kmodel` → `/sdcard/kpu_pipeline/models/t08_full_v8_3class_320_uint8.kmodel`
   - `t13_v8_3class.py` → `/sdcard/kpu_pipeline/t13_v8_3class.py`
3. 插回 K230，上电，CanMV IDE 连接 COM16。

## 运行

在 CanMV IDE 中打开 `/sdcard/kpu_pipeline/t13_v8_3class.py`，运行一次，确认：

```text
T13_RESULT ok
T13_DET ...
```

或命令行（CanMV IDE 更稳，mpremote 写大文件会断）：

```powershell
python -m mpremote connect COM16 exec "import sys; sys.path.insert(0,'/sdcard/kpu_pipeline'); import t13_v8_3class as t; t.run(['--trigger','software_bench','--conf','0.25'])"
```

## 约束

- 该模型只有 3 个类别，**不会输出 crack**；
- v4 四类模型保留在 `/sdcard/kpu_pipeline/models/t08_full_v4_320_uint8.kmodel`，不要覆盖；
- v8 尚未在 K230 实机验证；上板后先跑 10 张 good + 10 张 scratch，再决定是否接入主线；
- 训练数据中 crack 被并入 scratch，因此 v8 对“裂纹”和“划痕”不作区分。