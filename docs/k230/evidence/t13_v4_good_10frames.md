# T13 v4 good 10 帧板端测试

- 日期：2026-12-02
- 板卡：01Studio CanMV-K230-LP4-V3.0，COM16
- 模型：`/sdcard/kpu_pipeline/models/t08_full_v4_320_uint8.kmodel`
  - 3,069,096 B
  - SHA-256 `09F509D4DDE8E5DA604CFDFFF0D2CEEFE8FCAEBB28D8E1C7E43D1E53C0A5263`
- 触发：`software_bench`（软件触发，非光电硬件触发）
- 样件：good 样件，用户放在 K230 下方
- 结果：10/10 帧 `status=ok`，`T13_DET []`，**0 个检测框，0/10 误报**
- 时间：每帧 total 1946–1989 ms；stop 993–994 ms；load 736–740 ms；inference 19 ms
- 原始控制台：`docs/k230/evidence/t13_v4_good_10frames_console.txt`
- 说明：本次只证明 good 样件在 v4 上无误报；尚未测 scratch/dent/crack/stain 四类，也尚未走 P4/C5/MQTT。