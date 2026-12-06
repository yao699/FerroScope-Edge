#!/usr/bin/env python3
"""Host-side analysis for the T39 resolution/ROI baseline.

Input is the JSON summary produced by ``k230/camera_lcd/resolution_roi.py`` on
the board.  The board can measure timing/JPEG/memory but cannot know physical
scale; this tool combines the board record with a measured target span.

Example (target: a 100 mm ruler span measured as 400 px at 800x480, 640 px at
1280x720 and 960 px at 1920x1080, target plane 300 mm from the lens):

    python k230/camera_lcd/host/analyze_resolution_roi.py \
        --summary k230/docs/evidence/resolution_roi/summary.json \
        --target-mm 100 \
        --target-pixels 800x480=400,1280x720=640,1920x1080=960 \
        --distance-mm 300 \
        --roi 400x300 \
        --out k230/docs/resolution_roi_baseline.md

Without ``--target-pixels`` the tool still reports timing/JPEG/memory and
explicitly leaves FOV/px-per-mm UNVERIFIED: it never invents a scale.
"""

import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import resolution_logic as rl  # noqa: E402


def _fmt(value, digits=2):
    if value is None:
        return "UNVERIFIED"
    if isinstance(value, float):
        return ("%%.%df" % digits) % value
    return str(value)


def _load(path):
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def _target_for(mode, mapping, global_value):
    try:
        key = rl.parse_mode(mode) if isinstance(mode, str) else tuple(mode)
    except (TypeError, ValueError):
        key = None
    if key is not None and key in mapping:
        return mapping[key]
    if global_value is not None:
        return global_value
    return None


def _mode_rows(summary, target_pixels, target_mm, distance_mm, roi, inputs):
    rows = []
    for raw in summary.get("rows", []):
        row = dict(raw)
        mode = row.get("mode")
        width = int(row.get("image_width") or 0)
        height = int(row.get("image_height") or 0)
        row["physical"] = False
        target = _target_for(mode, target_pixels, None)
        if row.get("supported") and width > 0 and height > 0 and target and target_mm:
            try:
                geom = rl.geometry_for_mode(
                    mode, target, target_mm, roi[0], roi[1],
                    distance_mm=distance_mm, model_inputs=inputs)
                row.update({
                    "physical": True,
                    "px_per_mm": geom["px_per_mm"],
                    "fov_mm": geom["fov_mm"],
                    "fov_deg": geom.get("fov_deg"),
                    "roi_rect": geom["roi"],
                    "density_gain": geom["density_gain"],
                    "model_table": geom["model_table"],
                })
            except ValueError as exc:
                row["geometry_error"] = str(exc)
        rows.append(row)
    return rows


def _markdown(summary, rows, target_mm, distance_mm, roi, inputs):
    lines = []
    lines.append("# T39 K230 采集分辨率与 ROI 基线")
    lines.append("")
    lines.append("由 `k230/camera_lcd/host/analyze_resolution_roi.py` 生成；"
                 "数据来源为板端 `resolution_roi.py` 的 summary。")
    lines.append("")
    lines.append("- Board: `%s`" % summary.get("board", {}).get("board", "UNVERIFIED"))
    lines.append("- Sensor expected: `%s`" % summary.get("board", {}).get("sensor_expected", "UNVERIFIED"))
    lines.append("- CanMV/固件: `%s`" % summary.get("board", {}).get("firmware_target", "UNVERIFIED"))
    lines.append("- 采集帧数/模式: %s" % summary.get("frames_per_mode", "UNVERIFIED"))
    lines.append("- 目标物理宽度: %s mm" % target_mm if target_mm else "- 目标物理宽度: UNVERIFIED")
    lines.append("- 目标平面距离: %s mm" % distance_mm if distance_mm else "- 目标平面距离: UNVERIFIED")
    lines.append("- ROI: %dx%d (centered)" % roi)
    lines.append("- 模型输入宽度候选: %s" % ", ".join(str(x) for x in inputs))
    lines.append("")
    lines.append("## 1. 采集时序、JPEG 与内存")
    lines.append("")
    lines.append("| mode | supported | fps_30 | snapshot_ms | save_ms | JPEG bytes | mem_free before→after |")
    lines.append("|---|---|---|---|---|---|---|")
    for row in rows:
        mem = "%s → %s" % (_fmt(row.get("mem_free_before"), 0), _fmt(row.get("mem_free_after"), 0))
        lines.append("| %s | %s | %s | %s | %s | %s | %s |" % (
            row.get("mode"), "yes" if row.get("supported") else "NO",
            _fmt(row.get("fps_30"), 2), _fmt(row.get("snapshot_ms"), 1),
            _fmt(row.get("save_ms"), 1), _fmt(row.get("image_bytes"), 0), mem))
        if row.get("error"):
            lines.append("| | error | `%s` | | | | |" % row["error"].replace("|", "\\|"))
    lines.append("")
    lines.append("## 2. FOV / 像素密度")
    lines.append("")
    if not any(row.get("physical") for row in rows):
        lines.append("**UNVERIFIED**：未提供可用的 `--target-pixels`（或模式不支持），"
                     "因此没有 FOV / px-per-mm。不得用猜测值代替。")
    else:
        lines.append("| mode | px/mm | FOV mm | FOV deg | ROI px/mm | ROI 密度增益 |")
        lines.append("|---|---|---|---|---|---|")
        for row in rows:
            if not row.get("physical"):
                lines.append("| %s | UNVERIFIED | UNVERIFIED | UNVERIFIED | UNVERIFIED | UNVERIFIED |" % row.get("mode"))
                continue
            lines.append("| %s | %s | %s | %s | %s | %s× |" % (
                row["mode"], _fmt(row.get("px_per_mm"), 3), _fmt(row.get("fov_mm"), 2),
                _fmt(row.get("fov_deg"), 2), _fmt(row.get("px_per_mm"), 3),
                _fmt(row.get("density_gain"), 2)))
    lines.append("")
    lines.append("## 3. 全图 resize vs ROI crop（模型输入）")
    lines.append("")
    lines.append("有效像素密度 = px/mm × 模型输入宽度 / 源宽度；ROI 裁切后源宽度变为 ROI 宽度，"
                 "因此密度增益为 `image_width / roi_width`。")
    lines.append("")
    for row in rows:
        if not row.get("physical") or not row.get("model_table"):
            continue
        lines.append("### %s" % row["mode"])
        lines.append("")
        lines.append("| model input | full px/mm | ROI px/mm | ROI gain |")
        lines.append("|---|---|---|---|")
        for item in row["model_table"]:
            lines.append("| %d | %.3f | %.3f | %.2f× |" % (
                item["model_input"], item["full_px_per_mm"],
                item["roi_px_per_mm"], item["roi_gain"]))
        lines.append("")
    lines.append("## 4. 建议")
    lines.append("")
    rec = rl.recommendation([r for r in rows if r.get("physical")], inputs)
    if rec.get("mode") is None:
        lines.append("**UNVERIFIED / 数据不足**：%s" % rec.get("reason"))
    else:
        lines.append("在实测 FPS 与输入像素密度下限下，建议默认采集 **%s**（fps_30=%s，px/mm=%s）。"
                     % (rec["mode"], _fmt(rec.get("fps_30"), 2), _fmt(rec.get("px_per_mm"), 3)))
    lines.append("")
    lines.append("限制：本报告只测采集侧；镜头畸变、景深、对焦、光照、缺陷尺寸分布未测。"
                 "FOV 依赖目标平面距离；未给距离时角度 FOV 为 UNVERIFIED。")
    lines.append("")
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description="Analyze T39 K230 resolution/ROI summary")
    parser.add_argument("--summary", required=True, help="board summary.json")
    parser.add_argument("--target-mm", type=float, default=None,
                        help="physical width of the reference target (mm)")
    parser.add_argument("--target-pixels", default="",
                        help="MODE=PIXELS list, e.g. 800x480=400,1280x720=640")
    parser.add_argument("--distance-mm", type=float, default=None,
                        help="camera-to-target-plane distance (mm)")
    parser.add_argument("--roi", default="400x300", help="ROI WxH (default 400x300)")
    parser.add_argument("--model-inputs", default="320,416,512")
    parser.add_argument("--out", default=None, help="write Markdown report here")
    parser.add_argument("--json-out", default=None, help="write machine-readable analysis here")
    args = parser.parse_args(argv)

    summary = _load(args.summary)
    roi = rl.parse_mode(args.roi)
    inputs = rl.parse_int_list(args.model_inputs)
    target_pixels = rl.parse_target_pixels(args.target_pixels)
    rows = _mode_rows(summary, target_pixels, args.target_mm, args.distance_mm, roi, inputs)

    text = _markdown(summary, rows, args.target_mm, args.distance_mm, roi, inputs)
    if args.out:
        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
        with open(args.out, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
        print("WROTE %s" % args.out)
    else:
        print(text)

    if args.json_out:
        payload = {
            "summary_path": os.path.abspath(args.summary),
            "target_mm": args.target_mm,
            "distance_mm": args.distance_mm,
            "roi": roi,
            "model_inputs": inputs,
            "rows": rows,
            "recommendation": rl.recommendation([r for r in rows if r.get("physical")], inputs),
        }
        with open(args.json_out, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        print("WROTE %s" % args.json_out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())