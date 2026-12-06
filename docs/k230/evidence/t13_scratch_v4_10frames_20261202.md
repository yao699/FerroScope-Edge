# T13 scratch 复测（v4 基线，10 帧）

- 日期：2026-12-02 20:30 左右（Asia/Shanghai）
- 设备：K230 01Studio CanMV-K230-LP4-V3.0，COM16
- 模型：`/sdcard/kpu_pipeline/models/t08_full_v4_320_uint8.kmodel`，3,069,096 B，SHA-256 `09F509D4DDE8E5DA604CFDFFF0D2CEEFE8FCA3EBB28D8E1C7E43D1E53C0A5263`
- pipeline：`t13_pipeline.py`，chn1 400×300，`rgb888p_size=[400,300]`，conf 0.25
- 样件：用户放置的 scratch 样件
- 触发：`software_bench`（软件触发，非光电）

## 结果

| # | run_id | 状态 | 框数 | 类别 |
|---|---|---|---|---|
| 1 | `083036_1836700` | ok | 3 | crack |
| 2 | `083040_1841058` | ok | 1 | crack |
| 3 | `083044_1845408` | ok | 2 | crack |
| 4 | `083049_1849761` | no_detection | 0 | — |
| 5 | `083053_1854103` | ok | 3 | crack |
| 6 | `083057_1858468` | ok | 2 | crack |
| 7 | `083102_1862832` | ok | 1 | crack |
| 8 | `083106_1867191` | ok | 1 | crack |
| 9 | `083111_1871585` | no_detection | 0 | — |
| 10 | `083115_1875947` | ok | 1 | crack |

- 合计：**14 框，全部 crack，0 scratch**；8/10 帧有框，2/10 无框。
- 单帧 total 1909–1951 ms，inference 19 ms，load 745–747 ms，stop 993–995 ms。

## 结论

v4（四类）在 scratch 样件上仍把划痕判成 crack，未检出 scratch。该结果与之前 10 帧 scratch 复测一致，说明当前 v4 模型不能用于 scratch 类。基线未改动。